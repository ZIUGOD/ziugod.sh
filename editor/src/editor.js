// Obsidian-style live Markdown editor.
//
// Progressive enhancement: the page ships a plain <textarea data-md-editor>.
// When this script runs it hides the textarea, mounts CodeMirror in its place
// and keeps the textarea value in sync, so the form and the server are
// unchanged. Without JavaScript the textarea keeps working.
//
// The server stays the authority: it re-renders the saved text with its own
// safety rules (see ziugod/core/rendering.py). This editor is visual only.
//
// Behaviour: formatting is applied as you type, and the Markdown syntax marks
// (**, #, `, [](), ...) are hidden while the cursor is outside that span and
// shown again as soon as the cursor enters it.

import { EditorState } from "@codemirror/state";
import { Decoration, EditorView, ViewPlugin, drawSelection, keymap } from "@codemirror/view";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { markdown, markdownLanguage } from "@codemirror/lang-markdown";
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

const HEADING = /^ATXHeading([1-6])$/;
const HIDE = Decoration.replace({});

function buildDecorations(view) {
    const { state } = view;
    const ranges = state.selection.ranges;
    const touches = (from, to) => ranges.some((r) => r.from <= to && r.to >= from);
    const out = [];

    for (const { from, to } of view.visibleRanges) {
        syntaxTree(state).iterate({
            from,
            to,
            enter(node) {
                const name = node.name;

                const heading = HEADING.exec(name);
                if (heading) {
                    const line = state.doc.lineAt(node.from);
                    out.push(Decoration.line({ class: `cm-md-h cm-md-h${heading[1]}` }).range(line.from));
                    return;
                }

                if (name === "HeaderMark") {
                    const line = state.doc.lineAt(node.from);
                    if (!touches(line.from, line.to)) {
                        const end = Math.min(node.to + 1, line.to);
                        out.push(HIDE.range(node.from, end));
                    }
                    return;
                }

                const inline = INLINE[name];
                if (inline) {
                    out.push(Decoration.mark({ class: inline.cls }).range(node.from, node.to));
                    return;
                }

                // A syntax mark: hide it unless the cursor is in its parent span.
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

const livePreview = ViewPlugin.fromClass(
    class {
        constructor(view) {
            this.decorations = buildDecorations(view);
        }
        update(update) {
            if (update.docChanged || update.selectionSet || update.viewportChanged) {
                this.decorations = buildDecorations(update.view);
            }
        }
    },
    { decorations: (plugin) => plugin.decorations },
);

function mount(textarea) {
    const host = document.createElement("div");
    host.className = "md-editor form-control";
    textarea.insertAdjacentElement("afterend", host);

    // The hidden textarea must not block submit with an invisible "required".
    textarea.removeAttribute("required");
    textarea.style.display = "none";

    const minHeight = `${Math.max(Number(textarea.rows) || 10, 6) * 1.65}em`;

    const view = new EditorView({
        parent: host,
        state: EditorState.create({
            doc: textarea.value,
            extensions: [
                history(),
                drawSelection(),
                EditorView.lineWrapping,
                keymap.of([...defaultKeymap, ...historyKeymap]),
                markdown({ base: markdownLanguage }),
                livePreview,
                EditorView.contentAttributes.of({
                    "aria-label": textarea.getAttribute("placeholder") || "Note content",
                    "aria-multiline": "true",
                }),
                EditorView.theme({ ".cm-content": { minHeight }, "&": { outline: "none" } }),
                EditorView.updateListener.of((update) => {
                    if (update.docChanged) {
                        textarea.value = update.state.doc.toString();
                    }
                }),
            ],
        }),
    });

    // Keep the server-side "content is required" rule friendly for keyboard users.
    const form = textarea.form;
    if (form) {
        form.addEventListener("submit", (event) => {
            if (!textarea.value.trim()) {
                event.preventDefault();
                view.focus();
            }
        });
    }

    // Clicking the field's <label> focuses the editor like it would the textarea.
    if (textarea.id) {
        const label = document.querySelector(`label[for="${textarea.id}"]`);
        if (label) {
            label.addEventListener("click", () => view.focus());
        }
    }

    return view;
}

document.querySelectorAll("textarea[data-md-editor]").forEach(mount);
