from django.contrib import admin

from .models import Note, Profile


@admin.register(Note)
class NoteAdmin(admin.ModelAdmin):
    list_display = ("title", "author", "is_private", "created_at", "updated_at")
    list_select_related = ("author",)
    list_per_page = 50
    list_filter = ("is_private", "created_at", "updated_at")
    search_fields = ("title", "content")
    date_hierarchy = "created_at"
    show_full_result_count = False  # avoids an extra COUNT(*) on large tables
    raw_id_fields = ("author",)  # a <select> with every user does not scale

    def get_queryset(self, request):
        # Private notes belong to their author alone, in the admin too.
        return super().get_queryset(request).visible_to(request.user)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "status", "updated_at")
    list_select_related = ("user",)
    list_per_page = 50
    search_fields = ("user__username", "status")
    raw_id_fields = ("user",)
