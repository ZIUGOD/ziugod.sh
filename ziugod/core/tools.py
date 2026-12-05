"""Reading and writing tools that run in the browser: what the pages need.

The code is in static/core/js (memory, palette, drafts) and static/notes/js
(table of contents, reading bar); every switch and number is in core/config.py.
"""

from django.urls import reverse

from core import config

# Cookie the server sets once a note is saved, so the browser drops its draft.
SAVED_COOKIE = "ziugod_saved"


def _brake() -> dict | None:
    if not config.BRAKE_ENABLED:
        return None
    return {
        "repeatMs": config.BRAKE_REPEAT_MS,
        "maxActions": config.BRAKE_MAX_ACTIONS,
        "windowMs": config.BRAKE_WINDOW_SECONDS * 1000,
        "formWaitMs": config.BRAKE_FORM_WAIT_MS,
    }


def page_tools(request) -> dict:
    """Settings handed to the scripts through json_script. No database query."""
    user = getattr(request, "user", None)
    name = user.get_username() if user and user.is_authenticated else ""
    urls = {
        "home": reverse("index"),
        # Addresses for signed-in users only are left out for visitors.
        "create": reverse("create_note") if name else "",
        "status": reverse("edit_status") if name else "",
        "login": reverse("login"),
        "profile": reverse("profile", args=[name]) if name else "",
        # The address of note 0: the script puts the real id in its place.
        "note": reverse("read_note", args=[0]),
        # Likewise for the notes of a tag.
        "tag": reverse("tag", args=["0"]) if name else "",
        "source": config.SOURCE_URL,
    }
    return {
        "brake": _brake(),
        "palette": config.PALETTE_ENABLED,
        "maxResults": config.PALETTE_MAX_RESULTS,
        "seenNotes": config.SEEN_NOTES,
        "toc": config.NOTE_TOC_ENABLED,
        "tocMinHeadings": config.NOTE_TOC_MIN_HEADINGS,
        "readingBar": config.READING_BAR_ENABLED,
        "barCells": config.READING_BAR_CELLS,
        "wordsPerMinute": config.READING_WORDS_PER_MINUTE,
        "drafts": config.DRAFTS_ENABLED,
        "draftSaveMs": config.DRAFT_SAVE_MS,
        "draftMaxAgeDays": config.DRAFT_MAX_AGE_DAYS,
        "savedCookie": SAVED_COOKIE,
        "user": name,
        "urls": urls,
    }
