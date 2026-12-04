import assert from "node:assert/strict";
import { test } from "node:test";

import { EditorState, EditorSelection } from "@codemirror/state";
import { markdown, markdownLanguage } from "@codemirror/lang-markdown";

import { computeDecorations } from "../src/decorations.js";

// Build decorations for `doc` with the cursor at `cursor` (default: end).
function decorate(doc, cursor = doc.length) {
    const state = EditorState.create({
        doc,
        selection: EditorSelection.single(cursor),
        extensions: [markdown({ base: markdownLanguage })],
    });
    const set = computeDecorations(state, [{ from: 0, to: doc.length }]);
    const found = [];
    set.between(0, doc.length, (from, to, value) => {
        const cls = value.spec.class;
        const kind = !cls ? "replace" : from === to ? "line" : "mark";
        found.push({ kind, from, to, cls });
    });
    return found;
}

const hidden = (found) => found.filter((d) => d.kind === "replace").map((d) => [d.from, d.to]);
const withClass = (found, cls) => found.filter((d) => d.cls && d.cls.split(" ").includes(cls));

test("bold: styled always, marks hidden only while the cursor is outside", () => {
    const doc = "a **b** c";

    const outside = decorate(doc, 0);
    assert.equal(withClass(outside, "cm-md-strong").length, 1);
    assert.deepEqual(hidden(outside), [[2, 4], [5, 7]]);

    const inside = decorate(doc, 4);
    assert.equal(withClass(inside, "cm-md-strong").length, 1);
    assert.deepEqual(hidden(inside), []);
});

test("italic, strikethrough and inline code hide their marks outside", () => {
    for (const [doc, cls] of [
        ["x *i* y", "cm-md-em"],
        ["x ~~s~~ y", "cm-md-strike"],
        ["x `c` y", "cm-md-code"],
    ]) {
        const outside = decorate(doc, 0);
        assert.equal(withClass(outside, cls).length, 1, doc);
        assert.equal(hidden(outside).length, 2, doc);

        const inside = decorate(doc, 3);
        assert.deepEqual(hidden(inside), [], doc);
    }
});

test("link: brackets and url hide outside, show inside", () => {
    const doc = "see [name](http://x.y) now";

    const outside = decorate(doc, 0);
    assert.equal(withClass(outside, "cm-md-link").length, 1);
    assert.ok(hidden(outside).length >= 3);

    assert.deepEqual(hidden(decorate(doc, 8)), []);
});

test("heading: line style always, '# ' hidden unless the cursor is on that line", () => {
    const doc = "# Title\n\ntext";

    const away = decorate(doc);
    assert.equal(withClass(away, "cm-md-h1").length, 1);
    assert.deepEqual(hidden(away), [[0, 2]]);

    const on = decorate(doc, 3);
    assert.equal(withClass(on, "cm-md-h1").length, 1);
    assert.deepEqual(hidden(on), []);
});

test("heading levels get their own class", () => {
    assert.equal(withClass(decorate("## Two\n\nx"), "cm-md-h2").length, 1);
    assert.equal(withClass(decorate("### Three\n\nx"), "cm-md-h3").length, 1);
});

test("blockquote: every line styled, '> ' hidden away from the cursor", () => {
    const doc = "> hi\n> there\n\nx";

    const away = decorate(doc);
    assert.equal(withClass(away, "cm-md-quote").length, 2);
    assert.deepEqual(hidden(away), [[0, 2], [5, 7]]);

    const on = decorate(doc, 1);
    assert.deepEqual(hidden(on), [[5, 7]]);
});

test("list markers are styled and never hidden", () => {
    const found = decorate("- a\n- b\n1. one");

    assert.equal(withClass(found, "cm-md-list-mark").length, 3);
    assert.deepEqual(hidden(found), []);
});

test("fenced code: every line styled, fence marks stay visible", () => {
    const found = decorate("```\ncode\n```");

    assert.equal(withClass(found, "cm-md-fence").length, 3);
    assert.deepEqual(hidden(found), []);
});

test("horizontal rule: drawn as a widget away from the cursor, source on it", () => {
    const doc = "text\n\n---";

    const away = decorate(doc, 0);
    assert.deepEqual(hidden(away), [[6, 9]]);

    const on = decorate(doc, 8);
    assert.deepEqual(hidden(on), []);
    assert.equal(withClass(on, "cm-md-hr-source").length, 1);
});

test("table: every row styled, delimiters dimmed", () => {
    const found = decorate("|a|b|\n|-|-|\n|1|2|");

    assert.equal(withClass(found, "cm-md-table").length, 3);
    assert.ok(withClass(found, "cm-md-table-delim").length > 0);
    assert.deepEqual(hidden(found), []);
});

test("setext heading is styled and its underline stays as typed", () => {
    const found = decorate("Title\n=====\n\nx");

    assert.equal(withClass(found, "cm-md-h1").length, 1);
    assert.deepEqual(hidden(found), []);
});

test("plain text produces no decorations", () => {
    assert.deepEqual(decorate("just text\nmore text"), []);
});

test("empty document does not throw", () => {
    assert.deepEqual(decorate(""), []);
});
