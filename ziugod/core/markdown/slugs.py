"""Anchors for headings, shared by the headings themselves and [[#links]]."""

import re

# Prefix keeps note anchors from colliding with ids used by the page itself.
PREFIX = "md-"


def heading_slug(text: str) -> str:
    """Return the anchor id for a heading text, or "" if nothing is left."""
    words = re.sub(r"[^\w\- ]", "", text.casefold()).split()
    return PREFIX + "-".join(words) if words else ""
