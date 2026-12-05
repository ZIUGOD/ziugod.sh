import datetime
from collections import Counter

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from core import config
from core.markdown import extract_tags
from core.markdown.tags import TAG_MAX_LENGTH, with_parents
from features.vault.models import Vault

# Editable in core/config.py (or via environment variables).
TITLE_MAX_LENGTH = config.NOTE_TITLE_MAX_LENGTH
SUMMARY_LENGTH = config.NOTE_SUMMARY_LENGTH
RECENT_DAYS = config.NOTE_RECENT_DAYS
STATUS_MAX_LENGTH = config.STATUS_MAX_LENGTH


# One wording for the form and the database constraints.
DUPLICATE_TITLE = "Note with this Title already exists."


class NoteQuerySet(models.QuerySet):
    def visible_to(self, user):
        """Public notes, plus the private ones of `user`. Nobody else, staff
        and superusers included, sees a private note."""
        public = models.Q(is_private=False)
        if user is not None and user.is_authenticated:
            return self.filter(public | models.Q(author=user))
        return self.filter(public)


def tag_names(content: str) -> list[str]:
    """The tags a note is filed under: those written in it and their parents."""
    names: dict[str, None] = {}  # ordered set
    for key in extract_tags(content)[: config.NOTE_MAX_TAGS]:
        names.update(dict.fromkeys(with_parents(key)))
    return list(names)


class PlaintextRefused(Exception):
    """Something tried to store the readable text of an encrypted note."""


class Tag(models.Model):
    """A #tag found in some note. Rows are derived from the notes' text; a tag
    is only ever shown to someone who can see a note holding it."""

    name = models.CharField(max_length=TAG_MAX_LENGTH, unique=True)

    class Meta:
        db_table = "tags"

    def __str__(self):
        return f"#{self.name}"


class Note(models.Model):
    objects = NoteQuerySet.as_manager()

    title = models.CharField(
        max_length=TITLE_MAX_LENGTH,
        help_text=f"Note title (Max. length: {TITLE_MAX_LENGTH})",
    )

    content = models.TextField(
        help_text="The content of the note. No max. length",
    )

    is_private = models.BooleanField(
        "private",
        default=False,
        help_text="Only the author can see a private note.",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        help_text="The moment the note was created.",
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="The moment of the last update.",
    )

    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notes",
    )

    # Kept in step with the content by save(); never edited by hand.
    tags = models.ManyToManyField(Tag, related_name="notes", editable=False)

    # A sealed (encrypted) private note keeps its title and text here, leaving
    # the columns above empty. Written only by features/vault/notes.py.
    title_cipher = models.BinaryField(null=True, blank=True)
    content_cipher = models.BinaryField(null=True, blank=True)

    class Meta:
        # "-pk" is a tie-breaker: without it, notes sharing the same
        # created_at could be duplicated/skipped across pages.
        ordering = ["-created_at", "-pk"]
        indexes = [
            models.Index(fields=["-created_at"], name="notes_created_at_idx"),
        ]
        # Public titles are unique across the site; private ones only among
        # their author's, so nobody learns a hidden title by trying it.
        constraints = [
            models.UniqueConstraint(
                fields=["title"],
                condition=models.Q(is_private=False),
                name="notes_public_title_unique",
                violation_error_message=DUPLICATE_TITLE,
            ),
            models.UniqueConstraint(
                fields=["author", "title"],
                # Sealed titles cannot be compared here: the form does it.
                condition=models.Q(is_private=True, title_cipher__isnull=True),
                name="notes_private_title_unique",
                violation_error_message=DUPLICATE_TITLE,
            ),
        ]
        verbose_name = "Note"
        verbose_name_plural = "Notes"
        db_table = "notes"

    def __str__(self):
        # Never the title of a private note: the admin shows this text, for
        # instance when listing what deleting a user would remove.
        if self.is_private:
            return f"private note #{self.pk}"
        return self.title

    @property
    def sealed(self) -> bool:
        return self.title_cipher is not None

    def save(self, *args, **kwargs):
        self._refuse_plaintext()
        super().save(*args, **kwargs)
        fields = kwargs.get("update_fields")
        if fields is None or "content" in fields:
            self.sync_tags()

    def _refuse_plaintext(self):
        """A safety net: no code path may write the text of an encrypted note,
        or of a private note whose author has a vault."""
        if self.is_private:
            if not (self.title or self.content):
                return
            if self.sealed or Vault.objects.filter(user_id=self.author_id).exists():
                raise PlaintextRefused("Use features.vault.notes.store_note().")
        elif self.sealed:
            raise PlaintextRefused("A public note cannot stay encrypted.")

    def delete(self, *args, **kwargs):
        held = list(self.tags.values_list("pk", flat=True))
        result = super().delete(*args, **kwargs)
        Tag.objects.filter(pk__in=held, notes=None).delete()
        return result

    def sync_tags(self):
        """File the note under the tags its text has now."""
        # An encrypted note has no tags: their names would tell what it says.
        names = [] if self.sealed else tag_names(self.content)
        held = dict(self.tags.values_list("name", "pk"))
        if set(names) == set(held):
            return
        Tag.objects.bulk_create(
            [Tag(name=name) for name in names], ignore_conflicts=True
        )
        self.tags.set(Tag.objects.filter(name__in=names))
        dropped = [pk for name, pk in held.items() if name not in names]
        Tag.objects.filter(pk__in=dropped, notes=None).delete()

    def age(self):
        """Return the time since creation formatted as 'Dd HHh MMm SSs'."""
        delta = timezone.now() - self.created_at
        total_seconds = int(delta.total_seconds())

        days, remainder = divmod(total_seconds, 86400)
        hours, remainder = divmod(remainder, 3600)
        minutes, seconds = divmod(remainder, 60)

        return f"{days}d {hours:02}h {minutes:02}m {seconds:02}s"

    def note_summary(self):
        if len(self.content) > SUMMARY_LENGTH:
            return self.content[:SUMMARY_LENGTH] + "..."
        return self.content

    def was_published_recently(self):
        now = timezone.now()
        return now - datetime.timedelta(days=RECENT_DAYS) <= self.created_at <= now

    def get_absolute_url(self):
        return reverse("read_note", args=[self.pk])


def tag_counts(user, limit: int, sealed=()) -> list[dict]:
    """The most used tags of `user`'s own notes. Nobody else's are ever listed.

    `sealed` holds the tags of each encrypted note, which the database does not
    know: see features.vault.notes.sealed_tags.
    """
    if user is None or not user.is_authenticated:
        return []
    rows = (
        Note.tags.through.objects.filter(note__author=user)
        .values("tag__name")
        .annotate(total=models.Count("pk"))
    )
    totals = Counter({row["tag__name"]: row["total"] for row in rows})
    for names in sealed:
        totals.update(names)
    most_used = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    return [{"name": name, "total": total} for name, total in most_used[:limit]]


class Profile(models.Model):
    """Optional public status/description of a user.

    There is intentionally no default value: a row only exists while the user
    has a status set. Clearing the status deletes the row.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )

    status = models.CharField(
        max_length=STATUS_MAX_LENGTH,
        help_text=f"Short status/description (Max. length: {STATUS_MAX_LENGTH})",
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        help_text="The moment the status was last updated.",
    )

    class Meta:
        db_table = "profiles"

    def __str__(self):
        return f"{self.user}: {self.status}"
