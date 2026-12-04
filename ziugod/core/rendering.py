"""Markdown rendering for note content.

Notes are stored as raw text and rendered on read. Safety rules:

- Raw HTML is escaped (``html=False``), never passed through.
- Images are disabled, so a note cannot make readers' browsers fetch remote
  files (tracking pixels).
- markdown-it rejects ``javascript:``, ``vbscript:``, ``file:`` and ``data:``
  link targets.
- Links get ``rel="nofollow noopener noreferrer"``.

The returned string is safe to mark as HTML only because of the rules above.
"""

from markdown_it import MarkdownIt

from core import config


def _build_renderer() -> MarkdownIt:
    md = (
        MarkdownIt(
            "commonmark",
            {"html": False, "breaks": config.MARKDOWN_BREAKS, "linkify": False},
        )
        .enable("table")
        .enable("strikethrough")
        .disable("image")
    )

    def link_open(self, tokens, idx, options, env):
        # `self` is the renderer: markdown-it-py binds render rules as methods.
        tokens[idx].attrSet("rel", "nofollow noopener noreferrer")
        return self.renderToken(tokens, idx, options, env)

    md.add_render_rule("link_open", link_open)
    return md


_renderer = _build_renderer()


def render_markdown(text: str) -> str:
    """Return HTML for ``text``. The caller may mark it safe."""
    return _renderer.render(text or "")
