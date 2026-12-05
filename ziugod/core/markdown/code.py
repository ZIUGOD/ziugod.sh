"""Server-side syntax colors for fenced code blocks (Pygments)."""

from markdown_it.common.utils import escapeHtml
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

from core import config

# Only the <span class="…"> tokens; the colors are in static/core/css/markdown.css.
_formatter = HtmlFormatter(nowrap=True)


def highlight_code(code: str, language: str, attrs: str) -> str:
    """markdown-it "highlight" option. Returning "" keeps the plain code block."""
    if not language or len(code) > config.MARKDOWN_HIGHLIGHT_MAX_CHARS:
        return ""
    try:
        lexer = get_lexer_by_name(language.lower())
    except ClassNotFound:
        return ""
    name = escapeHtml(language)
    body = highlight(code, lexer, _formatter)  # Pygments escapes the code
    return f'<pre class="md-code" data-lang="{name}"><code class="language-{name}">{body}</code></pre>'
