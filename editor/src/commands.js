// Editing shortcuts, written against EditorState so they are tested in Node.

import { indentLess, indentMore } from "@codemirror/commands";
import { Annotation, EditorSelection, EditorState } from "@codemirror/state";

const TASK = /^(\s*(?:>\s*)*(?:[-*+]|\d+[.)])\s+\[)([ xX])\]/;
const LIST_ITEM = /^(\s*(?:>\s*)*(?:[-*+]|\d+[.)])\s+)/;
const PREFIX = /^\s*(?:>\s*)*/;
// Typed over a selection, these wrap it instead of replacing it.
const WRAPPERS = new Set(["*", "_", "~", "=", "`"]);

// Add `marker` around each selection, or remove it when already there.
export const toggleWrap = (marker) => ({ state, dispatch }) => {
    const size = marker.length;
    const changes = state.changeByRange((range) => {
        const { from, to } = range;
        let around = state.sliceDoc(from - size, from) === marker && state.sliceDoc(to, to + size) === marker;
        // "**x**" is bold, not italic wrapped twice.
        if (around && marker === "*") {
            const bold = state.sliceDoc(from - 2, from) === "**";
            const both = state.sliceDoc(from - 3, from) === "***";
            around = !bold || both;
        }
        if (around) {
            return {
                changes: [
                    { from: from - size, to: from },
                    { from: to, to: to + size },
                ],
                range: EditorSelection.range(from - size, to - size),
            };
        }
        return {
            changes: [
                { from, insert: marker },
                { from: to, insert: marker },
            ],
            range: EditorSelection.range(from + size, to + size),
        };
    });
    dispatch(state.update(changes, { userEvent: "input.format", scrollIntoView: true }));
    return true;
};

// "[text](url)" with the part still to be typed selected.
export const insertLink = ({ state, dispatch }) => {
    const changes = state.changeByRange((range) => {
        const text = state.sliceDoc(range.from, range.to);
        const insert = `[${text}](url)`;
        const urlFrom = range.from + text.length + 3;
        return {
            changes: { from: range.from, to: range.to, insert },
            range: text ? EditorSelection.range(urlFrom, urlFrom + 3) : EditorSelection.cursor(range.from + 1),
        };
    });
    dispatch(state.update(changes, { userEvent: "input.format", scrollIntoView: true }));
    return true;
};

function selectedLines(state) {
    const lines = new Map();
    for (const range of state.selection.ranges) {
        const last = state.doc.lineAt(range.to).number;
        for (let n = state.doc.lineAt(range.from).number; n <= last; n++) {
            lines.set(n, state.doc.line(n));
        }
    }
    return [...lines.values()];
}

// Ctrl+Enter: open <-> done; other lines become open tasks.
export const toggleTask = ({ state, dispatch }) => {
    const changes = selectedLines(state).map((line) => {
        const task = TASK.exec(line.text);
        if (task) {
            const at = line.from + task[1].length;
            return { from: at, to: at + 1, insert: task[2] === " " ? "x" : " " };
        }
        const item = LIST_ITEM.exec(line.text);
        if (item) {
            return { from: line.from + item[1].length, insert: "[ ] " };
        }
        return { from: line.from + PREFIX.exec(line.text)[0].length, insert: "- [ ] " };
    });
    const set = state.changes(changes);
    dispatch(state.update({ changes: set, selection: state.selection.map(set, 1), userEvent: "input.toggle-task" }));
    return true;
};

// Tab / Shift+Tab indent list items. Elsewhere they keep moving the focus, so
// the editor never traps keyboard users.
const onList = (command) => (target) =>
    selectedLines(target.state).every((line) => LIST_ITEM.test(line.text)) ? command(target) : false;

export const indentListItem = onList(indentMore);
export const outdentListItem = onList(indentLess);

export function wrapTypedOverSelection(state, text) {
    if (!WRAPPERS.has(text) || state.selection.ranges.every((range) => range.empty)) {
        return null;
    }
    const changes = state.changeByRange((range) => {
        if (range.empty) {
            return { changes: { from: range.from, insert: text }, range: EditorSelection.cursor(range.from + 1) };
        }
        return {
            changes: [
                { from: range.from, insert: text },
                { from: range.to, insert: text },
            ],
            range: EditorSelection.range(range.from + 1, range.to + 1),
        };
    });
    return state.update(changes, { userEvent: "input.format" });
}

// Marks text put in by the page itself, such as a restored draft: it is shown
// whole even when too long, and the server says so on saving.
export const restoredText = Annotation.define();

// Note texts: nothing that makes them longer than the field allows is taken.
// Shortening stays possible, also in a note that is past the limit already.
export function atMost(limit, refused = () => {}) {
    return EditorState.transactionFilter.of((transaction) => {
        const { length } = transaction.newDoc;
        const taken =
            !transaction.docChanged ||
            length <= limit ||
            length <= transaction.startState.doc.length ||
            transaction.annotation(restoredText) ||
            transaction.isUserEvent("undo") ||
            transaction.isUserEvent("redo");
        if (taken) {
            return transaction;
        }
        refused();
        return [];
    });
}

// Titles and statuses: one line, never longer than the field allows.
export function singleLine(maxLength) {
    return EditorState.transactionFilter.of((transaction) => {
        if (!transaction.docChanged) {
            return transaction;
        }
        const typed = transaction.newDoc.toString();
        let clean = typed.replace(/[\r\n]+/g, " ");
        if (maxLength > 0) {
            clean = clean.slice(0, maxLength);
        }
        if (clean === typed) {
            return transaction;
        }
        const head = Math.min(transaction.newSelection.main.head, clean.length);
        return {
            changes: { from: 0, to: transaction.startState.doc.length, insert: clean },
            selection: { anchor: head },
        };
    });
}

export function countWords(text) {
    return text.split(/\s+/).filter((word) => /[\p{L}\p{N}]/u.test(word)).length;
}
