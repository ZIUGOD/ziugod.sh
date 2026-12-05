"""Bounds that keep rendering time proportional to the size of a note.

A few rules search ahead for something that closes what a line or a character
opened. Repeated without ever closing, such openings would make the parser read
the same text over and over, and a small note could occupy a worker for minutes.
"""

import re

from linkify_it import LinkifyIt
from markdown_it import MarkdownIt
from markdown_it.rules_block import StateBlock
from markdown_it.rules_inline import StateInline

# Lines that all the block rules together may read ahead while parsing one text.
# Notes that close what they open stay far below it; past it, an opening is
# shown as ordinary text.
LOOKAHEAD_LINES = 400_000

# Longest address that becomes a link by itself (a [text](url) link has no limit).
MAX_BARE_URL = 2048
MAX_SCHEME = 32

_BUDGET = "lookahead_lines"
# RFC 3986: scheme = ALPHA *( ALPHA / DIGIT / "+" / "-" / "." )
_SCHEME = re.compile(r"(?:^|[^a-z0-9.+-])([a-z][a-z0-9.+-]*)$", re.IGNORECASE)
_SPACE = re.compile(r"\s")
_WORD = re.compile(r"\S+")


def lines_ahead(state: StateBlock, start: int, end: int):
    """The lines after ``start``, for a rule looking for the one that closes it."""
    left = state.env.setdefault(_BUDGET, [LOOKAHEAD_LINES])
    for number in range(start + 1, end):
        if left[0] <= 0:
            return
        left[0] -= 1
        yield number


def _bare_link(state: StateInline, silent: bool) -> bool:
    """markdown-it's inline "linkify" rule, reading only around the "://".

    The original searches all the text gathered so far for the scheme and copies
    the rest of the source for the address, each time it meets "://".
    """
    pos = state.pos
    if state.linkLevel > 0 or not state.src.startswith("://", pos, state.posMax):
        return False

    tail = state.pending[-(MAX_SCHEME + 1) :]
    scheme = _SCHEME.search(tail)
    # A match at the very start of a full tail is the end of a longer word.
    if not scheme or (scheme.start(1) == 0 and len(tail) > MAX_SCHEME):
        return False
    protocol = scheme.group(1)

    # An address ends at the first space, so nothing past it needs to be read.
    start = pos - len(protocol)
    space = _SPACE.search(state.src, pos, start + MAX_BARE_URL + 1)
    stop = space.start() if space else len(state.src)
    if stop - start > MAX_BARE_URL:
        return False
    link = state.md.linkify.match_at_start(state.src[start:stop])
    if not link:
        return False

    # A "*" at the end belongs to emphasis.
    url = link.url.rstrip("*")
    address = state.md.normalizeLink(url)
    if not state.md.validateLink(address):
        return False

    if not silent:
        state.pending = state.pending[: -len(protocol)]
        token = state.push("link_open", "a", 1)
        token.attrs = {"href": address}
        token.markup, token.info = "linkify", "auto"
        token = state.push("text", "", 0)
        token.content = state.md.normalizeLinkText(url)
        token = state.push("link_close", "a", -1)
        token.markup, token.info = "linkify", "auto"

    state.pos += len(url) - len(protocol)
    return True


def _words(text: str):
    """The words of ``text`` that may hold an address of a reasonable length."""
    for word in _WORD.finditer(text):
        found = word.group()
        if len(found) <= MAX_BARE_URL and (
            "@" in found or ":" in found or "//" in found
        ):
            yield word


class _WordByWord(LinkifyIt):
    """Looks for addresses one word at a time.

    An address holds no spaces, and the library takes quadratic time over a long
    run of text with many addresses in it.
    """

    def test(self, text: str) -> bool:
        return any(LinkifyIt.test(self, word.group()) for word in _words(text))

    def match(self, text: str) -> list | None:
        links = []
        for word in _words(text):
            for link in LinkifyIt.match(self, word.group()) or []:
                link.index += word.start()
                link.last_index += word.start()
                links.append(link)
        return links or None


def bounded_linkify(md: MarkdownIt) -> None:
    """Replace the two places that look for bare addresses with bounded ones."""
    md.linkify = _WordByWord()
    md.inline.ruler.at("linkify", _bare_link)
