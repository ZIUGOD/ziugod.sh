from django import forms  # type: ignore[import]

from core import config

from .models import STATUS_MAX_LENGTH, Note


class NoteForm(forms.ModelForm):
    class Meta:
        model = Note
        fields = ["title", "content"]
        widgets = {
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
