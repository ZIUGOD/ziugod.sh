"""Notes must not be able to keep the server busy for long."""

import time
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from core import config
from core.markdown import extract_tags, limits, render_markdown

from ..models import Note
from .test_notes import make_note, make_user

# Openings that never close, and addresses with no space between them. Each of
# these once took from several seconds to half a minute at this size.
HOSTILE = (
    "<u>",
    "<kbd>\n",
    "%%a\n",
    "%%a\n\n",
    "<details>\n",
    "<details open>\n",
    "://",
    "<http://",
    "https://a.test/",
    "a.https://x/",
)
SIZE = 32_000
# Far above what a slow machine needs, far below the quadratic times.
SECONDS = 3


class RenderingTimeTests(SimpleTestCase):
    def test_hostile_text_renders_quickly(self):
        for unit in HOSTILE:
            with self.subTest(unit=unit):
                text = (unit * (SIZE // len(unit) + 1))[:SIZE]
                started = time.perf_counter()

                render_markdown(text)
                extract_tags(text)

                self.assertLess(time.perf_counter() - started, SECONDS)


class PairedTagTests(SimpleTestCase):
    def test_nested_tags_close_in_order(self):
        self.assertIn("<u>a <u>b</u> c</u> d", render_markdown("<u>a <u>b</u> c</u> d"))

    def test_an_unclosed_tag_leaves_a_later_pair_alone(self):
        self.assertIn("&lt;u&gt;a <u>b</u>", render_markdown("<u>a <u>b</u>"))

    def test_a_tag_is_not_closed_outside_the_tag_that_holds_it(self):
        self.assertIn(
            "<u>&lt;kbd&gt;x</u>&lt;/kbd&gt;", render_markdown("<u><kbd>x</u></kbd>")
        )

    def test_only_ascii_spellings_of_a_tag_count(self):
        # "ſ" (long s) matches "s" when case is ignored the Unicode way.
        self.assertNotIn("<ſub>", render_markdown("<ſub>x</ſub>"))


class LookaheadTests(SimpleTestCase):
    def test_past_the_budget_an_opening_stays_text(self):
        source = "<details>\n\nbody\n\n</details>"
        self.assertIn("<details", render_markdown(source))

        with mock.patch.object(limits, "LOOKAHEAD_LINES", 2):
            self.assertIn("&lt;details&gt;", render_markdown(source))

    def test_each_text_gets_its_own_budget(self):
        source = "%%\nhidden\n%%\n\nshown"

        with mock.patch.object(limits, "LOOKAHEAD_LINES", 2):
            for _ in range(3):
                self.assertNotIn("hidden", render_markdown(source))


class BareLinkTests(SimpleTestCase):
    def test_addresses_still_become_links(self):
        for source, target in (
            ("see https://a.test/x?y=1 now", "https://a.test/x?y=1"),
            ("(https://a.test/x_(y))", "https://a.test/x_(y)"),
            ("**https://a.test**", "https://a.test"),
            ("write to me@example.com.", "mailto:me@example.com"),
            ("first\nme@a.test https://b.test", "https://b.test"),
        ):
            with self.subTest(source=source):
                self.assertIn(f'href="{target}"', render_markdown(source))

    def test_a_very_long_bare_address_stays_text_but_a_link_does_not(self):
        address = "https://a.test/" + "x" * limits.MAX_BARE_URL

        self.assertNotIn("href", render_markdown(address))
        self.assertIn("href", render_markdown(f"[long]({address})"))

    def test_the_end_of_a_long_word_is_not_a_scheme(self):
        word = "a" * (limits.MAX_SCHEME + 5)

        self.assertNotIn("href", render_markdown(f"{word}://x.test"))


class NoteSizeTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)

    def post(self, url, content):
        return self.client.post(url, {"title": "Sized", "content": content})

    def test_a_note_at_the_limit_is_saved(self):
        with mock.patch.object(config, "NOTE_CONTENT_MAX_LENGTH", 1_000):
            self.post(reverse("create_note"), "x" * 1_000)

        self.assertEqual(Note.objects.get().content, "x" * 1_000)

    def test_a_longer_note_is_refused_and_kept_in_the_form(self):
        with mock.patch.object(config, "NOTE_CONTENT_MAX_LENGTH", 1_000):
            response = self.post(reverse("create_note"), "x" * 1_001)

        self.assertContains(response, "the limit is 1,000")
        self.assertContains(response, "x" * 1_001)
        self.assertFalse(Note.objects.exists())

    def test_editing_a_note_past_the_limit_leaves_it_as_it_was(self):
        note = make_note(self.user, title="Sized", content="short")

        with mock.patch.object(config, "NOTE_CONTENT_MAX_LENGTH", 1_000):
            self.post(reverse("update_note", args=[note.pk]), "x" * 1_001)

        note.refresh_from_db()
        self.assertEqual(note.content, "short")
