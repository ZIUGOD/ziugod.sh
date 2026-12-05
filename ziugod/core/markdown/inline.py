"""Obsidian inline syntax for markdown-it: ==highlight==, %%comment%%, [[links]].

The flanking and matching rules mirror editor/src/syntax.js.
"""

import re

from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml
from markdown_it.rules_inline.state_inline import Delimiter, StateInline

from .slugs import heading_slug

WIKILINK = re.compile(r"\[\[([^\[\]\n]+?)\]\]")
# Inside tables Obsidian writes the alias pipe as "\|".
ALIAS_PIPE = re.compile(r"\\?\|")


# --- ==highlight== -----------------------------------------------------------


def _highlight_tokenize(state: StateInline, silent: bool) -> bool:
    if silent or state.src[state.pos] != "=":
        return False
    scanned = state.scanDelims(state.pos, True)
    if scanned.length < 2:
        return False
    token = state.push("text", "", 0)
    token.content = "=" * scanned.length
    # "===" and longer runs are plain text.
    if scanned.length == 2:
        state.delimiters.append(
            Delimiter(
                marker=ord("="),
                length=0,  # no "rule of three" for this marker
                token=len(state.tokens) - 1,
                end=-1,
                open=scanned.can_open,
                close=scanned.can_close,
            )
        )
    state.pos += scanned.length
    return True


def _highlight_pairs(state: StateInline, delimiters: list[Delimiter]) -> None:
    for start in delimiters:
        if start.marker != ord("=") or start.end == -1:
            continue
        end = delimiters[start.end]
        for delimiter, kind, nesting in (
            (start, "mark_open", 1),
            (end, "mark_close", -1),
        ):
            token = state.tokens[delimiter.token]
            token.type, token.tag, token.nesting = kind, "mark", nesting
            token.markup, token.content = "==", ""


def _highlight_postprocess(state: StateInline) -> None:
    _highlight_pairs(state, state.delimiters)
    for meta in state.tokens_meta:
        if meta and "delimiters" in meta:
            _highlight_pairs(state, meta["delimiters"])


# --- %%comment%% -------------------------------------------------------------


def _comment(state: StateInline, silent: bool) -> bool:
    if not state.src.startswith("%%", state.pos):
        return False
    end = state.src.find("%%", state.pos + 2)
    if end < 0 or end + 2 > state.posMax:
        return False
    state.pos = end + 2  # no token: comments never reach the page
    return True


# --- [[wikilink]] ------------------------------------------------------------


def parse_wikilink(inner: str) -> dict[str, str]:
    """Split the text between the brackets into target, heading and alias."""
    alias = ""
    pipe = ALIAS_PIPE.search(inner)
    if pipe and pipe.start() > 0 and pipe.end() < len(inner):
        inner, alias = inner[: pipe.start()], inner[pipe.end() :].strip()
    target, _, heading = inner.partition("#")
    return {"target": target.strip(), "heading": heading.strip(), "alias": alias}


def wikilink_label(meta: dict[str, str]) -> str:
    if meta["alias"]:
        return meta["alias"]
    return " > ".join(part for part in (meta["target"], meta["heading"]) if part)


def _wikilink(state: StateInline, silent: bool) -> bool:
    match = WIKILINK.match(state.src, state.pos, state.posMax)
    if not match or not match.group(1).strip():
        return False
    if not silent:
        token = state.push("wikilink", "", 0)
        token.meta = parse_wikilink(match.group(1))
    state.pos = match.end()
    return True


def _render_wikilink(self, tokens, idx, options, env) -> str:
    meta = tokens[idx].meta
    label = escapeHtml(wikilink_label(meta))
    anchor = f"#{heading_slug(meta['heading'])}" if meta["heading"] else ""

    if not meta["target"]:
        href = anchor
    else:
        urls = env.get("wikilinks", {})
        url = urls.get(meta["target"]) or urls.get(meta["target"].casefold())
        href = url + anchor if url else ""

    if not href:
        return (
            '<span class="md-wikilink md-wikilink-missing" '
            f'title="No note with this title">{label}</span>'
        )
    return f'<a class="md-wikilink" href="{escapeHtml(href)}">{label}</a>'


# --- Plugins -----------------------------------------------------------------


def highlight_and_comments(md: MarkdownIt) -> None:
    md.inline.ruler.before("emphasis", "highlight", _highlight_tokenize)
    md.inline.ruler2.before("emphasis", "highlight", _highlight_postprocess)
    md.inline.ruler.before("emphasis", "comment", _comment)


def wikilinks(md: MarkdownIt) -> None:
    md.inline.ruler.before("link", "wikilink", _wikilink)
    md.add_render_rule("wikilink", _render_wikilink)
