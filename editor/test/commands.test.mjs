import assert from "node:assert/strict";
import { test } from "node:test";

import { indentUnit } from "@codemirror/language";

import {
    countWords,
    indentListItem,
    insertLink,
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

test("word count ignores bare punctuation and counts accented words", () => {
    assert.equal(countWords("# ação e reação - fim"), 4);
    assert.equal(countWords("   "), 0);
});
