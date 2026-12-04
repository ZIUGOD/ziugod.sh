from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils.html import escape

from ..models import Note

TITLES = [
    "`code` title",
    "- dash title",
    "--- rule title",
    "# hash title",
    "**bold** title",
    "~~strike~~ title",
    "[link](https://example.com) title",
    "> quote title",
]


class RawTitleTests(TestCase):
    """Titles are plain text everywhere: Markdown applies to note content only."""

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("t", password="x")
        for title in TITLES:
            Note.objects.create(title=title, content="body", author=cls.user)

    def assert_raw_titles(self, response):
        html = response.content.decode()
        for title in TITLES:
            with self.subTest(title=title):
                self.assertIn(escape(title), html)
        for rendered in ("<code>", "<strong>", "<s>", "<hr", "<blockquote"):
            with self.subTest(rendered=rendered):
                self.assertNotIn(rendered, html)

    def test_index_shows_titles_as_typed(self):
        self.assert_raw_titles(self.client.get(reverse("index")))

    def test_profile_shows_titles_as_typed(self):
        self.assert_raw_titles(self.client.get(reverse("profile", args=["t"])))

    def test_note_page_title_is_raw_too(self):
        note = Note.objects.get(title="**bold** title")

        response = self.client.get(reverse("read_note", args=[note.pk]))

        self.assertContains(response, escape("**bold** title"))
