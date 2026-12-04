from django import forms  # type: ignore[import]

from core import config

from .models import STATUS_MAX_LENGTH, Note


class NoteForm(forms.ModelForm):
    class Meta:
        model = Note
        fields = ["title", "content"]
        widgets = {
            "title": forms.TextInput(
                attrs={
                    "class": "form-control bg-black border-secondary text-light font-monospace rounded-3",
                    "autocomplete": "off",
                    "autofocus": True,
                    "placeholder": "Title",
                }
            ),
            "content": forms.Textarea(
                attrs={
                    "class": "form-control bg-black border-secondary text-light font-monospace rounded-3",
                    "rows": config.NOTE_EDITOR_ROWS,
                    # Upgraded to the live Markdown editor by static/core/js/editor.js.
                    "data-md-editor": True,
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
                "class": "form-control bg-black border-secondary text-light font-monospace rounded-3",
                "autocomplete": "off",
                "autofocus": True,
                "placeholder": "What are you up to? (leave empty to remove)",
            }
        ),
    )

    def clean_status(self):
        # Collapse line breaks/tabs: the status is a single line.
        return " ".join(self.cleaned_data["status"].split())
