"""Private notes in and out of the database.

Their title and text are encrypted separately (lists need only titles), each
tied to its note and author. A sealed note has empty `title` and `content`
columns and no tags; opening it fills them in memory only.
"""

import logging

from django.contrib.admin.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.db import OperationalError, connection, transaction
from django.views.decorators.debug import sensitive_variables

from features.notes.models import Note, Tag, tag_names

from . import crypto

logger = logging.getLogger(__name__)

LOCKED_TITLE = "[encrypted]"


def _context(note, part: str) -> str:
    return f"ziugod:note:{part}:{note.author_id}:{note.pk}"


@sensitive_variables()
def _encrypted(note, key: bytes, part: str, text: str) -> bytes:
    return crypto.encrypt(key, text.encode(), _context(note, part))


@sensitive_variables()
def _decrypted(note, key: bytes, part: str) -> str:
    blob = getattr(note, f"{part}_cipher")
    return crypto.decrypt(key, blob, _context(note, part)).decode()


@sensitive_variables()
def open_note(note, key: bytes | None, content: bool = True) -> bool:
    """Put the readable title (and text) on a sealed note, in memory. Without
    the right key the note is shown as locked, and False is returned."""
    if not note.sealed:
        return True
    try:
        if key is None:
            raise crypto.Unreadable("Locked.")
        note.title = _decrypted(note, key, "title")
        if content:
            note.content = _decrypted(note, key, "content")
    except crypto.Unreadable:
        note.title = LOCKED_TITLE
        if content:
            note.content = ""
        return False
    return True


@sensitive_variables()
@transaction.atomic
def store_note(note, key: bytes | None) -> Note:
    """Save a note holding readable text: encrypted if it is private."""
    if not note.is_private:
        note.title_cipher = note.content_cipher = None
        note.save()
        return note
    if key is None:
        raise ValueError("A private note cannot be saved while locked.")
    title, content = note.title, note.content
    note.title = note.content = ""
    if note.pk is None:
        # The ciphertext is tied to the note's id, so the row comes first.
        note.title_cipher = note.content_cipher = b""
        note.save()
    note.title_cipher = _encrypted(note, key, "title", title)
    note.content_cipher = _encrypted(note, key, "content", content)
    note.save()
    return note


@sensitive_variables()
def title_in_use(title: str, author, key: bytes, exclude_pk=None) -> bool:
    """Whether a sealed note of `author` has this title: the database cannot
    tell, so each one is opened."""
    sealed = (
        Note.objects.filter(author=author, title_cipher__isnull=False)
        .exclude(pk=exclude_pk)
        .only("title_cipher", "author")
    )
    for note in sealed.iterator():
        if open_note(note, key, content=False) and note.title == title:
            return True
    return False


@sensitive_variables()
def sealed_tags(user, key: bytes | None) -> dict[int, list[str]]:
    """The tags of each encrypted note of `user`, by note id. They are read from
    the opened text every time and never stored: without the key there are none.
    """
    if key is None:
        return {}
    sealed = Note.objects.filter(author=user, content_cipher__isnull=False).only(
        "content_cipher", "author"
    )
    found = {}
    for note in sealed.iterator():
        try:
            content = _decrypted(note, key, "content")
        except crypto.Unreadable:
            continue
        if "#" in content:  # parsing is the costly part
            found[note.pk] = tag_names(content)
    return found


def readable_in_database(user):
    """Private notes of `user` still stored as plain text."""
    return Note.objects.filter(author=user, is_private=True, title_cipher__isnull=True)


@sensitive_variables()
def seal_pending(user, key: bytes) -> int:
    """Encrypt the private notes of `user` written before they had a vault.
    Their dates stay as they were."""
    with transaction.atomic():
        pending = list(readable_in_database(user))
        for note in pending:
            held = list(note.tags.values_list("pk", flat=True))
            note.tags.clear()
            Tag.objects.filter(pk__in=held, notes=None).delete()
            # update(), not save(): "updated_at" is not touched.
            Note.objects.filter(pk=note.pk).update(
                title_cipher=_encrypted(note, key, "title", note.title),
                content_cipher=_encrypted(note, key, "content", note.content),
                title="",
                content="",
            )
        _forget_in_admin_log([note.pk for note in pending])
    if pending:
        _scrub()
    return len(pending)


def _forget_in_admin_log(ids: list[int]) -> None:
    """The admin's history keeps the titles of what was edited there."""
    kind = ContentType.objects.get_for_model(Note)
    for pk in ids:
        LogEntry.objects.filter(content_type=kind, object_id=str(pk)).update(
            object_repr=f"private note #{pk}"
        )


def _scrub() -> None:
    """Rewrite the SQLite file, so the old plain text does not linger in pages
    it no longer uses. VACUUM cannot run inside a transaction."""
    if connection.vendor != "sqlite" or connection.in_atomic_block:
        return
    try:
        with connection.cursor() as cursor:
            cursor.execute("VACUUM")
    except OperationalError:
        logger.warning("Could not rewrite the database file after encrypting notes.")
