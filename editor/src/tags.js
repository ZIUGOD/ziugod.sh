// Suggestions while a #tag is being typed. The names come with the page, so
// nothing is asked from the server while writing.

import { syntaxTree } from "@codemirror/language";

import { TAG_CHARS } from "./syntax.js";

const WRITING = new RegExp(`#[${TAG_CHARS}/]*`, "u");
// Places where "#" is not the start of a tag.
const NO_TAGS = new Set([
    "FencedCode",
    "CodeBlock",
    "InlineCode",
    "URL",
    "WikiLink",
    "ObsidianComment",
    "InlineMath",
    "BlockMath",
]);

export function tagCompletions(names) {
    return (context) => {
        const word = context.matchBefore(new RegExp(`${WRITING.source}$`, "u"));
        if (!word) {
            return null;
        }
        const line = context.state.doc.lineAt(word.from);
        const startsLine = word.from === line.from;
        if (!startsLine && !/\s/.test(context.state.sliceDoc(word.from - 1, word.from))) {
            return null;
        }
        // A lone "#" at the start of a line is most likely a heading.
        if (startsLine && word.text === "#" && !context.explicit) {
            return null;
        }
        for (let node = syntaxTree(context.state).resolveInner(context.pos, -1); node; node = node.parent) {
            if (NO_TAGS.has(node.name)) {
                return null;
            }
        }
        const typed = word.text.slice(1).toLowerCase();
        // A tag already written in full needs no suggestion: Enter stays Enter.
        const options = names.filter((name) => name !== typed).map((name) => ({ label: `#${name}` }));
        return options.length ? { from: word.from, options } : null;
    };
}
