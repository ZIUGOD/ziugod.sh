"""Markdown filters. Everything a user writes is shown through one of these.

markdown          note content (blocks and inline formatting)
markdown_own      the same for the viewer's own note: its #tags are links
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


def _resolve_titles(titles: list[str], viewer=None) -> dict[str, str]:
    """Find the notes named by [[wikilinks]], with one query for all of them."""
    query = Q()
    for title in titles:
        query |= Q(title__iexact=title)
    urls: dict[str, str] = {}
    # The viewer's own private notes come last, so a public namesake wins.
    found = Note.objects.visible_to(viewer).filter(query).order_by("is_private")
    for title, pk in found.values_list("title", "pk"):
        url = reverse("read_note", args=[pk])
        urls.setdefault(title, url)  # exact case wins
        urls.setdefault(title.casefold(), url)
    return urls


def _tag_url(name: str) -> str:
    return reverse("tag", args=[name])


def _render(value, viewer=None, tag_url=None) -> str:
    # Safe because the renderer escapes raw HTML (see core/markdown/renderer.py).
    return render_markdown(
        value or "",
        resolve_titles=lambda titles: _resolve_titles(titles, viewer),
        tag_url=tag_url,
    )


@register.filter(name="markdown", is_safe=True)
def markdown_filter(value, viewer=None):
    if not config.MARKDOWN_ENABLED:
        return linebreaksbr(value or "")
    return mark_safe(_render(value, viewer))


@register.filter(name="markdown_own", is_safe=True)
def markdown_own(value, viewer):
    if not config.MARKDOWN_ENABLED:
        return linebreaksbr(value or "")
    return mark_safe(_render(value, viewer, tag_url=_tag_url))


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
