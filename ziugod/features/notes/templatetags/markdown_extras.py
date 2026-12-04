from django import template
from django.template.defaultfilters import linebreaksbr
from django.utils.safestring import mark_safe

from core import config
from core.rendering import render_markdown

register = template.Library()


@register.filter(name="markdown", is_safe=True)
def markdown_filter(value):
    """Render note content as Markdown.

    Falls back to escaped text with line breaks when MARKDOWN_ENABLED is false,
    which is how notes were displayed before Markdown support.
    """
    if not config.MARKDOWN_ENABLED:
        return linebreaksbr(value or "")
    # Safe because render_markdown escapes raw HTML (see core/rendering.py).
    return mark_safe(render_markdown(value or ""))
