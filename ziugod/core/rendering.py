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

    def demote_headings(state):
        # The note page already has an <h1> (the note title): "#" becomes <h2>,
        # and so on, capped at <h6>. The original level stays in a class so the
        # stylesheet can keep the "#" look.
        for token in state.tokens:
            if token.type == "heading_open":
                level = int(token.tag[1])
                token.attrSet("class", f"md-h{level}")
                token.tag = f"h{min(level + 1, 6)}"
            elif token.type == "heading_close":
                level = int(token.tag[1])
                token.tag = f"h{min(level + 1, 6)}"

    md.core.ruler.push("demote_headings", demote_headings)
    return md


_renderer = _build_renderer()


def render_markdown(text: str) -> str:
    """Return HTML for ``text``. The caller may mark it safe."""
    return _renderer.render(text or "")
