from unittest import mock

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils.html import escape

from core import config
from core.markdown import render_markdown

from ..models import Note


class RendererTests(SimpleTestCase):
    def test_basic_formatting(self):
        html = render_markdown("# Title\n\n**bold** and ~~gone~~\n\n- a\n- b")

        # Headings are demoted one level (the page already has an <h1>).
        self.assertIn('<h2 class="md-h1" id="md-title">Title</h2>', html)
        self.assertIn("<strong>bold</strong>", html)
        self.assertIn("<s>gone</s>", html)
        self.assertIn("<li>a</li>", html)

    def test_table(self):
        html = render_markdown("|a|b|\n|-|-|\n|1|2|")

        self.assertIn("<table>", html)
        self.assertIn("<td>1</td>", html)

    def test_empty_and_none(self):
        self.assertEqual(render_markdown(""), "")
        self.assertEqual(render_markdown(None), "")

    def test_raw_html_is_escaped(self):
        for payload, escaped_start in (
            ("<script>alert(1)</script>", "<script>"),
            ("<img src=x onerror=alert(1)>", "<img src=x"),
            ("<iframe src='//evil'></iframe>", "<iframe"),
            ("<a href='x' onclick='y'>t</a>", "<a href="),
        ):
            with self.subTest(payload=payload):
                html = render_markdown(payload)

                self.assertNotIn("<script", html)
                self.assertNotIn("<img", html)
                self.assertNotIn("<iframe", html)
                self.assertNotIn("<a ", html)
                # The payload must survive as escaped text, not vanish.
                self.assertIn(escape(escaped_start), html)

    def test_dangerous_link_schemes_are_not_linked(self):
        for target in (
            "javascript:alert(1)",
            "JaVaScRiPt:alert(1)",
            "data:text/html,hi",
            "vbscript:x",
        ):
            with self.subTest(target=target):
                html = render_markdown(f"[x]({target})")

                self.assertNotIn("<a ", html)
                self.assertNotIn("href=", html)

    def test_images_load_only_from_the_web_and_without_referrer(self):
        html = render_markdown("![alt](https://example.com/a.png)")

        self.assertIn('<img class="md-image" src="https://example.com/a.png"', html)
        self.assertIn('referrerpolicy="no-referrer"', html)
        for source in ("/accounts/logout/", "data:image/png;base64,AA", "a.png"):
            with self.subTest(source=source):
                self.assertNotIn("<img", render_markdown(f"![alt]({source})"))

    def test_safe_links_get_rel(self):
        html = render_markdown("[ok](https://example.com)")

        self.assertIn('href="https://example.com"', html)
        self.assertIn('rel="nofollow noopener noreferrer"', html)

    def test_line_breaks_are_kept(self):
        self.assertIn("<br", render_markdown("one\ntwo"))


class ReadNoteMarkdownTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = get_user_model().objects.create_user("writer", password="x")

    def make_note(self, title, content):
        return Note.objects.create(title=title, content=content, author=self.author)

    def get(self, note):
        return self.client.get(reverse("read_note", args=[note.pk]))

    def test_markdown_is_rendered(self):
        note = self.make_note("md", "# Heading\n\n**strong**")

        response = self.get(note)

        self.assertContains(
            response, '<h2 class="md-h1" id="md-heading">Heading</h2>', html=True
        )
        self.assertContains(response, "<strong>strong</strong>", html=True)

    def test_script_in_content_is_never_rendered(self):
        note = self.make_note("xss", "<script>alert(1)</script>")

        response = self.get(note)

        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, escape("<script>alert(1)</script>"))

    def test_javascript_link_is_never_rendered(self):
        note = self.make_note("link", "[click](javascript:alert(1))")

        response = self.get(note)

        self.assertNotContains(response, 'href="javascript:')

    def test_old_plain_text_note_keeps_its_line_breaks(self):
        note = self.make_note("old", "first line\nsecond line\nthird line")

        response = self.get(note)

        # markdown-it renders soft breaks as "<br />" (same look as <br>).
        self.assertContains(response, "first line<br />\nsecond line<br />\nthird line")

    def test_disabled_falls_back_to_plain_text(self):
        note = self.make_note("off", "# not a heading\n<b>x</b>")

        with mock.patch.object(config, "MARKDOWN_ENABLED", False):
            response = self.get(note)

        self.assertNotContains(response, "<h1>")
        self.assertContains(response, "# not a heading")
        self.assertNotContains(response, "<b>x</b>")
        self.assertContains(response, escape("<b>x</b>"))

    def test_markdown_adds_no_queries(self):
        plain = self.make_note("plain", "just text")
        rich = self.make_note("rich", "# Heading\n\n- a\n- b\n\n[l](https://e.com)")

        with CaptureQueriesContext(connection) as plain_queries:
            self.get(plain)
        with CaptureQueriesContext(connection) as rich_queries:
            self.get(rich)

        self.assertEqual(len(rich_queries), len(plain_queries))

    def test_stored_content_is_not_modified(self):
        raw = "# Heading\n\n**strong** <b>x</b>"
        note = self.make_note("raw", raw)

        self.get(note)
        note.refresh_from_db()

        self.assertEqual(note.content, raw)


class DeleteNoteMarkdownTests(TestCase):
    def test_confirmation_summary_renders_markdown_safely(self):
        author = get_user_model().objects.create_user("delete-writer", password="x")
        note = Note.objects.create(
            title="delete preview",
            content="**strong**\n\n<script>x</script>",
            author=author,
        )
        self.client.force_login(author)

        response = self.client.get(reverse("delete_note", args=[note.pk]))

        self.assertContains(response, "<strong>strong</strong>", html=True)
        self.assertNotContains(response, "<script>x</script>")
        self.assertContains(response, escape("<script>x</script>"))
