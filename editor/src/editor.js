// Obsidian-style live Markdown editor.
//
// Progressive enhancement: the page ships a plain <textarea data-md-editor>
// (note content) or <input data-md-editor="inline"> (titles and statuses).
// When this script runs it hides the field, mounts CodeMirror in its place and
// keeps the field value in sync, so the form and the server are unchanged.
// Without JavaScript the plain fields keep working.
//
// The server stays the authority: it re-renders the saved text with its own
// safety rules (see ziugod/core/markdown/). This editor is visual only.
//
// The decoration rules live in decorations.js and the shortcuts in commands.js
// (both free of DOM code and tested in Node).

import { autocompletion, closeBrackets, closeBracketsKeymap } from "@codemirror/autocomplete";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { indentUnit, syntaxHighlighting, syntaxTree } from "@codemirror/language";
import { Compartment, EditorState, Prec, StateField } from "@codemirror/state";
import { EditorView, ViewPlugin, drawSelection, keymap, placeholder } from "@codemirror/view";
import { classHighlighter } from "@lezer/highlight";

import {
    countWords,
    indentListItem,
    insertLink,
    outdentListItem,
    singleLine,
    toggleTask,
    toggleWrap,
    wrapTypedOverSelection,
} from "./commands.js";
import { computeBlocks, computeDecorations, focusState, imagesEnabled, setFocus } from "./decorations.js";
import { markdownSupport } from "./syntax.js";
import { tagCompletions } from "./tags.js";

const SOURCE_MODE_KEY = "ziugod.editor.source";

// The page's Content-Security-Policy only accepts the <style> elements CodeMirror
// creates when they carry this value, taken from the tag that loaded the script.
const STYLE_NONCE = document.currentScript?.nonce || "";

const stale = (before, after) =>
    before.selection !== after.selection ||
    before.field(focusState) !== after.field(focusState) ||
    syntaxTree(before) !== syntaxTree(after);

const inlinePreview = ViewPlugin.fromClass(
    class {
        constructor(view) {
            this.decorations = computeDecorations(view.state, view.visibleRanges);
        }
        update(update) {
            if (update.docChanged || update.viewportChanged || stale(update.startState, update.state)) {
                this.decorations = computeDecorations(update.state, update.view.visibleRanges);
            }
        }
    },
    { decorations: (plugin) => plugin.decorations },
);

// Block widgets change the layout, so CodeMirror wants them in a state field.
const tablePreview = StateField.define({
    create: computeBlocks,
    update(value, transaction) {
        return transaction.docChanged || stale(transaction.startState, transaction.state)
            ? computeBlocks(transaction.state)
            : value;
    },
    provide: (field) => EditorView.decorations.from(field),
});

// Arrow keys step into a rendered table instead of jumping over it.
const enterTable = (direction) => (view) => {
    const tables = view.state.field(tablePreview, false);
    const { main } = view.state.selection;
    if (!tables || !main.empty) {
        return false;
    }
    const number = view.state.doc.lineAt(main.head).number + direction;
    if (number < 1 || number > view.state.doc.lines) {
        return false;
    }
    const line = view.state.doc.line(number);
    let inside = false;
    tables.between(line.from, line.to, () => {
        inside = true;
    });
    if (inside) {
        view.dispatch({ selection: { anchor: line.from }, scrollIntoView: true });
    }
    return inside;
};

const markdownKeys = [
    { key: "Mod-b", run: toggleWrap("**") },
    { key: "Mod-i", run: toggleWrap("*") },
    { key: "Mod-e", run: toggleWrap("`") },
    { key: "Mod-Shift-h", run: toggleWrap("==") },
    { key: "Mod-Shift-x", run: toggleWrap("~~") },
];

const blockKeys = [
    { key: "Mod-k", run: insertLink },
    { key: "Mod-Enter", run: toggleTask },
    { key: "Tab", run: indentListItem, shift: outdentListItem },
    { key: "ArrowDown", run: enterTable(1) },
    { key: "ArrowUp", run: enterTable(-1) },
];

function readPreference() {
    try {
        return window.localStorage.getItem(SOURCE_MODE_KEY) === "true";
    } catch {
        return false;
    }
}

function savePreference(value) {
    try {
        window.localStorage.setItem(SOURCE_MODE_KEY, String(value));
    } catch {
        // Private mode or storage disabled: the choice just is not remembered.
    }
}

// The tags already in use, sent along with the page of the note forms.
function tagNames() {
    const source = document.getElementById("tag-suggestions");
    return source ? JSON.parse(source.textContent) : [];
}

// Word count and the "source mode" switch under the content editor.
function statusBar(host) {
    const bar = document.createElement("div");
    bar.className = "md-editor-bar";

    const stats = document.createElement("span");
    stats.className = "md-editor-stats";

    const hint = document.createElement("span");
    hint.className = "md-editor-hint";
    hint.textContent = "ctrl+b bold · ctrl+i italic · ctrl+k link · ctrl+enter task · ctrl+s save";

    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-sm btn-outline-secondary";
    button.textContent = "[</>] source_mode";

    bar.append(stats, hint, button);
    host.insertAdjacentElement("afterend", bar);

    return {
        button,
        count(text) {
            const words = countWords(text);
            const characters = [...text].length;
            stats.textContent = `${words} ${words === 1 ? "word" : "words"} · ${characters} ${characters === 1 ? "char" : "chars"}`;
        },
    };
}

function mount(field) {
    const inline = field.dataset.mdEditor === "inline";
    const form = field.form;
    const required = field.required;
    const label = field.id ? document.querySelector(`label[for="${field.id}"]`) : null;

    const host = document.createElement("div");
    host.className = `md-editor form-control ${inline ? "md-editor-inline" : "md-editor-block"}`;
    field.insertAdjacentElement("afterend", host);

    // The hidden field must not block submit with an invisible "required".
    field.removeAttribute("required");
    field.style.display = "none";

    const bar = inline ? null : statusBar(host);
    const preview = new Compartment();
    const livePreview = inline ? [inlinePreview] : [inlinePreview, tablePreview];
    let sourceMode = !inline && readPreference();

    const attributes = {
        "aria-multiline": String(!inline),
        spellcheck: "true",
    };
    if (label) {
        label.id ||= `${field.id}-label`;
        attributes["aria-labelledby"] = label.id;
    } else {
        attributes["aria-label"] = field.getAttribute("placeholder") || "Markdown editor";
    }

    const submit = () => {
        form?.requestSubmit();
        return true;
    };

    const extensions = [
        EditorView.cspNonce.of(STYLE_NONCE),
        focusState,
        EditorView.focusChangeEffect.of((_, focusing) => setFocus.of(focusing)),
        history(),
        drawSelection(),
        EditorView.lineWrapping,
        Prec.high(keymap.of([{ key: "Mod-s", run: submit }, ...markdownKeys, ...(inline ? [] : blockKeys)])),
        keymap.of([...closeBracketsKeymap, ...defaultKeymap, ...historyKeymap]),
        imagesEnabled.of(field.dataset.mdImages !== "false"),
        markdownSupport({ inline }),
        syntaxHighlighting(classHighlighter),
        closeBrackets(),
        EditorState.languageData.of(() => [{ closeBrackets: { brackets: ["(", "[", "{"] } }]),
        indentUnit.of("    "),
        preview.of(sourceMode ? [] : livePreview),
        EditorView.inputHandler.of((view, from, to, text) => {
            const transaction = wrapTypedOverSelection(view.state, text);
            if (transaction) {
                view.dispatch(transaction);
            }
            return Boolean(transaction);
        }),
        placeholder(field.getAttribute("placeholder") || ""),
        EditorView.contentAttributes.of(attributes),
        EditorView.updateListener.of((update) => {
            if (update.docChanged) {
                field.value = update.state.doc.toString();
                host.classList.remove("is-missing");
                bar?.count(field.value);
            }
        }),
    ];

    const tags = inline ? [] : tagNames();
    if (tags.length) {
        extensions.push(autocompletion({ override: [tagCompletions(tags)], icons: false }));
    }

    if (inline) {
        // Enter submits the form, as in the input this replaces.
        extensions.push(Prec.highest(keymap.of([{ key: "Enter", run: submit, shift: submit }])));
        extensions.push(singleLine(field.maxLength));
    } else {
        const rows = Math.max(Number(field.rows) || 10, 6);
        extensions.push(EditorView.theme({ ".cm-content": { minHeight: `${rows * 1.65}em` } }));
    }

    const view = new EditorView({
        parent: host,
        state: EditorState.create({ doc: field.value, extensions }),
    });

    if (bar) {
        const reflect = () => {
            host.classList.toggle("is-source", sourceMode);
            bar.button.setAttribute("aria-pressed", String(sourceMode));
        };
        bar.button.addEventListener("click", () => {
            sourceMode = !sourceMode;
            savePreference(sourceMode);
            view.dispatch({ effects: preview.reconfigure(sourceMode ? [] : livePreview) });
            reflect();
            view.focus();
        });
        bar.count(field.value);
        reflect();
    }

    // Text put into the field by another script (a restored draft) is shown.
    field.addEventListener("md-editor:set", () => {
        view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: field.value } });
    });

    // Clicking the field's <label> focuses the editor like it would the field.
    label?.addEventListener("click", () => view.focus());
    if (field.autofocus) {
        view.focus();
    }

    // Keep the "required" rule friendly for keyboard users.
    form?.addEventListener("submit", (event) => {
        if (required && !field.value.trim()) {
            if (!event.defaultPrevented) {
                view.focus();
            }
            event.preventDefault();
            host.classList.add("is-missing");
        }
    });

    return { field, view, saved: view.state.doc.toString() };
}

// Ask before leaving a page with unsaved text.
function guardUnsaved(editors) {
    const forms = new Set(editors.map((editor) => editor.field.form).filter(Boolean));
    for (const form of forms) {
        const own = editors.filter((editor) => editor.field.form === form);
        let submitting = false;
        form.addEventListener("submit", (event) => {
            submitting = !event.defaultPrevented;
        });
        window.addEventListener("beforeunload", (event) => {
            if (!submitting && own.some((editor) => editor.view.state.doc.toString() !== editor.saved)) {
                event.preventDefault();
                event.returnValue = "";
            }
        });
    }
}

guardUnsaved([...document.querySelectorAll("[data-md-editor]")].map(mount));
