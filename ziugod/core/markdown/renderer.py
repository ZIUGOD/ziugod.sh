"""Markdown rendering for notes, titles and statuses.

Text is stored raw and rendered on read, in the dialect of the live editor
(editor/src/syntax.js). Safety rules:

- Raw HTML is escaped (``html=False``), never passed through. A few bare tags
  are recognised as syntax of their own (see extras.py).
- Images load only from http(s) addresses, without a referrer. Note that the
  image's server still sees the reader's IP: ``MARKDOWN_IMAGES=false`` turns
  them into links.
- markdown-it rejects ``javascript:``, ``vbscript:``, ``file:`` and ``data:``
  link targets.
- Outside links get ``rel="nofollow noopener noreferrer"``.
- Math is sent as escaped TeX and typeset in the browser.

The returned HTML is safe to mark as such only because of the rules above.
"""

from collections.abc import Callable, Iterable

from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml
from mdit_py_plugins.deflist import deflist_plugin
from mdit_py_plugins.dollarmath import dollarmath_plugin
from mdit_py_plugins.footnote import footnote_plugin

from core import config

from .blocks import obsidian_blocks
from .code import highlight_code
from .extras import details_blocks, html_tags, math_renderers, remote_images
from .inline import highlight_and_comments, wikilink_label, wikilinks
from .limits import bounded_linkify
from .tags import hashtags, tag_key

# Receives wikilink targets, returns {target (or its casefold): url}.
TitleResolver = Callable[[list[str]], dict[str, str]]
# Receives the stored form of a tag, returns the address listing its notes.
TagAddress = Callable[[str], str]


def _link_open(self, tokens, idx, options, env):
    # `self` is the renderer: markdown-it-py binds render rules as methods.
    tokens[idx].attrSet("rel", "nofollow noopener noreferrer")
    return self.renderToken(tokens, idx, options, env)


def _build_block_renderer() -> MarkdownIt:
    md = MarkdownIt(
        "commonmark",
        {
            "html": False,
            "breaks": config.MARKDOWN_BREAKS,
            "linkify": True,
            "highlight": highlight_code,
        },
    )
    md.enable(["table", "strikethrough", "linkify"])
    md.use(bounded_linkify)
    # Only URLs with a scheme (and e-mail addresses): "file.py" is not a link.
    md.linkify.set({"fuzzy_link": False})
    md.use(highlight_and_comments).use(wikilinks).use(obsidian_blocks)
    md.use(hashtags)
    md.use(html_tags).use(details_blocks)
    md.use(footnote_plugin).use(deflist_plugin)
    # "$5 and $10" stays money: no spaces inside the dollars, no digits around.
    md.use(
        dollarmath_plugin,
        allow_labels=False,
        allow_space=False,
        allow_digits=False,
        allow_blank_lines=False,
        double_inline=True,
    )
    md.use(math_renderers)
    if config.MARKDOWN_IMAGES:
        md.use(remote_images)
    else:
        md.disable("image")
    md.add_render_rule("link_open", _link_open)
    return md


def _build_inline_renderer() -> MarkdownIt:
    # Titles and statuses: formatting only. No links, since titles sit inside
    # links, and no blocks, so "# 1" or "- x" stay as typed.
    md = MarkdownIt("zero", {"html": False})
    md.enable(["emphasis", "strikethrough", "backticks", "escape", "entity"])
    md.use(highlight_and_comments).use(html_tags)
    return md


_block = _build_block_renderer()
_inline = _build_inline_renderer()


def _wikilink_targets(tokens: Iterable) -> list[str]:
    targets: dict[str, None] = {}  # ordered set
    for token in tokens:
        for child in token.children or []:
            if child.type == "wikilink" and child.meta["target"]:
                targets[child.meta["target"]] = None
    return list(targets)[: config.MARKDOWN_MAX_WIKILINKS]


def extract_tags(text: str) -> list[str]:
    """The tags of a note, in stored form and in order of first appearance.

    They are read from the parsed text, so they are exactly those the page shows.
    """
    found: dict[str, None] = {}  # ordered set
    for token in _block.parse(text or "", {}):
        for child in token.children or []:
            if child.type == "tag":
                found[tag_key(child.content[1:])] = None
    return list(found)


def render_markdown(
    text: str,
    resolve_titles: TitleResolver | None = None,
    tag_url: TagAddress | None = None,
) -> str:
    """Return HTML for a note body.

    ``resolve_titles`` is called at most once, and only if there are wikilinks.
    ``tag_url`` turns #tags into links; without it they are only marked.
    """
    env: dict = {"tag_url": tag_url}
    tokens = _block.parse(text or "", env)
    targets = _wikilink_targets(tokens)
    if targets and resolve_titles:
        env["wikilinks"] = resolve_titles(targets)
    return _block.renderer.render(tokens, _block.options, env)


def render_inline(text: str) -> str:
    """Return inline HTML for a title or a status."""
    html = _inline.renderInline(text or "")
    # Never show an empty title (for instance one that is only a %%comment%%).
    return html if html.strip() else escapeHtml(text or "")


def plain_text(text: str) -> str:
    """Return a title without its formatting marks (for <title> and the like)."""
    parts = []
    for token in _inline.parseInline(text or ""):
        for child in token.children or []:
            if child.type in ("text", "code_inline"):
                parts.append(child.content)
            elif child.type == "wikilink":
                parts.append(wikilink_label(child.meta))
    return "".join(parts).strip() or (text or "")
