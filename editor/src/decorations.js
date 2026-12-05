// Pure decoration logic for the live Markdown editor (Obsidian "Live Preview").
//
// computeDecorations(state, ranges) and computeBlocks(state) turn the Markdown
// syntax tree into CodeMirror decorations. They need no DOM, so they are tested
// in Node (see editor/test/).
//
// Rule: formatting is always applied; syntax marks are hidden while the cursor
// is outside the construct and shown again when the cursor enters it. While the
// editor is not focused there is no cursor, so everything is shown formatted.

import { Facet, RangeSetBuilder, StateEffect, StateField } from "@codemirror/state";
import { Decoration } from "@codemirror/view";
import { syntaxTree } from "@codemirror/language";

import { calloutGroup, HTML_TAGS } from "./syntax.js";
import {
    BulletWidget,
    CalloutWidget,
    CheckboxWidget,
    CodeLabelWidget,
    ImageWidget,
    MathWidget,
    RuleWidget,
    TableWidget,
} from "./widgets.js";

// False when the site shows images as links (MARKDOWN_IMAGES=false).
export const imagesEnabled = Facet.define({ combine: (values) => values[0] ?? true });

export const setFocus = StateEffect.define();

export const focusState = StateField.define({
    create: () => false,
    update(value, transaction) {
        for (const effect of transaction.effects) {
            if (effect.is(setFocus)) {
                value = effect.value;
            }
        }
        return value;
    },
});

// Inline nodes: always styled; the listed child marks are hidden while the
// cursor is outside the node.
const INLINE = {
    StrongEmphasis: { cls: "cm-md-strong", marks: ["EmphasisMark"] },
    Emphasis: { cls: "cm-md-em", marks: ["EmphasisMark"] },
    Strikethrough: { cls: "cm-md-strike", marks: ["StrikethroughMark"] },
    Highlight: { cls: "cm-md-highlight", marks: ["HighlightMark"] },
    InlineCode: { cls: "cm-md-code", marks: ["CodeMark"] },
    Link: { cls: "cm-md-link", marks: ["LinkMark", "URL", "LinkTitle", "LinkLabel"] },
    FootnoteRef: { cls: "cm-md-footnote", marks: ["FootnoteMark"] },
    ...Object.fromEntries(
        [...HTML_TAGS, "summary"].map((tag) => [`Html_${tag}`, { cls: `cm-md-html-${tag}`, marks: ["HtmlMark"] }]),
    ),
};

// "![alt](https://…)", with Obsidian's optional "|300" or "|300x200" size.
const IMAGE_SIZE = /^([\s\S]*?)\|(\d{1,4})(?:x(\d{1,4}))?$/;
const REMOTE = /^https?:\/\//i;
// "<details>", "<details open>" and "</details>" on a line of their own.
const DETAILS_LINE = /^<(?:details(?: open)?|\/details)>$/i;
const DEFINITION = /^[:~][ \t]+(?=\S)/;
const FOOTNOTE_DEFINITION = /^\[\^[^\]\s]+\]:/;

const ATX_HEADING = /^ATXHeading([1-6])$/;
const SETEXT_HEADING = /^SetextHeading([12])$/;
// "> [!type]+ optional title"
const CALLOUT = /^(\s*(?:>\s*)+)(\[!([A-Za-z][\w-]*)\][+-]?[ \t]*)(.*)$/;
const TAB_WIDTH = 4;

const HIDE = Decoration.replace({});
const RULE = Decoration.replace({ widget: new RuleWidget() });
const BULLET = Decoration.replace({ widget: new BulletWidget() });

const lineDeco = (cls, style) =>
    Decoration.line(style ? { class: cls, attributes: { style } } : { class: cls });
const markDeco = (cls) => Decoration.mark({ class: cls });

function cursorTest(state) {
    // The focus field is absent in the tests, which then behave as focused.
    const focused = state.field(focusState, false) ?? true;
    const selection = state.selection.ranges;
    return (from, to) => focused && selection.some((r) => r.from <= to && r.to >= from);
}

function columnsOf(text) {
    let column = 0;
    for (const char of text) {
        column += char === "\t" ? TAB_WIDTH - (column % TAB_WIDTH) : 1;
    }
    return column;
}

const normalizeLabel = (label) => label.replace(/^\[|\]$/g, "").trim().replace(/\s+/g, " ").toLowerCase();

function definedLabels(state) {
    const labels = new Set();
    for (const node of syntaxTree(state).topNode.getChildren("LinkReference")) {
        const label = node.getChild("LinkLabel");
        if (label) {
            labels.add(normalizeLabel(state.sliceDoc(label.from, label.to)));
        }
    }
    return labels;
}

// The parser calls any "[text]" a link. Only the ones with a target, or with a
// matching "[text]: url" definition, are links on the rendered page.
function isRealLink(state, node, labels) {
    if (node.getChild("URL")) {
        return true;
    }
    const marks = node.getChildren("LinkMark");
    if (marks.length < 2) {
        return false;
    }
    const label = node.getChild("LinkLabel");
    const own = state.sliceDoc(marks[0].to, marks[1].from);
    const key = label && label.to - label.from > 2 ? state.sliceDoc(label.from, label.to) : own;
    return labels().has(normalizeLabel(key));
}

// A link cannot hold a tag: the page shows plain text there.
function insideLink(state, node, labels) {
    for (let parent = node.parent; parent; parent = parent.parent) {
        if (parent.name === "Image" || (parent.name === "Link" && isRealLink(state, parent, labels))) {
            return true;
        }
    }
    return false;
}

// Lines inside a multi-line "%%" ... "%%" comment (outside code blocks). As on
// the page, a comment only counts once a later line ends with "%%".
function commentLines(state) {
    const lines = [];
    let pending = null;
    let inFence = false;
    for (let number = 1; number <= state.doc.lines; number++) {
        const line = state.doc.line(number);
        const text = line.text.trim();
        if (!pending && /^(```|~~~)/.test(text)) {
            inFence = !inFence;
            continue;
        }
        if (inFence) {
            continue;
        }
        if (pending) {
            pending.push(line.from);
            if (text.endsWith("%%")) {
                lines.push(...pending);
                pending = null;
            }
        } else if (text.startsWith("%%") && !text.slice(2).includes("%%")) {
            pending = [line.from];
        }
    }
    return lines;
}

// The TeX between the dollars of a math node.
function texOf(state, node) {
    const marks = node.getChildren("MathMark");
    return state.sliceDoc(marks[0].to, marks[marks.length - 1].from).trim();
}

// A "$$ … $$" that is a whole top-level paragraph over several lines. A plugin
// may not replace line breaks, so computeBlocks draws it.
function standaloneMath(state, paragraph) {
    if (paragraph.name !== "Paragraph" || paragraph.parent?.name !== "Document") {
        return null;
    }
    const math = paragraph.firstChild;
    if (!math || math.name !== "BlockMath" || math.from !== paragraph.from || math.to !== paragraph.to) {
        return null;
    }
    return state.doc.lineAt(math.from).number === state.doc.lineAt(math.to).number ? null : math;
}

// An image the page would show: web address, on one line.
function imageParts(state, node) {
    const url = node.getChild("URL");
    const marks = node.getChildren("LinkMark");
    if (!url || marks.length < 2) {
        return null;
    }
    const source = state.sliceDoc(url.from, url.to).replace(/^<|>$/g, "");
    if (!REMOTE.test(source)) {
        return null;
    }
    let alt = state.sliceDoc(marks[0].to, marks[1].from);
    const sized = IMAGE_SIZE.exec(alt);
    if (sized) {
        alt = sized[1];
    }
    return { source, alt, width: sized?.[2], height: sized?.[3] };
}

// Line syntax the parser has no node for: <details> tags and definition lists.
function extraLines(state, ranges, touches) {
    const out = [];
    for (const { from, to } of ranges) {
        for (let pos = from; pos <= to; ) {
            const line = state.doc.lineAt(pos);
            pos = line.to + 1;
            let node = syntaxTree(state).resolveInner(line.from, 1);
            while (node && !["Paragraph", "FencedCode", "CodeBlock"].includes(node.name)) {
                node = node.parent;
            }
            if (node?.name !== "Paragraph") {
                continue;
            }
            if (DETAILS_LINE.test(line.text.trim())) {
                out.push(lineDeco("cm-md-details-tag").range(line.from));
            } else if (DEFINITION.test(line.text) && node.from < line.from) {
                out.push(lineDeco("cm-md-definition").range(line.from));
                if (!touches(line.from, line.to)) {
                    out.push(HIDE.range(line.from, line.from + DEFINITION.exec(line.text)[0].length));
                }
            }
        }
    }
    return out;
}

export function computeDecorations(state, ranges) {
    const touches = cursorTest(state);
    const out = [];
    let labelCache = null;
    const labels = () => (labelCache ??= definedLabels(state));
    const lineAt = (pos) => state.doc.lineAt(pos);
    const lineTouched = (pos) => {
        const line = lineAt(pos);
        return touches(line.from, line.to);
    };

    // Replacements made by a plugin may not cross a line break.
    const replace = (from, to, decoration = HIDE) => {
        if (to > from && to <= lineAt(from).to) {
            out.push(decoration.range(from, to));
        }
    };
    const mark = (from, to, cls) => {
        if (to > from) {
            out.push(markDeco(cls).range(from, to));
        }
    };

    // One line decoration for every line a block node covers.
    const eachLine = (node, classesFor) => {
        const first = lineAt(node.from).number;
        const last = lineAt(node.to).number;
        for (let number = first; number <= last; number++) {
            out.push(lineDeco(classesFor(number === first, number === last)).range(state.doc.line(number).from));
        }
    };

    // Hide a leading mark (and the space after it) unless the cursor is on its line.
    const hideLeading = (node) => {
        if (!lineTouched(node.from)) {
            const space = state.sliceDoc(node.to, node.to + 1) === " " ? 1 : 0;
            replace(node.from, node.to + space);
        }
    };

    const blockquote = (node) => {
        // Nested quotes are covered by the outermost one.
        for (let parent = node.node.parent; parent; parent = parent.parent) {
            if (parent.name === "Blockquote") {
                return;
            }
        }
        const firstLine = lineAt(node.from);
        const callout = CALLOUT.exec(firstLine.text);
        const group = callout ? calloutGroup(callout[3]) : null;
        eachLine(node, (isFirst, isLast) =>
            [
                "cm-md-quote",
                isFirst && "cm-md-quote-first",
                isLast && "cm-md-quote-last",
                callout && `cm-md-callout cm-md-callout-${group}`,
                callout && isFirst && "cm-md-callout-title",
            ]
                .filter(Boolean)
                .join(" "),
        );
        if (callout && !touches(firstLine.from, firstLine.to)) {
            const from = firstLine.from + callout[1].length;
            const type = callout[3].toLowerCase();
            const label = callout[4].trim() ? "" : type.charAt(0).toUpperCase() + type.slice(1);
            replace(from, from + callout[2].length, Decoration.replace({ widget: new CalloutWidget(group, label) }));
        }
    };

    const fencedCode = (node) => {
        eachLine(node, (isFirst, isLast) =>
            ["cm-md-fence", isFirst && "cm-md-fence-first", isLast && "cm-md-fence-last"].filter(Boolean).join(" "),
        );
        if (touches(node.from, node.to)) {
            return;
        }
        const fences = node.node.getChildren("CodeMark");
        if (!fences.length) {
            return;
        }
        const opening = fences[0];
        const info = node.node.getChild("CodeInfo");
        const language = info ? state.sliceDoc(info.from, info.to).trim().split(/\s+/)[0] : "";
        const label = Decoration.replace({ widget: new CodeLabelWidget(language || "code") });
        replace(opening.from, lineAt(opening.from).to, label);
        const closing = fences[fences.length - 1];
        if (lineAt(closing.from).number !== lineAt(opening.from).number) {
            replace(closing.from, lineAt(closing.from).to);
        }
    };

    const listMark = (node) => {
        const item = node.node.parent;
        if (!item || item.name !== "ListItem") {
            return;
        }
        const ordered = item.parent?.name === "OrderedList";
        const line = lineAt(node.from);
        const indent = columnsOf(line.text.slice(0, node.from - line.from));
        const markWidth = ordered ? node.to - node.from + 1 : 2;
        const task = item.getChild("Task");
        const box = task?.getChild("TaskMarker");
        let width = markWidth;

        if (box) {
            const checked = state.sliceDoc(box.from + 1, box.from + 2) !== " ";
            const from = ordered ? box.from : node.from;
            const editing = touches(from, box.to);
            if (editing) {
                mark(node.from, node.to, "cm-md-list-mark");
                width = columnsOf(line.text.slice(node.from - line.from, box.to - line.from)) + 1;
            } else {
                replace(from, box.to, Decoration.replace({ widget: new CheckboxWidget(checked) }));
                width = (ordered ? markWidth : 0) + 3;
            }
            if (ordered) {
                mark(node.from, node.to, "cm-md-list-mark");
            }
            if (checked) {
                mark(Math.min(box.to + 1, task.to), task.to, "cm-md-task-done");
            }
        } else if (ordered || touches(node.from, node.to)) {
            mark(node.from, node.to, "cm-md-list-mark");
        } else {
            replace(node.from, node.to, BULLET);
        }

        // Hanging indent: wrapped lines align with the item text.
        const total = indent + width;
        out.push(lineDeco("cm-md-li", `padding-left: ${total}ch; text-indent: -${total}ch`).range(line.from));
    };

    for (const { from, to } of ranges) {
        syntaxTree(state).iterate({
            from,
            to,
            enter(node) {
                const name = node.name;

                const atx = ATX_HEADING.exec(name);
                if (atx) {
                    out.push(lineDeco(`cm-md-h cm-md-h${atx[1]}`).range(lineAt(node.from).from));
                    return;
                }

                const setext = SETEXT_HEADING.exec(name);
                if (setext) {
                    const underline = node.node.getChild("HeaderMark");
                    if (!underline) {
                        return;
                    }
                    const line = lineAt(underline.from);
                    // A lone "-" being typed under a paragraph is the start of a
                    // list, not a heading: wait for the next keystroke.
                    if (/^\s*-\s*$/.test(line.text) && touches(line.from, line.to)) {
                        return;
                    }
                    for (let n = lineAt(node.from).number; n < line.number; n++) {
                        out.push(lineDeco(`cm-md-h cm-md-h${setext[1]}`).range(state.doc.line(n).from));
                    }
                    out.push(lineDeco("cm-md-setext-mark").range(line.from));
                    return;
                }

                if (name === "HeaderMark") {
                    // Only "#" style marks hide; a setext underline stays as typed.
                    const parent = node.node.parent;
                    if (!parent || !ATX_HEADING.test(parent.name)) {
                        return;
                    }
                    if (node.from === parent.from) {
                        hideLeading(node);
                    } else if (!lineTouched(node.from)) {
                        const space = state.sliceDoc(node.from - 1, node.from) === " " ? 1 : 0;
                        replace(node.from - space, node.to);
                    }
                    return;
                }

                if (name === "Blockquote") {
                    blockquote(node);
                    return;
                }
                if (name === "QuoteMark") {
                    hideLeading(node);
                    return;
                }

                if (name === "FencedCode") {
                    fencedCode(node);
                    return false;
                }
                if (name === "CodeBlock") {
                    eachLine(node, () => "cm-md-fence");
                    return false;
                }

                if (name === "ListMark") {
                    listMark(node);
                    return;
                }

                if (name === "HorizontalRule") {
                    const line = lineAt(node.from);
                    if (touches(line.from, line.to)) {
                        out.push(lineDeco("cm-md-hr-source").range(line.from));
                    } else {
                        replace(node.from, node.to, RULE);
                    }
                    return;
                }

                if (name === "Table") {
                    if (isRenderedTable(state, node.node, touches)) {
                        // Drawn as a grid by computeBlocks.
                        return false;
                    }
                    eachLine(node, () => "cm-md-table");
                    return;
                }
                if (name === "TableDelimiter") {
                    mark(node.from, node.to, "cm-md-table-delim");
                    return;
                }

                if (name === "WikiLink") {
                    mark(node.from, node.to, "cm-md-wikilink");
                    if (!touches(node.from, node.to)) {
                        const marks = node.node.getChildren("WikiLinkMark");
                        for (const part of marks) {
                            replace(part.from, part.to);
                        }
                        if (marks.length === 3) {
                            const target = node.node.getChild("WikiLinkTarget");
                            replace(target.from, target.to);
                        }
                    }
                    return false;
                }

                if (name === "Hashtag") {
                    if (!insideLink(state, node.node, labels)) {
                        mark(node.from, node.to, "cm-md-tag");
                    }
                    return;
                }

                if (name === "ObsidianComment") {
                    mark(node.from, node.to, "cm-md-comment");
                    return false;
                }

                if (name === "Paragraph") {
                    const math = standaloneMath(state, node.node);
                    if (math && !touches(math.from, math.to)) {
                        return false; // drawn by computeBlocks
                    }
                }

                if (name === "InlineMath" || name === "BlockMath") {
                    const oneLine = node.to <= lineAt(node.from).to;
                    if (oneLine && !touches(node.from, node.to)) {
                        const widget = new MathWidget(texOf(state, node.node), name === "BlockMath");
                        replace(node.from, node.to, Decoration.replace({ widget }));
                    } else {
                        mark(node.from, node.to, "cm-md-math-source");
                    }
                    return false;
                }

                if (name === "Image") {
                    if (state.facet(imagesEnabled)) {
                        const image = imageParts(state, node.node);
                        if (image && !touches(node.from, node.to)) {
                            const widget = new ImageWidget(image.source, image.alt, image.width, image.height);
                            replace(node.from, node.to, Decoration.replace({ widget }));
                        } else if (image) {
                            mark(node.from, node.to, "cm-md-link");
                        }
                        return false;
                    }
                    // Images turned off: the page shows "!" followed by a link.
                    const marks = node.node.getChildren("LinkMark");
                    if (!node.node.getChild("URL") || marks.length < 2) {
                        return;
                    }
                    mark(node.from + 1, node.to, "cm-md-link");
                    if (!touches(node.from, node.to)) {
                        replace(node.from + 1, node.from + 2);
                        replace(marks[1].from, node.to);
                    }
                    return false;
                }

                if (name === "Autolink") {
                    if (!touches(node.from, node.to)) {
                        for (const part of node.node.getChildren("LinkMark")) {
                            replace(part.from, part.to);
                        }
                    }
                    return;
                }
                if (name === "URL") {
                    // A bare or <angle bracket> URL; URLs of [links](…) are marks.
                    const parent = node.node.parent?.name;
                    if (parent !== "Link" && parent !== "Image" && parent !== "LinkReference") {
                        mark(node.from, node.to, "cm-md-link");
                        return;
                    }
                }

                if (name === "LinkReference") {
                    const line = lineAt(node.from);
                    const footnote = FOOTNOTE_DEFINITION.test(line.text);
                    out.push(lineDeco(footnote ? "cm-md-footnote-def" : "cm-md-reference").range(line.from));
                    return false;
                }

                if (name === "FootnoteRef") {
                    const line = lineAt(node.from);
                    if (node.from === line.from && FOOTNOTE_DEFINITION.test(line.text)) {
                        // The definition keeps its label, so it stays findable.
                        out.push(lineDeco("cm-md-footnote-def").range(line.from));
                        return false;
                    }
                }

                if (name === "Escape") {
                    if (!touches(node.from, node.to)) {
                        replace(node.from, node.from + 1);
                    }
                    return;
                }

                const inline = INLINE[name];
                if (inline) {
                    if (name !== "Link" || isRealLink(state, node.node, labels)) {
                        mark(node.from, node.to, inline.cls);
                    }
                    return;
                }

                // A syntax mark: hide it unless the cursor is inside its parent span.
                const parent = node.node.parent;
                const rule = parent && INLINE[parent.name];
                if (
                    rule &&
                    rule.marks.includes(name) &&
                    !touches(parent.from, parent.to) &&
                    (parent.name !== "Link" || isRealLink(state, parent, labels))
                ) {
                    replace(node.from, node.to);
                }
            },
        });
    }

    for (const from of commentLines(state)) {
        out.push(lineDeco("cm-md-comment-line").range(from));
    }
    out.push(...extraLines(state, ranges, touches));

    // `true` sorts the ranges, which CodeMirror requires.
    return Decoration.set(out, true);
}

// ---- Tables ----------------------------------------------------------------

function isRenderedTable(state, node, touches) {
    // Only top-level tables become grids; inside lists or quotes they stay text.
    if (node.parent?.name !== "Document") {
        return false;
    }
    return !touches(state.doc.lineAt(node.from).from, state.doc.lineAt(node.to).to);
}

// Ranges (relative to `text`) of the cells of one table line.
function splitCells(text) {
    const cells = [];
    let start = 0;
    for (let i = 0; i < text.length; i++) {
        if (text[i] === "\\") {
            i++;
        } else if (text[i] === "|") {
            cells.push({ from: start, to: i });
            start = i + 1;
        }
    }
    cells.push({ from: start, to: text.length });
    if (cells.length > 1 && !text.slice(cells[0].from, cells[0].to).trim()) {
        cells.shift();
    }
    const last = cells[cells.length - 1];
    if (cells.length > 1 && !text.slice(last.from, last.to).trim()) {
        cells.pop();
    }
    return cells;
}

const SEGMENT_TAGS = {
    StrongEmphasis: ["strong"],
    Emphasis: ["em"],
    Strikethrough: ["s"],
    Highlight: ["mark"],
    InlineCode: ["code"],
    Link: ["span", "cm-md-link"],
    URL: ["span", "cm-md-link"],
    WikiLink: ["span", "cm-md-wikilink"],
    Hashtag: ["span", "cm-md-tag"],
    FootnoteRef: ["sup", "cm-md-footnote"],
    ...Object.fromEntries(HTML_TAGS.map((tag) => [`Html_${tag}`, [tag]])),
};

const SILENT = new Set([
    "EmphasisMark",
    "StrikethroughMark",
    "HighlightMark",
    "CodeMark",
    "LinkMark",
    "LinkTitle",
    "LinkLabel",
    "WikiLinkMark",
    "ObsidianComment",
    "HtmlMark",
    "FootnoteMark",
]);

// The visible text of an inline node as a tree of {tag, children} / {text}.
function segmentsOf(state, node) {
    const out = [];
    const text = (from, to) => {
        if (to > from) {
            out.push({ text: state.sliceDoc(from, to) });
        }
    };
    const hasAlias = node.name === "WikiLink" && node.getChild("WikiLinkAlias");
    let pos = node.from;
    for (let child = node.firstChild; child; child = child.nextSibling) {
        text(pos, child.from);
        pos = child.to;
        const tag = SEGMENT_TAGS[child.name];
        if (SILENT.has(child.name) || (child.name === "URL" && node.name === "Link")) {
            continue;
        }
        if (child.name === "InlineMath" || child.name === "BlockMath") {
            out.push({ tag: "span", className: "md-math", tex: texOf(state, child), children: [] });
        } else if (child.name === "WikiLinkTarget") {
            if (!hasAlias) {
                text(child.from, child.to);
            }
        } else if (child.name === "Escape") {
            text(child.from + 1, child.to);
        } else if (child.name === "URL") {
            out.push({ tag: tag[0], className: tag[1], children: [{ text: state.sliceDoc(child.from, child.to) }] });
        } else if (tag) {
            out.push({ tag: tag[0], className: tag[1], children: segmentsOf(state, child) });
        } else {
            out.push(...segmentsOf(state, child));
        }
    }
    text(pos, node.to);
    return out;
}

export function tableModel(state, table) {
    const separator = table.getChild("TableDelimiter");
    const separatorText = separator ? state.sliceDoc(separator.from, separator.to) : "";
    const aligns = splitCells(separatorText).map(({ from, to }) => {
        const spec = separatorText.slice(from, to).trim();
        if (spec.startsWith(":") && spec.endsWith(":")) {
            return "center";
        }
        if (spec.endsWith(":")) {
            return "right";
        }
        return spec.startsWith(":") ? "left" : "";
    });

    const header = table.getChild("TableHeader");
    const rows = [header, ...table.getChildren("TableRow")].filter(Boolean).map((row) => {
        const source = state.sliceDoc(row.from, row.to);
        const nodes = row.getChildren("TableCell");
        return splitCells(source).map(({ from, to }) => {
            const start = row.from + from;
            const end = row.from + to;
            const cell = nodes.find((n) => n.from >= start && n.to <= end);
            return {
                offset: (cell ? cell.from : start) - table.from,
                segments: cell ? segmentsOf(state, cell) : [],
            };
        });
    });

    // Like the server: every row has as many cells as the header.
    const columns = rows[0]?.length ?? 0;
    for (const row of rows) {
        row.length = Math.min(row.length, columns);
        while (row.length < columns) {
            row.push({ offset: row[row.length - 1]?.offset ?? 0, segments: [] });
        }
    }
    return { aligns, rows };
}

// Replacements that cover whole lines: tables and multi-line formulas.
export function computeBlocks(state) {
    const touches = cursorTest(state);
    const builder = new RangeSetBuilder();
    for (let node = syntaxTree(state).topNode.firstChild; node; node = node.nextSibling) {
        let widget = null;
        if (node.name === "Table" && isRenderedTable(state, node, touches)) {
            widget = new TableWidget(state.sliceDoc(node.from, node.to), tableModel(state, node));
        } else {
            const math = standaloneMath(state, node);
            if (math && !touches(math.from, math.to)) {
                widget = new MathWidget(texOf(state, math), true);
            }
        }
        if (widget) {
            const from = state.doc.lineAt(node.from).from;
            const to = state.doc.lineAt(node.to).to;
            builder.add(from, to, Decoration.replace({ widget, block: true }));
        }
    }
    return builder.finish();
}
