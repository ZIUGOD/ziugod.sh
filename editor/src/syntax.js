// The Markdown dialect of the editor. It must match the server renderer
// (ziugod/core/markdown/): CommonMark + tables, strikethrough, task lists, bare
// URLs, plus the Obsidian additions ==highlight==, [[wikilink]] and %%comment%%.

import { markdown } from "@codemirror/lang-markdown";
import { StreamLanguage } from "@codemirror/language";
import { css } from "@codemirror/lang-css";
import { html } from "@codemirror/lang-html";
import { javascript } from "@codemirror/lang-javascript";
import { json } from "@codemirror/lang-json";
import { python } from "@codemirror/lang-python";
import { sql } from "@codemirror/lang-sql";
import { shell } from "@codemirror/legacy-modes/mode/shell";
import { Autolink, Strikethrough, Table, TaskList } from "@lezer/markdown";

const EQUALS = 61;
const PERCENT = 37;
const BRACKET = 91;

const SPACE_OR_EDGE = /^$|\s/;
const PUNCTUATION = /[\p{P}\p{S}]/u;

const HighlightDelimiter = { resolve: "Highlight", mark: "HighlightMark" };

// ==highlight==, with the same flanking rules CommonMark uses for "**".
const Highlight = {
    defineNodes: ["Highlight", "HighlightMark"],
    parseInline: [
        {
            name: "Highlight",
            parse(cx, next, pos) {
                if (next !== EQUALS || cx.char(pos + 1) !== EQUALS || cx.char(pos + 2) === EQUALS) {
                    return -1;
                }
                const before = cx.slice(Math.max(pos - 1, cx.offset), pos);
                if (before === "=") {
                    return -1;
                }
                const after = cx.slice(pos + 2, Math.min(pos + 3, cx.end));
                const spaceBefore = SPACE_OR_EDGE.test(before);
                const spaceAfter = SPACE_OR_EDGE.test(after);
                const punctBefore = PUNCTUATION.test(before);
                const punctAfter = PUNCTUATION.test(after);
                return cx.addDelimiter(
                    HighlightDelimiter,
                    pos,
                    pos + 2,
                    !spaceAfter && (!punctAfter || spaceBefore || punctBefore),
                    !spaceBefore && (!punctBefore || spaceAfter || punctAfter),
                );
            },
            after: "Emphasis",
        },
    ],
};

// %%comment%%: dimmed while editing, absent from the rendered page.
const ObsidianComment = {
    defineNodes: ["ObsidianComment"],
    parseInline: [
        {
            name: "ObsidianComment",
            parse(cx, next, pos) {
                if (next !== PERCENT || cx.char(pos + 1) !== PERCENT) {
                    return -1;
                }
                const close = cx.slice(pos + 2, cx.end).indexOf("%%");
                if (close < 0) {
                    return -1;
                }
                return cx.addElement(cx.elt("ObsidianComment", pos, pos + close + 4));
            },
        },
    ],
};

// [[target]], [[target|alias]], [[target#heading]], [[#heading]].
// Inside tables the pipe is written "\|", as in Obsidian.
const WIKILINK = /^\[\[([^[\]\n]+?)\]\]/;

const WikiLink = {
    defineNodes: ["WikiLink", "WikiLinkMark", "WikiLinkTarget", "WikiLinkAlias"],
    parseInline: [
        {
            name: "WikiLink",
            parse(cx, next, pos) {
                if (next !== BRACKET || cx.char(pos + 1) !== BRACKET) {
                    return -1;
                }
                const match = WIKILINK.exec(cx.slice(pos, cx.end));
                if (!match || !match[1].trim()) {
                    return -1;
                }
                const inner = match[1];
                const end = pos + match[0].length;
                const children = [cx.elt("WikiLinkMark", pos, pos + 2)];
                const pipe = /\\?\|/.exec(inner);
                if (pipe && pipe.index > 0 && pipe.index + pipe[0].length < inner.length) {
                    const pipeFrom = pos + 2 + pipe.index;
                    children.push(
                        cx.elt("WikiLinkTarget", pos + 2, pipeFrom),
                        cx.elt("WikiLinkMark", pipeFrom, pipeFrom + pipe[0].length),
                        cx.elt("WikiLinkAlias", pipeFrom + pipe[0].length, end - 2),
                    );
                } else {
                    children.push(cx.elt("WikiLinkTarget", pos + 2, end - 2));
                }
                children.push(cx.elt("WikiLinkMark", end - 2, end));
                return cx.addElement(cx.elt("WikiLink", pos, end, children));
            },
            before: "Link",
        },
    ],
};

// #tags: the rules of ziugod/core/markdown/tags.py, tested against the same cases
// (test/tag-cases.json). Keep TAG_MAX_LENGTH in sync (a server test compares).
export const TAG_MAX_LENGTH = 64;
const HASH = 35;
// A character of a tag name: letters, digits, "_", "-" and combining accents.
export const TAG_CHARS = "\\p{L}\\p{N}_\\u0300-\\u036f-";
const TAG = new RegExp(`^#([${TAG_CHARS}]+(?:/[${TAG_CHARS}]+)*)`, "u");

const Hashtag = {
    defineNodes: ["Hashtag"],
    parseInline: [
        {
            name: "Hashtag",
            parse(cx, next, pos) {
                if (next !== HASH || (pos > cx.offset && !/\s/.test(cx.slice(pos - 1, pos)))) {
                    return -1;
                }
                const match = TAG.exec(cx.slice(pos, cx.end));
                if (!match) {
                    return -1;
                }
                const name = match[1].normalize("NFC");
                if ([...name].length > TAG_MAX_LENGTH || !/\p{L}/u.test(name)) {
                    return -1;
                }
                return cx.addElement(cx.elt("Hashtag", pos, pos + match[0].length));
            },
        },
    ],
};

// The bare HTML tags the page accepts, plus <summary>. Keep in sync with
// HTML_TAGS in ziugod/core/markdown/extras.py (a server test compares the two).
export const HTML_TAGS = ["u", "kbd", "mark", "small", "sup", "sub"];

const ANGLE = 60;
const HTML_TAG = new RegExp(`^<(/?)(${[...HTML_TAGS, "summary"].join("|")})>`, "i");
const htmlName = (tag) => `Html_${tag}`;
const HTML_DELIMITERS = Object.fromEntries(
    [...HTML_TAGS, "summary"].map((tag) => [tag, { resolve: htmlName(tag), mark: "HtmlMark" }]),
);

const HtmlTags = {
    defineNodes: ["HtmlMark", ...Object.keys(HTML_DELIMITERS).map(htmlName)],
    parseInline: [
        {
            name: "HtmlTags",
            parse(cx, next, pos) {
                if (next !== ANGLE) {
                    return -1;
                }
                const match = HTML_TAG.exec(cx.slice(pos, Math.min(pos + 12, cx.end)));
                if (!match) {
                    return -1;
                }
                const closing = Boolean(match[1]);
                return cx.addDelimiter(HTML_DELIMITERS[match[2].toLowerCase()], pos, pos + match[0].length, !closing, closing);
            },
            before: "HTMLTag",
        },
    ],
};

const DOLLAR = 36;
// "$$ … $$" may span the lines of a paragraph. "$x$" needs text right inside the
// dollars and no digit right outside, so "$5 and $10" stays money.
const BLOCK_MATH = /^\$\$(?!\$)([\s\S]+?)\$\$/;
const INLINE_MATH = /^\$(?![\s$])((?:\\[\s\S]|[^\\$\n])+?)(?<!\s)\$(?!\d)/;

const MathSyntax = {
    defineNodes: ["InlineMath", "BlockMath", "MathMark"],
    parseInline: [
        {
            name: "Math",
            parse(cx, next, pos) {
                if (next !== DOLLAR) {
                    return -1;
                }
                const rest = cx.slice(pos, cx.end);
                let match = BLOCK_MATH.exec(rest);
                const block = Boolean(match);
                if (!match) {
                    if (/\d/.test(cx.slice(Math.max(pos - 1, cx.offset), pos))) {
                        return -1;
                    }
                    match = INLINE_MATH.exec(rest);
                }
                if (!match) {
                    return -1;
                }
                const size = block ? 2 : 1;
                const end = pos + match[0].length;
                return cx.addElement(
                    cx.elt(block ? "BlockMath" : "InlineMath", pos, end, [
                        cx.elt("MathMark", pos, pos + size),
                        cx.elt("MathMark", end - size, end),
                    ]),
                );
            },
            after: "Escape",
        },
    ],
};

// "[^label]": a footnote reference, or the start of its definition.
const FOOTNOTE = /^\[\^([^\]\s]+)\]/;

const Footnote = {
    defineNodes: ["FootnoteRef", "FootnoteMark"],
    parseInline: [
        {
            name: "Footnote",
            parse(cx, next, pos) {
                if (next !== BRACKET) {
                    return -1;
                }
                const match = FOOTNOTE.exec(cx.slice(pos, cx.end));
                if (!match) {
                    return -1;
                }
                const end = pos + match[0].length;
                return cx.addElement(
                    cx.elt("FootnoteRef", pos, end, [cx.elt("FootnoteMark", pos, pos + 2), cx.elt("FootnoteMark", end - 1, end)]),
                );
            },
            before: "Link",
        },
    ],
};

const TABLE_DELIMITER_ROW =/^[^\n]*\n(?=[^\n]*\|)[ \t|:-]*-[ \t|:-]*(?:\n|$)/;
const DASH_RULE = /^-{3,}[ \t]*$/;

// The page ends a table at a "---" line and draws a rule. The stock parser would
// instead turn the whole table into a setext heading.
const RuleEndsTable = {
    parseBlock: [
        {
            name: "RuleEndsTable",
            endLeaf: (_, line, leaf) => DASH_RULE.test(line.text.slice(line.pos)) && TABLE_DELIMITER_ROW.test(leaf.content),
        },
    ],
};

// Titles and statuses are a single line: inline formatting only, no blocks and
// no links (a title is itself shown inside links).
const INLINE_ONLY = {
    remove: [
        "LinkReference",
        "IndentedCode",
        "FencedCode",
        "Blockquote",
        "HorizontalRule",
        "BulletList",
        "OrderedList",
        "ListItem",
        "ATXHeading",
        "HTMLBlock",
        "SetextHeading",
        "HTMLTag",
        "Link",
        "Image",
        "LinkEnd",
        "Autolink",
    ],
};

// Languages colored inside fenced code blocks.
const CODE_LANGUAGES = [
    [["python", "py"], () => python().language],
    [["javascript", "js", "jsx", "mjs"], () => javascript({ jsx: true }).language],
    [["typescript", "ts", "tsx"], () => javascript({ jsx: true, typescript: true }).language],
    [["html", "htm", "xml", "django", "jinja"], () => html().language],
    [["css", "scss"], () => css().language],
    [["json"], () => json().language],
    [["sql", "sqlite"], () => sql().language],
    [["bash", "sh", "shell", "zsh", "console"], () => StreamLanguage.define(shell)],
];

const cache = new Map();

export function codeLanguage(info) {
    const name = info.trim().split(/\s+/)[0].toLowerCase();
    const entry = CODE_LANGUAGES.find(([names]) => names.includes(name));
    if (!entry) {
        return null;
    }
    if (!cache.has(entry)) {
        cache.set(entry, entry[1]());
    }
    return cache.get(entry);
}

export function markdownSupport({ inline = false } = {}) {
    if (inline) {
        return markdown({
            extensions: [Strikethrough, Highlight, ObsidianComment, HtmlTags, INLINE_ONLY],
            addKeymap: false,
        });
    }
    return markdown({
        extensions: [
            Table,
            RuleEndsTable,
            TaskList,
            Strikethrough,
            Autolink,
            Highlight,
            ObsidianComment,
            WikiLink,
            Footnote,
            MathSyntax,
            HtmlTags,
            Hashtag,
            // The page never treats raw HTML as a block, so neither does the editor.
            { remove: ["HTMLBlock"] },
        ],
        codeLanguages: codeLanguage,
    });
}

// Obsidian callout types and aliases, grouped by color. Keep in sync with
// ziugod/core/markdown/callouts.py (a server test compares the two).
export const CALLOUT_GROUPS = {
    info: ["note", "info", "todo", "abstract", "summary", "tldr"],
    success: ["tip", "hint", "important", "success", "check", "done"],
    warning: ["warning", "caution", "attention", "question", "help", "faq"],
    danger: ["danger", "error", "failure", "fail", "missing", "bug"],
    example: ["example"],
    quote: ["quote", "cite"],
};

export function calloutGroup(type) {
    const name = type.toLowerCase();
    const found = Object.entries(CALLOUT_GROUPS).find(([, names]) => names.includes(name));
    return found ? found[0] : "info";
}
