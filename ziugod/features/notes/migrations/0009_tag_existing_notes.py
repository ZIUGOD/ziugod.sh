"""File the notes written before tags existed under the #tags in their text."""

from django.db import migrations

from features.notes.models import tag_names


def tag_existing_notes(apps, schema_editor):
    Note = apps.get_model("notes", "Note")
    Tag = apps.get_model("notes", "Tag")
    # Only notes with a "#" can hold a tag.
    for note in Note.objects.filter(content__contains="#").iterator():
        names = tag_names(note.content)
        if not names:
            continue
        Tag.objects.bulk_create(
            [Tag(name=name) for name in names], ignore_conflicts=True
        )
        note.tags.set(Tag.objects.filter(name__in=names))


class Migration(migrations.Migration):
    dependencies = [("notes", "0008_tags")]

    operations = [migrations.RunPython(tag_existing_notes, migrations.RunPython.noop)]
