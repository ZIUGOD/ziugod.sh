import assert from "node:assert/strict";
import { test } from "node:test";

import { syntaxTree } from "@codemirror/language";

import { computeBlocks, imagesEnabled, tableModel } from "../src/decorations.js";
import { decorate, decorateUnfocused, hidden, listDecorations, makeState, widgets, withClass } from "./helpers.mjs";

test("bold: styled always, marks hidden only while the cursor is outside", () => {
    const doc = "a **b** c";

    const outside = decorate(doc, 0);
    assert.equal(withClass(outside, "cm-md-strong").length, 1);
    assert.deepEqual(hidden(outside), [[2, 4], [5, 7]]);

    const inside = decorate(doc, 4);
    assert.equal(withClass(inside, "cm-md-strong").length, 1);
    assert.deepEqual(hidden(inside), []);
});

test("italic, strikethrough, highlight and inline code hide their marks outside", () => {
    for (const [doc, cls] of [
        ["x *i* y", "cm-md-em"],
        ["x _i_ y", "cm-md-em"],
        ["x ~~s~~ y", "cm-md-strike"],
        ["x ==h== y", "cm-md-highlight"],
        ["x `c` y", "cm-md-code"],
    ]) {
        const outside = decorate(doc, 0);
        assert.equal(withClass(outside, cls).length, 1, doc);
        assert.equal(hidden(outside).length, 2, doc);

        const inside = decorate(doc, 4);
        assert.deepEqual(hidden(inside), [], doc);
    }
});

test("comparisons are not highlights, and single tildes or carets are text", () => {
    for (const doc of ["a == b and c == d", "if x === y", "H~2~O", "2^10^"]) {
        assert.deepEqual(decorate(doc), [], doc);
    }
});

test("an unfocused editor shows everything formatted, even at the cursor", () => {
    assert.equal(hidden(decorateUnfocused("# Title **b**")).length, 3);
});

test("link: brackets and url hide outside, show inside", () => {
    const doc = "see [name](http://x.y) now";

    const outside = decorate(doc, 0);
    assert.equal(withClass(outside, "cm-md-link").length, 1);
    assert.ok(hidden(outside).length >= 3);

    assert.deepEqual(hidden(decorate(doc, 8)), []);
});

test("brackets without a target are plain text, as on the page", () => {
    assert.deepEqual(decorate("a [note] here", 0), []);
});

test("reference links count only when their definition exists", () => {
    const found = decorate("[a] and [b][a]\n\n[a]: https://example.com", 0);

    assert.equal(withClass(found, "cm-md-link").length, 2);
    assert.equal(withClass(found, "cm-md-reference").length, 1);
});

test("bare and angle-bracket URLs are links", () => {
    const bare = decorate("go https://example.com now", 0);
    assert.equal(withClass(bare, "cm-md-link").length, 1);
    assert.deepEqual(hidden(bare), []);

    const angled = decorate("go <https://example.com> now", 0);
    assert.equal(withClass(angled, "cm-md-link").length, 1);
    assert.equal(hidden(angled).length, 2);
});

test("images turned off: the '!' remains, the rest becomes a link", () => {
    const away = decorate("![alt](http://x.y/p.png) x", 26, { extensions: [imagesEnabled.of(false)] });

    assert.equal(withClass(away, "cm-md-link")[0].from, 1);
    assert.deepEqual(hidden(away), [[1, 2], [5, 24]]);
});

test("wikilink: brackets hide outside; with an alias the target hides too", () => {
    const plain = decorate("see [[Other note]] x", 0);
    assert.equal(withClass(plain, "cm-md-wikilink").length, 1);
    assert.deepEqual(hidden(plain), [[4, 6], [16, 18]]);

    const alias = decorate("see [[Other|here]] x", 0);
    assert.deepEqual(hidden(alias), [[4, 6], [6, 11], [11, 12], [16, 18]]);

    assert.deepEqual(hidden(decorate("see [[Other note]] x", 8)), []);
});

test("comments are dimmed, inline and across lines", () => {
    assert.equal(withClass(decorate("a %%secret **x**%% b", 0), "cm-md-comment").length, 1);
    assert.equal(withClass(decorate("%%\none\ntwo\n%%\nafter"), "cm-md-comment-line").length, 4);
    assert.equal(withClass(decorate("```\n%%\n```\nafter"), "cm-md-comment-line").length, 0);
});

test("a block comment closes only where the page closes it", () => {
    assert.equal(withClass(decorate("%%timeit\nrest of the note"), "cm-md-comment-line").length, 0);
    assert.equal(withClass(decorate("%%\na %% b\nend %%\nafter"), "cm-md-comment-line").length, 3);
});

test("a '---' under a table is a rule, not a heading underline", () => {
    assert.equal(withClass(decorate("|a|b|\n|-|-|\n|1|2|\n---\n\nx"), "cm-md-h2").length, 0);
    assert.equal(withClass(decorate("Title\n---\n\nx"), "cm-md-h2").length, 1);
});

test("escapes hide the backslash outside", () => {
    assert.deepEqual(hidden(decorate("\\*not italic\\* x")), [[0, 1], [12, 13]]);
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

test("heading levels get their own class, closing marks hide too", () => {
    assert.equal(withClass(decorate("## Two\n\nx"), "cm-md-h2").length, 1);
    assert.equal(withClass(decorate("###### Six\n\nx"), "cm-md-h6").length, 1);
    assert.deepEqual(hidden(decorate("## Two ##\n\nx")), [[0, 3], [6, 9]]);
});

test("setext heading is styled and its underline stays as typed", () => {
    const found = decorate("Title\n=====\n\nx");

    assert.equal(withClass(found, "cm-md-h1").length, 1);
    assert.deepEqual(hidden(found), []);
});

test("typing '-' under a paragraph does not flash it into a heading", () => {
    assert.equal(withClass(decorate("para\n-"), "cm-md-h2").length, 0);
});

test("blockquote: every line styled, '> ' hidden away from the cursor", () => {
    const doc = "> hi\n> there\n\nx";

    const away = decorate(doc);
    assert.equal(withClass(away, "cm-md-quote").length, 2);
    assert.deepEqual(hidden(away), [[0, 2], [5, 7]]);

    const on = decorate(doc, 1);
    assert.deepEqual(hidden(on), [[5, 7]]);
});

test("quote without a space after '>' keeps its first letter", () => {
    assert.deepEqual(hidden(decorate(">hi\n\nx")), [[0, 1]]);
});

test("callout: typed lines, and '[!type]' replaced away from the cursor", () => {
    const doc = "> [!warning]\n> body\n\nx";

    const away = decorate(doc);
    assert.equal(withClass(away, "cm-md-callout-warning").length, 2);
    assert.equal(withClass(away, "cm-md-callout-title").length, 1);
    assert.equal(widgets(away, "CalloutWidget")[0].widget.label, "Warning");
    assert.equal(withClass(away, "cm-md-link").length, 0);

    assert.equal(widgets(decorate(doc, 5), "CalloutWidget").length, 0);
});

test("callout with its own title shows only the icon; aliases share a color", () => {
    const found = decorate("> [!bug]- It broke\n\nx");

    assert.equal(widgets(found, "CalloutWidget")[0].widget.label, "");
    assert.equal(withClass(found, "cm-md-callout-danger").length, 1);
});

test("bullets are drawn away from the marker and raw on it", () => {
    const doc = "- a\n- b";

    assert.equal(widgets(decorate(doc), "BulletWidget").length, 2);
    const on = decorate(doc, 1);
    assert.equal(widgets(on, "BulletWidget").length, 1);
    assert.equal(withClass(on, "cm-md-list-mark").length, 1);
});

test("numbered lists keep their numbers", () => {
    const found = decorate("1. one\n2. two");

    assert.equal(withClass(found, "cm-md-list-mark").length, 2);
    assert.deepEqual(hidden(found), []);
});

test("list items indent wrapped lines, nested ones further", () => {
    const styles = withClass(decorate("- a\n    - b\n\nx"), "cm-md-li").map((d) => d.style);

    assert.deepEqual(styles, ["padding-left: 2ch; text-indent: -2ch", "padding-left: 6ch; text-indent: -6ch"]);
});

test("tasks become checkboxes, done ones are struck through", () => {
    const found = decorate("- [ ] open\n- [x] done\n\nx");

    const boxes = widgets(found, "CheckboxWidget");
    assert.deepEqual(boxes.map((d) => d.widget.checked), [false, true]);
    assert.deepEqual([boxes[0].from, boxes[0].to], [0, 5]);
    assert.equal(withClass(found, "cm-md-task-done").length, 1);
});

test("a task shows its source while the cursor is on the box", () => {
    assert.equal(widgets(decorate("- [ ] open", 3), "CheckboxWidget").length, 0);
    assert.equal(widgets(decorate("- [ ] open", 8), "CheckboxWidget").length, 1);
});

test("fenced code: fences hidden outside, language shown as a label", () => {
    const doc = "```python\nx = 1\n```\n\nafter";

    const away = decorate(doc);
    assert.equal(withClass(away, "cm-md-fence").length, 3);
    assert.equal(widgets(away, "CodeLabelWidget")[0].widget.language, "python");
    assert.deepEqual(hidden(away), [[16, 19]]);

    const inside = decorate(doc, 12);
    assert.equal(widgets(inside, "CodeLabelWidget").length, 0);
    assert.deepEqual(hidden(inside), []);
});

test("nothing inside code is treated as Markdown", () => {
    const found = decorate("```\n**x** - [ ] [[y]]\n```\n\nafter");

    assert.equal(withClass(found, "cm-md-strong").length, 0);
    assert.equal(withClass(found, "cm-md-wikilink").length, 0);
});

test("horizontal rule: drawn as a widget away from the cursor, source on it", () => {
    const doc = "text\n\n---";

    const away = decorate(doc, 0);
    assert.equal(widgets(away, "RuleWidget").length, 1);

    const on = decorate(doc, 8);
    assert.equal(widgets(on, "RuleWidget").length, 0);
    assert.equal(withClass(on, "cm-md-hr-source").length, 1);
});

test("table: a grid away from the cursor, styled source inside it", () => {
    const doc = "|a|b|\n|-|-|\n|1|2|\n\nx";

    const grid = listDecorations(computeBlocks(makeState(doc)), doc.length);
    assert.deepEqual([grid[0].from, grid[0].to], [0, 17]);
    assert.deepEqual(decorate(doc), []);

    const on = decorate(doc, 2);
    assert.equal(withClass(on, "cm-md-table").length, 3);
    assert.ok(withClass(on, "cm-md-table-delim").length > 0);
    assert.equal(listDecorations(computeBlocks(makeState(doc, { cursor: 2 })), doc.length).length, 0);
});

test("table model: alignment, empty cells, formatting and escaped pipes", () => {
    const doc = "| a | b | c |\n|:--|:-:|--:|\n| **x** |  | p \\| q |\n| only |";
    const state = makeState(doc);
    const model = tableModel(state, syntaxTree(state).topNode.getChild("Table"));

    assert.deepEqual(model.aligns, ["left", "center", "right"]);
    assert.equal(model.rows.length, 3);
    assert.deepEqual(model.rows.map((row) => row.length), [3, 3, 3]);
    assert.deepEqual(model.rows[1][0].segments, [{ tag: "strong", className: undefined, children: [{ text: "x" }] }]);
    assert.deepEqual(model.rows[1][1].segments, []);
    assert.equal(model.rows[1][2].segments.map((s) => s.text).join(""), "p | q");
    assert.equal(doc.slice(model.rows[1][0].offset, model.rows[1][0].offset + 5), "**x**");
});

test("titles (inline mode): inline formatting only, blocks and links stay text", () => {
    for (const doc of ["# hash title", "- dash title", "> quote title", "--- rule title", "[a](http://x.y)"]) {
        assert.deepEqual(decorate(doc, doc.length, { inline: true }), [], doc);
    }
    const found = decorate("**b** and `c` ==h== x", 21, { inline: true });
    assert.equal(hidden(found).length, 6);
});

test("plain text produces no decorations", () => {
    assert.deepEqual(decorate("just text\nmore text"), []);
});

test("empty document does not throw", () => {
    assert.deepEqual(decorate(""), []);
});

test("bare HTML tags format their text and hide away from the cursor", () => {
    for (const tag of ["u", "kbd", "mark", "small", "sup", "sub"]) {
        const doc = `<${tag}>x</${tag}> y`;
        const found = decorate(doc);
        assert.equal(withClass(found, `cm-md-html-${tag}`).length, 1, tag);
        assert.equal(hidden(found).length, 2, tag);
    }
    // Attributes and unknown tags stay text, as on the page.
    for (const doc of ['<u onclick="x">a</u> y', "<span>a</span> y"]) {
        assert.deepEqual(hidden(decorate(doc)), [], doc);
    }
});

test("details tags are dimmed and the summary is formatted", () => {
    const found = decorate("<details>\n<summary>More</summary>\n\n**in**\n\n</details>\n\nx");

    assert.equal(withClass(found, "cm-md-details-tag").length, 2);
    assert.equal(withClass(found, "cm-md-html-summary").length, 1);
    assert.equal(withClass(found, "cm-md-strong").length, 1);
});

test("math: typeset away from the cursor, source on it, money stays text", () => {
    assert.equal(widgets(decorate("so $E = mc^2$ it is"), "MathWidget").length, 1);
    assert.equal(widgets(decorate("so $E = mc^2$ it is", 6), "MathWidget").length, 0);
    assert.equal(widgets(decorate("$$x^2$$\n\ny"), "MathWidget")[0].widget.display, true);
    assert.equal(widgets(decorate("pay $5 and $10 now"), "MathWidget").length, 0);

    const doc = "$$\n\\int_0^1 x\n$$\n\ny";
    const blocks = listDecorations(computeBlocks(makeState(doc)), doc.length);
    assert.equal(blocks[0].widget.tex, "\\int_0^1 x");
    assert.deepEqual(decorate(doc), []);
    assert.equal(listDecorations(computeBlocks(makeState(doc, { cursor: 5 })), doc.length).length, 0);
});

test("images: shown for web addresses, with Obsidian's size, otherwise text", () => {
    const [image] = widgets(decorate("![logo|120](https://example.com/a.png)\n\nx"), "ImageWidget");
    assert.deepEqual(
        [image.widget.source, image.widget.alt, image.widget.width],
        ["https://example.com/a.png", "logo", "120"],
    );
    assert.equal(widgets(decorate("![a](data:image/png;base64,AA)\n\nx"), "ImageWidget").length, 0);
    const off = decorate("![a](https://example.com/a.png)\n\nx", undefined, { extensions: [imagesEnabled.of(false)] });
    assert.equal(widgets(off, "ImageWidget").length, 0);
});

test("footnotes and definition lists", () => {
    const found = decorate("text[^1]\n\n[^1]: The note.\n\nTerm\n: Meaning\n\nx");

    assert.equal(withClass(found, "cm-md-footnote").length, 1);
    assert.equal(withClass(found, "cm-md-footnote-def").length, 1);
    assert.equal(withClass(found, "cm-md-definition").length, 1);
});
