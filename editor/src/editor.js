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
// The decoration rules live in decorations.js (pure, tested in Node).

import { EditorState } from "@codemirror/state";
import { EditorView, ViewPlugin, drawSelection, keymap } from "@codemirror/view";
import { defaultKeymap, history, historyKeymap } from "@codemirror/commands";
import { markdown, markdownLanguage } from "@codemirror/lang-markdown";
import { computeDecorations } from "./decorations.js";

const livePreview = ViewPlugin.fromClass(
    class {
        constructor(view) {
            this.decorations = computeDecorations(view.state, view.visibleRanges);
        }
        update(update) {
            if (update.docChanged || update.selectionSet || update.viewportChanged) {
                this.decorations = computeDecorations(update.view.state, update.view.visibleRanges);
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

    // Keep the "content is required" rule friendly for keyboard users.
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
