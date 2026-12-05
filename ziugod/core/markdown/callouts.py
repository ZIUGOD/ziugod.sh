"""Obsidian callout types and aliases, grouped by color.

Keep in sync with CALLOUT_GROUPS in editor/src/syntax.js (a test compares them).
"""

CALLOUT_GROUPS = {
    "info": ("note", "info", "todo", "abstract", "summary", "tldr"),
    "success": ("tip", "hint", "important", "success", "check", "done"),
    "warning": ("warning", "caution", "attention", "question", "help", "faq"),
    "danger": ("danger", "error", "failure", "fail", "missing", "bug"),
    "example": ("example",),
    "quote": ("quote", "cite"),
}


def callout_group(kind: str) -> str:
    """Return the color group of a callout type; unknown types look like notes."""
    kind = kind.lower()
    for group, names in CALLOUT_GROUPS.items():
        if kind in names:
            return group
    return "info"
