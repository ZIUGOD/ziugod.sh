"""#tags written in the text of a note, as in Obsidian.

A tag starts a line or follows a space, may be nested with "/" and needs at
least one letter: "#linux/wsl" is a tag, "#1984" and "page#top" are not. Code,
comments and links never hold tags. editor/src/syntax.js follows the same rules
and both are tested against editor/test/tag-cases.json.
"""

import re
import unicodedata

from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml
from markdown_it.rules_core import StateCore
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token

# Longest tag name, "#" aside. Baked into the database schema.
TAG_MAX_LENGTH = 64

# Combining accents are accepted for text pasted in decomposed form.
_SEGMENT = r"[\w\u0300-\u036f-]+"
_NAME = re.compile(rf"{_SEGMENT}(?:/{_SEGMENT})*")
_TAG = re.compile(rf"#({_NAME.pattern})")


def tag_key(name: str) -> str:
    """The stored form of a tag name (case does not matter), or "" if invalid."""
    key = unicodedata.normalize("NFC", name).casefold()
    if len(key) > TAG_MAX_LENGTH or not _NAME.fullmatch(key):
        return ""
    return key if any(char.isalpha() for char in key) else ""


def with_parents(key: str) -> list[str]:
    """ "linux/wsl" also files a note under "linux"."""
    parts = key.split("/")
    names = ("/".join(parts[:end]) for end in range(1, len(parts) + 1))
    return [name for name in names if tag_key(name)]


def _tag(state: StateInline, silent: bool) -> bool:
    if state.src[state.pos] != "#":
        return False
    if state.pos > 0 and not state.src[state.pos - 1].isspace():
        return False
    match = _TAG.match(state.src, state.pos, state.posMax)
    if not match or not tag_key(match.group(1)):
        return False
    if not silent:
        token = state.push("tag", "", 0)
        token.content = match.group(0)
    state.pos = match.end()
    return True


def _as_text(children: list[Token], inside_link: bool) -> None:
    """A link cannot hold another one, and an image's alt is plain text."""
    depth = 0
    for token in children:
        if token.type == "link_open":
            depth += 1
        elif token.type == "link_close":
            depth -= 1
        elif token.type == "tag" and (inside_link or depth):
            token.type = "text"
        if token.type == "image":
            _as_text(token.children or [], True)


def _tags_outside_links(state: StateCore) -> None:
    for token in state.tokens:
        if token.type == "inline":
            _as_text(token.children or [], False)


def _render_tag(self, tokens, idx, options, env) -> str:
    written = tokens[idx].content
    address = env.get("tag_url")
    label = escapeHtml(written)
    if not address:
        return f'<span class="md-tag">{label}</span>'
    url = escapeHtml(address(tag_key(written[1:])))
    return f'<a class="md-tag" href="{url}">{label}</a>'


def hashtags(md: MarkdownIt) -> None:
    md.inline.ruler.before("link", "tag", _tag)
    md.core.ruler.push("tags_outside_links", _tags_outside_links)
    md.add_render_rule("tag", _render_tag)
