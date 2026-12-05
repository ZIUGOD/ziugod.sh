from django import forms  # type: ignore[import]
from django.urls import reverse
from django.utils.html import format_html

from core import config
from features.vault.models import Vault
from features.vault.notes import title_in_use

from .models import DUPLICATE_TITLE, STATUS_MAX_LENGTH, Note


def check_content_length(content: str) -> str:
    limit = config.NOTE_CONTENT_MAX_LENGTH
    # A line break arrives as two characters, and the browser counts it as one.
    length = len(content.replace("\r\n", "\n"))
    if length > limit:
        raise forms.ValidationError(
            f"This note has {length:,} characters; the limit is {limit:,}."
        )
    return content


class NoteForm(forms.ModelForm):
    class Meta:
        model = Note
        fields = ["title", "content", "is_private"]
        widgets = {
            "is_private": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            # "data-md-editor" fields are upgraded to the live Markdown editor by
            # static/core/js/editor.js; "inline" means a single formatted line.
            "title": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "autocomplete": "off",
                    "autofocus": True,
                    "data-md-editor": "inline",
                    "placeholder": "Title",
                }
            ),
            "content": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": config.NOTE_EDITOR_ROWS,
                    "data-md-editor": True,
                    "data-md-images": "true" if config.MARKDOWN_IMAGES else "false",
                    "placeholder": "Content",
                }
            ),
        }

    def __init__(self, *args, key: bytes | None = None, **kwargs):
        """`key` is the author's notes key, when their vault is unlocked."""
        super().__init__(*args, **kwargs)
        self.key = key
        self.fields["content"].widget.attrs["maxlength"] = (
            config.NOTE_CONTENT_MAX_LENGTH
        )

    def clean_content(self):
        return check_content_length(self.cleaned_data["content"])

    def clean_title(self):
        """The title must be new among the notes the author can see. Private
        notes of other people are left out, so they are never revealed."""
        title = self.cleaned_data["title"]
        author = self.instance.author if self.instance.author_id else None
        others = Note.objects.visible_to(author).exclude(pk=self.instance.pk)
        taken = others.filter(title=title).exists() or (
            author is not None
            and self.key is not None
            and title_in_use(title, author, self.key, exclude_pk=self.instance.pk)
        )
        if taken:
            raise forms.ValidationError(DUPLICATE_TITLE)
        return title

    def clean(self):
        data = super().clean()
        if data.get("is_private"):
            problem = self._vault_problem()
            if problem:
                self.add_error("is_private", problem)
        return data

    def _vault_problem(self):
        """Why a private note cannot be encrypted now, if it cannot."""
        vault = Vault.objects.filter(user_id=self.instance.author_id).first()
        if vault is None:
            page, text = "vault_setup", "Private notes are encrypted: set up your"
        elif not vault.holds(self.key):
            page, text = "vault_unlock", "Your private notes are locked: unlock your"
        else:
            return None
        # A new tab, so what was written here stays.
        return format_html(
            '{} <a href="{}" target="_blank" rel="noopener">vault</a>, then save again.',
            text,
            reverse(page),
        )


class StatusForm(forms.Form):
    """Set, update or clear the user's status. Empty means "remove it"."""

    status = forms.CharField(
        required=False,
        strip=True,
        max_length=STATUS_MAX_LENGTH,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "autocomplete": "off",
                "autofocus": True,
                "data-md-editor": "inline",
                "placeholder": "What are you up to? (leave empty to remove)",
            }
        ),
    )

    def clean_status(self):
        # Collapse line breaks/tabs: the status is a single line.
        return " ".join(self.cleaned_data["status"].split())
