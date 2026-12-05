from django import forms  # type: ignore[import]

from core import config

from .models import DUPLICATE_TITLE, STATUS_MAX_LENGTH, Note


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

    def clean_title(self):
        """The title must be new among the notes the author can see. Private
        notes of other people are left out, so they are never revealed."""
        title = self.cleaned_data["title"]
        author = self.instance.author if self.instance.author_id else None
        others = Note.objects.visible_to(author).exclude(pk=self.instance.pk)
        if others.filter(title=title).exists():
            raise forms.ValidationError(DUPLICATE_TITLE)
        return title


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
