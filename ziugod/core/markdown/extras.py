"""The rest of what Obsidian shows: a few HTML tags, images and math.

Raw HTML stays disabled. The tags below are recognised as syntax of their own,
only in their bare form (no attributes) and only when properly closed, so a
note can neither inject attributes or scripts nor leave an element open.
"""

import re

from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml
from markdown_it.rules_block import StateBlock
from markdown_it.rules_inline import StateInline

from .limits import lines_ahead

# Keep in sync with HTML_TAGS in editor/src/syntax.js (a server test compares).
HTML_TAGS = ("u", "kbd", "mark", "small", "sup", "sub")

_OPEN_TAG = re.compile(rf"<({'|'.join(HTML_TAGS)})>", re.IGNORECASE | re.ASCII)
_ANY_TAG = re.compile(rf"<(/?)({'|'.join(HTML_TAGS)})>", re.IGNORECASE | re.ASCII)
_LINE_BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)

_DETAILS_OPEN = re.compile(r"<details( open)?>[ \t]*", re.IGNORECASE)
_DETAILS_CLOSE = re.compile(r"</details>[ \t]*", re.IGNORECASE)
_SUMMARY = re.compile(r"[ \t]*<summary>(.*?)</summary>[ \t]*", re.IGNORECASE)
_FENCE = re.compile(r"(`{3,}|~{3,})")

# "![alt|300](url)" or "![alt|300x200](url)", as in Obsidian.
_IMAGE_SIZE = re.compile(r"^(.*?)\|(\d{1,4})(?:x(\d{1,4}))?$", re.DOTALL)
_REMOTE = re.compile(r"https?://", re.IGNORECASE)


# --- Inline tags -------------------------------------------------------------


def _tag_pairs(src: str) -> dict[int, re.Match]:
    """For each opening tag, by where it ends, the closing tag that matches it."""
    pairs: dict[int, re.Match] = {}
    unclosed: dict[str, list[int]] = {}
    for match in _ANY_TAG.finditer(src):
        waiting = unclosed.setdefault(match.group(2).lower(), [])
        if not match.group(1):
            waiting.append(match.end())
        elif waiting:
            pairs[waiting.pop()] = match
    return pairs


def _closing_tag(state: StateInline, opened: int) -> re.Match | None:
    """The tag closing the one that ends at ``opened``, within the current text."""
    # Paired once per text: looking ahead from every tag would take quadratic time.
    pairs = getattr(state, "tag_pairs", None)
    if pairs is None:
        pairs = state.tag_pairs = _tag_pairs(state.src)
    closing = pairs.get(opened)
    return closing if closing and closing.end() <= state.posMax else None


def _html_tag(state: StateInline, silent: bool) -> bool:
    if state.src[state.pos] != "<":
        return False
    line_break = _LINE_BREAK.match(state.src, state.pos, state.posMax)
    if line_break:
        if not silent:
            state.push("hardbreak", "br", 0)
        state.pos = line_break.end()
        return True

    opening = _OPEN_TAG.match(state.src, state.pos, state.posMax)
    if not opening:
        return False
    name = opening.group(1).lower()
    closing = _closing_tag(state, opening.end())
    if not closing:
        return False

    if not silent:
        end = state.posMax
        state.pos, state.posMax = opening.end(), closing.start()
        state.push("html_tag_open", name, 1)
        state.md.inline.tokenize(state)
        state.push("html_tag_close", name, -1)
        state.posMax = end
    state.pos = closing.end()
    return True


# --- <details> blocks --------------------------------------------------------


def _text(state: StateBlock, number: int) -> str:
    return state.src[state.bMarks[number] + state.tShift[number] : state.eMarks[number]]


def _details_end(state: StateBlock, start: int, end: int) -> int | None:
    """The line closing the <details> opened on ``start``, skipping code."""
    depth = 1
    fence = ""
    for number in lines_ahead(state, start, end):
        text = _text(state, number)
        # Only fences and tags matter, and both start with one of these.
        if not text.startswith(("<", "`", "~")):
            continue
        marker = _FENCE.match(text)
        if fence:
            if marker and marker.group(1).startswith(fence):
                fence = ""
            continue
        if marker:
            fence = marker.group(1)
        elif _DETAILS_OPEN.match(text):
            depth += 1
        elif _DETAILS_CLOSE.fullmatch(text):
            depth -= 1
            if depth == 0:
                return number
    return None


def _details(state: StateBlock, start: int, end: int, silent: bool) -> bool:
    if state.is_code_block(start):
        return False
    first = _text(state, start)
    opening = _DETAILS_OPEN.match(first)
    if not opening:
        return False
    rest = first[opening.end() :]
    summary = _SUMMARY.fullmatch(rest) if rest else None
    if rest and not summary:
        return False
    close = _details_end(state, start, end)
    if close is None:
        return False
    if silent:
        return True

    body = start + 1
    if not summary:
        # The summary may sit on its own line below <details>.
        while body < close and state.isEmpty(body):
            body += 1
        if body < close:
            summary = _SUMMARY.fullmatch(_text(state, body))
            body = body + 1 if summary else start + 1

    token = state.push("details_open", "details", 1)
    token.attrSet("class", "md-details")
    if opening.group(1):
        token.attrSet("open", "open")
    token.map = [start, close + 1]

    state.push("summary_open", "summary", 1)
    inline = state.push("inline", "", 0)
    inline.content = summary.group(1).strip() if summary else "Details"
    inline.children = []
    state.push("summary_close", "summary", -1)

    old_parent, old_max = state.parentType, state.lineMax
    state.parentType, state.lineMax = "details", close
    state.md.block.tokenize(state, body, close)
    state.parentType, state.lineMax = old_parent, old_max

    state.push("details_close", "details", -1)
    state.line = close + 1
    return True


# --- Images ------------------------------------------------------------------


def _render_image(self, tokens, idx, options, env) -> str:
    token = tokens[idx]
    source = str(token.attrGet("src") or "")
    alt = self.renderInlineAsText(token.children or [], options, env)
    # Only web addresses: no data: payloads and no requests to this site's own URLs.
    if not _REMOTE.match(source):
        return escapeHtml(alt)

    size = ""
    sized = _IMAGE_SIZE.match(alt)
    if sized:
        alt, width, height = sized.groups()
        size = f' width="{width}"' + (f' height="{height}"' if height else "")
    title = token.attrGet("title")
    extra = f' title="{escapeHtml(str(title))}"' if title else ""
    return (
        f'<img class="md-image" src="{escapeHtml(source)}" alt="{escapeHtml(alt)}"'
        f'{size}{extra} loading="lazy" decoding="async" referrerpolicy="no-referrer">'
    )


# --- Math --------------------------------------------------------------------


def render_math(content: str, options: dict) -> str:
    """Leave the TeX, escaped, for static/core/js/math.js to typeset."""
    return escapeHtml(content.strip())


def _render_math_inline(self, tokens, idx, options, env) -> str:
    return f'<span class="md-math">{render_math(tokens[idx].content, {})}</span>'


def _render_math_inline_block(self, tokens, idx, options, env) -> str:
    return f'<span class="md-math md-math-block">{render_math(tokens[idx].content, {})}</span>'


def _render_math_block(self, tokens, idx, options, env) -> str:
    return f'<div class="md-math md-math-block">{render_math(tokens[idx].content, {})}</div>\n'


# --- Plugins -----------------------------------------------------------------


def html_tags(md: MarkdownIt) -> None:
    md.inline.ruler.before("emphasis", "html_tag", _html_tag)


def details_blocks(md: MarkdownIt) -> None:
    md.block.ruler.before(
        "fence", "details", _details, {"alt": ["paragraph", "blockquote", "list"]}
    )


def remote_images(md: MarkdownIt) -> None:
    md.add_render_rule("image", _render_image)


def math_renderers(md: MarkdownIt) -> None:
    """Replace the renderers of mdit_py_plugins.dollarmath."""
    md.add_render_rule("math_inline", _render_math_inline)
    md.add_render_rule("math_inline_double", _render_math_inline_block)
    md.add_render_rule("math_block", _render_math_block)
    md.add_render_rule("math_block_label", _render_math_block)
