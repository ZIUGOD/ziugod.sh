// Shared by the editor tests: builds a state with the real dialect and lists the
// decorations the live preview would draw.

import { EditorSelection, EditorState } from "@codemirror/state";

import { computeDecorations, focusState } from "../src/decorations.js";
import { markdownSupport } from "../src/syntax.js";

export function makeState(doc, { cursor = doc.length, head = cursor, inline = false, extensions = [] } = {}) {
    return EditorState.create({
        doc,
        selection: EditorSelection.single(cursor, head),
        extensions: [markdownSupport({ inline }), ...extensions],
    });
}

export function listDecorations(set, length) {
    const found = [];
    set.between(0, length, (from, to, value) => {
        const cls = value.spec.class;
        const widget = value.spec.widget;
        const kind = widget || !cls ? "replace" : from === to ? "line" : "mark";
        found.push({ kind, from, to, cls, widget, style: value.spec.attributes?.style });
    });
    return found;
}

// Decorations for `doc` with the cursor at `cursor` (default: end).
export function decorate(doc, cursor = doc.length, options = {}) {
    const state = makeState(doc, { cursor, ...options });
    return listDecorations(computeDecorations(state, [{ from: 0, to: doc.length }]), doc.length);
}

// A state as the editor sees it before it has ever been focused.
export function decorateUnfocused(doc) {
    return decorate(doc, 0, { extensions: [focusState] });
}

export const hidden = (found) => found.filter((d) => d.kind === "replace" && !d.widget).map((d) => [d.from, d.to]);
export const widgets = (found, name) => found.filter((d) => d.widget?.constructor.name === name);
export const withClass = (found, cls) => found.filter((d) => d.cls && d.cls.split(" ").includes(cls));
