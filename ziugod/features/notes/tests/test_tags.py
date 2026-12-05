"""#tags: found in the text, filed on save, and shown only to who may see them."""

import importlib
import json
import re
from unittest import mock

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from core import config
from core.markdown import extract_tags, render_markdown
from core.markdown.tags import TAG_MAX_LENGTH
from features.notes.models import Note, Tag, tag_counts

EDITOR = settings.BASE_DIR.parent / "editor"


class TagSyntaxTests(SimpleTestCase):
    def test_same_cases_as_the_editor(self):
        cases = json.loads((EDITOR / "test/tag-cases.json").read_text("utf-8"))
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(extract_tags(text), expected)

    def test_same_length_limit_as_the_editor(self):
        source = (EDITOR / "src/syntax.js").read_text("utf-8")
        found = re.search(r"TAG_MAX_LENGTH = (\d+)", source)

        self.assertEqual(int(found.group(1)), TAG_MAX_LENGTH)

    def test_links_to_the_stored_name_and_shows_what_was_typed(self):
        html = render_markdown("#Linux/WSL", tag_url=lambda name: f"/t/{name}/")

        self.assertIn('<a class="md-tag" href="/t/linux/wsl/">#Linux/WSL</a>', html)

    def test_heading_anchor_keeps_the_tag_name(self):
        self.assertIn('id="md-about-css"', render_markdown("## About #css"))

    def test_no_link_inside_a_link_or_an_image(self):
        for text in ("[a #b](http://x.y)", "![a #b](http://x.y/i.png)"):
            html = render_markdown(text, tag_url=lambda name: "/t/")
            self.assertNotIn("md-tag", html)
            self.assertIn("a #b", html)


class TaggedNoteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.owner = users.create_user("owner", password="x")
        cls.other = users.create_user("other", password="x")
        cls.admin = users.create_superuser("boss", password="x")
        cls.public = Note.objects.create(
            title="Open", content="#linux/wsl #shared", author=cls.owner
        )
        cls.secret = Note.objects.create(
            title="Hidden",
            content="#shared #plot",
            author=cls.owner,
            is_private=True,
        )

    def names(self, note):
        return sorted(note.tags.values_list("name", flat=True))

    def listed(self, name):
        response = self.client.get(reverse("tag", args=[name]))
        return sorted(note.title for note in response.context["notes"])

    def test_filed_on_create_with_parents(self):
        self.assertEqual(self.names(self.public), ["linux", "linux/wsl", "shared"])
        self.assertEqual(self.listed("linux"), ["Open"])
        self.assertEqual(self.listed("LINUX/WSL"), ["Open"])

    def test_editing_refiles_and_drops_unused_tags(self):
        self.client.force_login(self.owner)
        self.client.post(
            reverse("update_note", args=[self.public.pk]),
            {"title": "Open", "content": "now #vim"},
        )

        self.assertEqual(self.names(self.public), ["vim"])
        self.assertFalse(Tag.objects.filter(name="linux").exists())
        self.assertTrue(Tag.objects.filter(name="shared").exists())

    def test_deleting_drops_unused_tags(self):
        self.secret.delete()

        self.assertEqual(
            sorted(Tag.objects.values_list("name", flat=True)),
            ["linux", "linux/wsl", "shared"],
        )

    def test_number_of_tags_per_note_is_capped(self):
        with mock.patch.object(config, "NOTE_MAX_TAGS", 2):
            note = Note.objects.create(
                title="Many", content="#a #b #c #d", author=self.owner
            )

        self.assertEqual(self.names(note), ["a", "b"])

    def test_private_tags_show_only_to_the_owner(self):
        for user in (None, self.other, self.admin, self.owner):
            with self.subTest(user=user):
                self.client.logout()
                if user:
                    self.client.force_login(user)
                mine = user == self.owner
                cloud = {tag["name"]: tag["total"] for tag in tag_counts(user, 50)}

                self.assertEqual("plot" in cloud, mine)
                self.assertEqual(cloud["shared"], 1 + mine)
                self.assertEqual(self.listed("plot"), ["Hidden"] if mine else [])
                self.assertEqual(
                    "#plot" in self.client.get(reverse("index")).content.decode(), mine
                )

    def test_cloud_marks_public_tags_for_the_browser_memory(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("index"))

        self.assertContains(response, 'data-public-tag="shared"')
        self.assertNotContains(response, 'data-public-tag="plot"')

    def test_editor_suggests_only_visible_tags(self):
        for user, expected in ((self.owner, True), (self.other, False)):
            self.client.force_login(user)
            response = self.client.get(reverse("create_note"))

            self.assertEqual("plot" in response.context["tag_suggestions"], expected)
            self.assertContains(response, 'id="tag-suggestions"')

    def test_note_page_links_its_tags(self):
        response = self.client.get(reverse("read_note", args=[self.public.pk]))

        self.assertContains(response, f'href="{reverse("tag", args=["linux/wsl"])}"')

    def test_unknown_and_invalid_tags(self):
        self.assertContains(
            self.client.get(reverse("tag", args=["nothing"])), "no matches"
        )
        self.assertEqual(self.client.get("/tags/1984/").status_code, 404)

    def test_cloud_can_be_turned_off(self):
        with mock.patch.object(config, "TAG_CLOUD_ENABLED", False):
            response = self.client.get(reverse("index"))

        self.assertNotContains(response, "tag-cloud")

    def test_older_notes_are_filed_by_the_migration(self):
        Note.tags.through.objects.all().delete()
        Tag.objects.all().delete()
        migration = importlib.import_module(
            "features.notes.migrations.0009_tag_existing_notes"
        )

        migration.tag_existing_notes(apps, None)

        self.assertEqual(self.names(self.public), ["linux", "linux/wsl", "shared"])
        self.assertEqual(self.names(self.secret), ["plot", "shared"])
