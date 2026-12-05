"""Markdown filters. Everything a user writes is shown through one of these.

markdown          note content (blocks and inline formatting)
markdown_excerpt  the first N characters of the rendered content
markdown_inline   titles and statuses (formatting only, safe inside links)
markdown_plain    titles without the marks, for <title> and attributes
word_count        words in the source, counted as the editor counts them

All of them fall back to plain escaped text when MARKDOWN_ENABLED is false.
"""

from django import template
from django.db.models import Q
from django.template.defaultfilters import linebreaksbr
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.utils.text import Truncator

from core import config
from core.markdown import plain_text, render_inline, render_markdown

from ..models import Note

register = template.Library()


def _resolve_titles(titles: list[str]) -> dict[str, str]:
    """Find the notes named by [[wikilinks]], with one query for all of them."""
    query = Q()
    for title in titles:
        query |= Q(title__iexact=title)
    urls: dict[str, str] = {}
    for title, pk in Note.objects.filter(query).values_list("title", "pk"):
        url = reverse("read_note", args=[pk])
        urls[title] = url  # exact case wins
        urls.setdefault(title.casefold(), url)
    return urls


def _render(value) -> str:
    # Safe because the renderer escapes raw HTML (see core/markdown/renderer.py).
    return render_markdown(value or "", resolve_titles=_resolve_titles)


@register.filter(name="markdown", is_safe=True)
def markdown_filter(value):
    if not config.MARKDOWN_ENABLED:
        return linebreaksbr(value or "")
    return mark_safe(_render(value))


@register.filter(name="markdown_excerpt", is_safe=True)
def markdown_excerpt(value, length=None):
    length = int(length or config.NOTE_SUMMARY_LENGTH)
    if not config.MARKDOWN_ENABLED:
        return linebreaksbr(Truncator(value or "").chars(length))
    # Truncate the HTML, not the source, so no mark is ever cut in half.
    return mark_safe(Truncator(_render(value)).chars(length, html=True))


@register.filter(name="markdown_inline", is_safe=True)
def markdown_inline(value):
    if not config.MARKDOWN_ENABLED:
        return value
    return mark_safe(render_inline(str(value or "")))


@register.filter(name="word_count")
def word_count(value):
    # Same rule as countWords() in the editor: a lone "-" or "##" is not a word.
    return sum(any(c.isalnum() for c in word) for word in str(value or "").split())


@register.filter(name="markdown_plain")
def markdown_plain(value):
    # A plain str on purpose: the template engine still escapes it.
    if not config.MARKDOWN_ENABLED:
        return value
    return plain_text(str(value or ""))
