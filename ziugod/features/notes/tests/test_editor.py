import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from core.markdown import render_markdown

from ..models import Note

STATIC = Path(settings.BASE_DIR) / "static" / "core"


class HeadingDemotionTests(SimpleTestCase):
    def test_levels_shift_down_and_keep_original_in_class(self):
        html = render_markdown("# One\n\n## Two")

        self.assertIn('<h2 class="md-h1" id="md-one">One</h2>', html)
        self.assertIn('<h3 class="md-h2" id="md-two">Two</h3>', html)
        self.assertNotIn("<h1", html)

    def test_level_is_capped_at_h6(self):
        html = render_markdown("##### Five\n\n###### Six")

        self.assertIn('<h6 class="md-h5" id="md-five">Five</h6>', html)
        self.assertIn('<h6 class="md-h6" id="md-six">Six</h6>', html)
        self.assertNotIn("<h7", html)


class NotePagesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("ed", password="x")
        cls.note = Note.objects.create(
            title="Doc", content="# Inside\n\ntext", author=cls.user
        )

    def test_note_page_has_exactly_one_h1(self):
        response = self.client.get(reverse("read_note", args=[self.note.pk]))

        self.assertEqual(len(re.findall(r"<h1[ >]", response.content.decode())), 1)

    def test_edit_pages_load_the_editor_and_mark_the_textarea(self):
        self.client.force_login(self.user)

        for url in (
            reverse("create_note"),
            reverse("update_note", args=[self.note.pk]),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertContains(response, "core/js/editor.js")
                self.assertContains(response, "core/css/editor.css")
                self.assertContains(response, "data-md-editor")

    def test_other_pages_do_not_load_the_editor(self):
        self.client.force_login(self.user)

        for url in (
            reverse("index"),
            reverse("read_note", args=[self.note.pk]),
            reverse("profile", args=[self.user.username]),
            reverse("delete_note", args=[self.note.pk]),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertNotContains(response, "core/js/editor.js")
                self.assertNotContains(response, "data-md-editor")

    def test_titles_and_status_use_the_single_line_editor(self):
        self.client.force_login(self.user)

        for url in (
            reverse("create_note"),
            reverse("update_note", args=[self.note.pk]),
            reverse("edit_status"),
        ):
            with self.subTest(url=url):
                response = self.client.get(url)

                self.assertContains(response, "core/js/editor.js")
                self.assertContains(response, "core/css/editor.css")
                self.assertContains(response, 'data-md-editor="inline"', count=1)


class StaticAssetsTests(SimpleTestCase):
    def test_editor_bundle_is_built(self):
        bundle = STATIC / "js" / "editor.js"

        self.assertTrue(bundle.is_file(), "run `npm run build` in editor/")
        self.assertGreater(bundle.stat().st_size, 10_000)

    def selectors(self, path, prefix):
        css = re.sub(r"/\*.*?\*/", "", path.read_text(), flags=re.S)
        found = []
        for block in re.findall(r"([^{}]+)\{", css):
            # Commas inside :is(...) do not separate selectors.
            for selector in re.split(r",(?![^()]*\))", block):
                selector = selector.strip()
                if selector and not selector.startswith("@"):
                    found.append((selector, prefix))
        return found

    def test_markdown_css_only_targets_note_content(self):
        for selector, prefix in self.selectors(STATIC / "css" / "markdown.css", ".md"):
            with self.subTest(selector=selector):
                self.assertTrue(selector.startswith(prefix), selector)

    def test_editor_css_only_targets_the_editor(self):
        for selector, prefix in self.selectors(
            STATIC / "css" / "editor.css", ".md-editor"
        ):
            with self.subTest(selector=selector):
                self.assertTrue(selector.startswith(prefix), selector)
