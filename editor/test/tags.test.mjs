import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { CompletionContext } from "@codemirror/autocomplete";
import { syntaxTree } from "@codemirror/language";

import { computeBlocks } from "../src/decorations.js";
import { tagCompletions } from "../src/tags.js";
import { decorate, makeState, withClass } from "./helpers.mjs";

const cases = JSON.parse(readFileSync(new URL("./tag-cases.json", import.meta.url), "utf8"));

function parsed(doc) {
    const found = new Set();
    const state = makeState(doc);
    const visible = (node) => {
        for (let parent = node.parent; parent; parent = parent.parent) {
            if (parent.name === "Link" && parent.getChild("URL")) {
                return false;
            }
        }
        return true;
    };
    syntaxTree(state).iterate({
        enter(node) {
            if (node.name === "Hashtag" && visible(node.node)) {
                found.add(doc.slice(node.from + 1, node.to).toLowerCase());
            }
        },
    });
    return [...found];
}

test("the editor sees the same tags as the page", () => {
    for (const [doc, expected] of cases) {
        assert.deepEqual(parsed(doc), expected, JSON.stringify(doc));
    }
});

test("a tag is marked and keeps its #, except inside a link", () => {
    assert.equal(withClass(decorate("a #tag b", 0), "cm-md-tag").length, 1);
    assert.equal(withClass(decorate("[a #tag](http://x.y)", 0), "cm-md-tag").length, 0);
});

test("tags in a rendered table are drawn", () => {
    const state = makeState("| a |\n| - |\n| #cell |\n\ntext", { cursor: 24 });
    const widgets = [];
    computeBlocks(state).between(0, state.doc.length, (_, __, value) => widgets.push(value.spec.widget));
    assert.equal(widgets[0].model.rows[1][0].segments[0].className, "cm-md-tag");
});

const suggest = (doc, { cursor = doc.length, explicit = false } = {}) =>
    tagCompletions(["django", "docker", "linux/wsl"])(new CompletionContext(makeState(doc, { cursor }), cursor, explicit));

test("suggestions follow a # that starts a word", () => {
    const result = suggest("about #d");
    assert.equal(result.from, 6);
    assert.deepEqual(
        result.options.map((option) => option.label),
        ["#django", "#docker", "#linux/wsl"],
    );
    assert.ok(suggest("about #"));
});

test("no suggestions for headings, anchors, code or a tag written in full", () => {
    assert.equal(suggest("#"), null);
    assert.ok(suggest("#", { explicit: true }));
    assert.equal(suggest("page#d"), null);
    assert.equal(suggest("`a #d`", { cursor: 5 }), null);
    assert.equal(suggest("```\n#d", { cursor: 6 }), null);
    assert.ok(!suggest("x #django").options.some((option) => option.label === "#django"));
});
