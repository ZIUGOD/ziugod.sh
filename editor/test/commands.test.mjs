import assert from "node:assert/strict";
import { test } from "node:test";

import { indentUnit } from "@codemirror/language";

import {
    countWords,
    indentListItem,
    insertLink,
    atMost,
    restoredText,
    singleLine,
    toggleTask,
    toggleWrap,
    wrapTypedOverSelection,
} from "../src/commands.js";
import { makeState } from "./helpers.mjs";

// Run a command and return the resulting state (or null when it declined).
function run(command, doc, options = {}) {
    const state = makeState(doc, { extensions: [indentUnit.of("    ")], ...options });
    let result = state;
    const handled = command({ state, dispatch: (transaction) => (result = transaction.state) });
    return handled ? result : null;
}

const selected = (state) => state.sliceDoc(state.selection.main.from, state.selection.main.to);

test("bold toggles on and off, keeping the selection", () => {
    const on = run(toggleWrap("**"), "a word b", { cursor: 2, head: 6 });
    assert.equal(on.doc.toString(), "a **word** b");
    assert.equal(selected(on), "word");

    const off = run(toggleWrap("**"), "a **word** b", { cursor: 4, head: 8 });
    assert.equal(off.doc.toString(), "a word b");
});

test("italic inside bold adds italic instead of breaking the bold", () => {
    const state = run(toggleWrap("*"), "**word**", { cursor: 2, head: 6 });

    assert.equal(state.doc.toString(), "***word***");
});

test("link: selection becomes the text and 'url' is selected", () => {
    const state = run(insertLink, "see docs", { cursor: 4, head: 8 });

    assert.equal(state.doc.toString(), "see [docs](url)");
    assert.equal(selected(state), "url");
});

test("task toggle: open, done, and turning other lines into tasks", () => {
    assert.equal(run(toggleTask, "- [ ] a").doc.toString(), "- [x] a");
    assert.equal(run(toggleTask, "- [x] a").doc.toString(), "- [ ] a");
    assert.equal(run(toggleTask, "- a").doc.toString(), "- [ ] a");
    assert.equal(run(toggleTask, "a").doc.toString(), "- [ ] a");
});

test("tab indents list items and is left alone elsewhere", () => {
    assert.equal(run(indentListItem, "- a").doc.toString(), "    - a");
    assert.equal(run(indentListItem, "plain"), null);
});

test("typing a mark over a selection wraps it", () => {
    const state = makeState("a word", { cursor: 2, head: 6 });

    assert.equal(wrapTypedOverSelection(state, "*").state.doc.toString(), "a *word*");
    assert.equal(wrapTypedOverSelection(state, "k"), null);
    assert.equal(wrapTypedOverSelection(makeState("a"), "*"), null);
});

test("single-line fields strip line breaks and respect the maximum length", () => {
    const state = makeState("abc", { inline: true, extensions: [singleLine(8)] });

    const pasted = state.update({ changes: { from: 3, insert: "\ndef\nghi" } }).state;

    assert.equal(pasted.doc.toString(), "abc def ");
});

test("a text takes nothing past its limit, but can always be shortened", () => {
    let refused = 0;
    const state = makeState("abcdef", { extensions: [atMost(8, () => refused++)] });
    const after = (spec, from = state) => from.update(spec).state.doc.toString();

    assert.equal(after({ changes: { from: 6, insert: "gh" } }), "abcdefgh");
    assert.equal(after({ changes: { from: 6, insert: "ghi" } }), "abcdef");
    assert.equal(refused, 1);

    const long = makeState("abcdefghijkl", { extensions: [atMost(8)] });
    assert.equal(after({ changes: { from: 0, to: 2 } }, long), "cdefghijkl");
    assert.equal(after({ changes: { from: 0, insert: "x" } }, long), "abcdefghijkl");

    const restored = { changes: { from: 6, insert: "ghijkl" }, annotations: restoredText.of(true) };
    assert.equal(after(restored), "abcdefghijkl");
});

test("word count ignores bare punctuation and counts accented words", () => {
    assert.equal(countWords("# ação e reação - fim"), 4);
    assert.equal(countWords("   "), 0);
});
