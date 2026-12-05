from django import forms
from django.contrib import admin

from core import config

from .forms import check_content_length
from .models import Note, Profile


class NoteAdminForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "content" in self.fields:
            self.fields["content"].widget.attrs["maxlength"] = (
                config.NOTE_CONTENT_MAX_LENGTH
            )

    def clean_content(self):
        return check_content_length(self.cleaned_data["content"])


@admin.register(Note)
class NoteAdmin(admin.ModelAdmin):
    form = NoteAdminForm
    list_display = ("title", "author", "created_at", "updated_at")
    list_select_related = ("author",)
    list_per_page = 50
    list_filter = ("created_at", "updated_at")
    search_fields = ("title", "content")
    date_hierarchy = "created_at"
    show_full_result_count = False  # avoids an extra COUNT(*) on large tables
    raw_id_fields = ("author",)  # a <select> with every user does not scale
    # Encrypting takes the author's key, which the admin does not have.
    exclude = ("is_private",)

    class Media:
        js = ("core/js/limit.js",)

    def get_queryset(self, request):
        # Private notes are not handled here at all, not even one's own.
        return super().get_queryset(request).filter(is_private=False)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "status", "updated_at")
    list_select_related = ("user",)
    list_per_page = 50
    search_fields = ("user__username", "status")
    raw_id_fields = ("user",)
