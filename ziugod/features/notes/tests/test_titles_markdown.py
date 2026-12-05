"""Titles and statuses show inline Markdown on every page that displays them."""

from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils.html import escape

from core import config

from ..models import Note, Profile

FORMATTED = "**bold** ==mark== `code` title"
RENDERED = "<strong>bold</strong> <mark>mark</mark> <code>code</code> title"
BLOCK_LIKE = ["- dash title", "--- rule title", "# hash title", "> quote title"]


class TitleMarkdownTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("t", password="x")
        cls.note = Note.objects.create(title=FORMATTED, content="body", author=cls.user)

    def pages(self):
        self.client.force_login(self.user)
        return (
            reverse("index"),
            reverse("profile", args=["t"]),
            reverse("read_note", args=[self.note.pk]),
            reverse("delete_note", args=[self.note.pk]),
        )

    def test_titles_are_formatted_wherever_they_are_listed(self):
        for url in self.pages():
            with self.subTest(url=url):
                self.assertContains(self.client.get(url), RENDERED)

    def test_browser_tab_gets_the_title_without_marks(self):
        response = self.client.get(reverse("read_note", args=[self.note.pk]))

        self.assertContains(response, "· bold mark code title</title>")

    def test_block_syntax_stays_text(self):
        for title in BLOCK_LIKE:
            Note.objects.create(title=title, content="body", author=self.user)

        html = self.client.get(reverse("index")).content.decode()

        for title in BLOCK_LIKE:
            with self.subTest(title=title):
                self.assertIn(escape(title), html)
        self.assertNotIn("<blockquote", html)
        self.assertNotIn("<hr", html)

    def test_title_links_and_html_cannot_break_the_row_link(self):
        Note.objects.create(
            title="[out](https://example.com) <b>x</b>",
            content="body",
            author=self.user,
        )

        response = self.client.get(reverse("index"))

        self.assertNotContains(response, 'href="https://example.com"')
        self.assertNotContains(response, "<b>x</b>")
        self.assertContains(response, escape("<b>x</b>"))

    def test_status_is_formatted_on_the_profile(self):
        Profile.objects.create(user=self.user, status="*busy* ==now==")

        response = self.client.get(reverse("profile", args=["t"]))

        self.assertContains(response, "<em>busy</em> <mark>now</mark>")

    def test_disabled_shows_titles_as_typed(self):
        with mock.patch.object(config, "MARKDOWN_ENABLED", False):
            response = self.client.get(reverse("index"))

        self.assertContains(response, FORMATTED)
        self.assertNotContains(response, "<strong>bold</strong>")
