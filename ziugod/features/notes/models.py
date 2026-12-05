import datetime

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from core import config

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
                condition=models.Q(is_private=True),
                name="notes_private_title_unique",
                violation_error_message=DUPLICATE_TITLE,
            ),
        ]
        verbose_name = "Note"
        verbose_name_plural = "Notes"
        db_table = "notes"

    def __str__(self):
        return self.title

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
