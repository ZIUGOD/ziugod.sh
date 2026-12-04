// Pure decoration logic for the live Markdown editor.
//
// computeDecorations(state, ranges) turns the Markdown syntax tree into
// CodeMirror decorations. It needs no DOM, so it is tested in Node
// (see editor/test/decorations.test.mjs).
//
// Rule: formatting is always applied; syntax marks are hidden while the cursor
// is outside the construct and shown again when the cursor enters it.

import { Decoration, WidgetType } from "@codemirror/view";
import { syntaxTree } from "@codemirror/language";

// Inline nodes: always styled; the listed child marks are hidden while the
// cursor is outside the node.
const INLINE = {
    StrongEmphasis: { cls: "cm-md-strong", marks: ["EmphasisMark"] },
    Emphasis: { cls: "cm-md-em", marks: ["EmphasisMark"] },
    Strikethrough: { cls: "cm-md-strike", marks: ["StrikethroughMark"] },
    InlineCode: { cls: "cm-md-code", marks: ["CodeMark"] },
    Link: { cls: "cm-md-link", marks: ["LinkMark", "URL", "LinkTitle"] },
};

const ATX_HEADING = /^ATXHeading([1-6])$/;
const SETEXT_HEADING = /^SetextHeading([12])$/;

const HIDE = Decoration.replace({});

// "---" is drawn as a horizontal rule while the cursor is elsewhere.
class RuleWidget extends WidgetType {
    eq() {
        return true;
    }
    toDOM() {
        const rule = document.createElement("span");
        rule.className = "cm-md-hr";
        rule.setAttribute("aria-hidden", "true");
        return rule;
    }
}
const RULE = Decoration.replace({ widget: new RuleWidget() });

const lineDeco = (cls) => Decoration.line({ class: cls });
const markDeco = (cls) => Decoration.mark({ class: cls });

export function computeDecorations(state, ranges) {
    const selection = state.selection.ranges;
    const touches = (from, to) => selection.some((r) => r.from <= to && r.to >= from);
    const out = [];

    // One line decoration for every line a block node covers.
    const eachLine = (node, cls) => {
        let pos = node.from;
        while (pos <= node.to) {
            const l = state.doc.lineAt(pos);
            out.push(lineDeco(cls).range(l.from));
            pos = l.to + 1;
        }
    };

    // Hide a leading mark (and the space after it) unless the cursor is on its line.
    const hideLeading = (node) => {
        const l = state.doc.lineAt(node.from);
        if (!touches(l.from, l.to)) {
            out.push(HIDE.range(node.from, Math.min(node.to + 1, l.to)));
        }
    };

    for (const { from, to } of ranges) {
        syntaxTree(state).iterate({
            from,
            to,
            enter(node) {
                const name = node.name;

                const atx = ATX_HEADING.exec(name);
                if (atx) {
                    out.push(lineDeco(`cm-md-h cm-md-h${atx[1]}`).range(state.doc.lineAt(node.from).from));
                    return;
                }

                const setext = SETEXT_HEADING.exec(name);
                if (setext) {
                    out.push(lineDeco(`cm-md-h cm-md-h${setext[1]}`).range(state.doc.lineAt(node.from).from));
                    return;
                }

                if (name === "HeaderMark") {
                    // Only "# " style marks hide; a setext underline stays as typed.
                    if (node.node.parent && ATX_HEADING.test(node.node.parent.name)) {
                        hideLeading(node);
                    }
                    return;
                }

                if (name === "Blockquote") {
                    eachLine(node, "cm-md-quote");
                    return;
                }
                if (name === "QuoteMark") {
                    hideLeading(node);
                    return;
                }

                if (name === "FencedCode") {
                    eachLine(node, "cm-md-fence");
                    return;
                }

                if (name === "ListMark") {
                    out.push(markDeco("cm-md-list-mark").range(node.from, node.to));
                    return;
                }

                if (name === "HorizontalRule") {
                    const l = state.doc.lineAt(node.from);
                    if (touches(l.from, l.to)) {
                        out.push(lineDeco("cm-md-hr-source").range(l.from));
                    } else if (node.to > node.from) {
                        out.push(RULE.range(node.from, node.to));
                    }
                    return;
                }

                if (name === "Table") {
                    eachLine(node, "cm-md-table");
                    return;
                }
                if (name === "TableDelimiter" && node.to > node.from) {
                    out.push(markDeco("cm-md-table-delim").range(node.from, node.to));
                    return;
                }

                const inline = INLINE[name];
                if (inline) {
                    out.push(markDeco(inline.cls).range(node.from, node.to));
                    return;
                }

                // A syntax mark: hide it unless the cursor is inside its parent span.
                const parent = node.node.parent;
                const rule = parent && INLINE[parent.name];
                if (rule && rule.marks.includes(name) && node.to > node.from && !touches(parent.from, parent.to)) {
                    out.push(HIDE.range(node.from, node.to));
                }
            },
        });
    }

    // `true` sorts the ranges, which CodeMirror requires.
    return Decoration.set(out, true);
}
