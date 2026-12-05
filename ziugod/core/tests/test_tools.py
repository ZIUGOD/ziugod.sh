"""Browser tools: palette, drafts, table of contents and reading bar."""

import json
import re
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from core import config
from core.tools import SAVED_COOKIE
from features.notes.models import Note

STATIC = settings.BASE_DIR / "static"
SCRIPTS = (
    "core/js/brake.js",
    "core/js/memory.js",
    "core/js/palette.js",
    "core/js/drafts.js",
    "core/js/effects.js",
    "core/js/password.js",
    "notes/js/read_note.js",
)


def tool_settings(response):
    match = re.search(
        r'<script id="tool-settings" type="application/json">(.*?)</script>',
        response.content.decode(),
        re.S,
    )
    return json.loads(match.group(1))


class ToolsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            "neo", email="neo@example.com", password="x"
        )
        cls.note = Note.objects.create(title="a", content="b", author=cls.user)

    def test_visitor_gets_no_personal_settings(self):
        values = tool_settings(self.client.get(reverse("index")))

        self.assertEqual(values["user"], "")
        for address in ("profile", "create", "status"):
            self.assertEqual(values["urls"][address], "")
        self.assertEqual(values["urls"]["note"], reverse("read_note", args=[0]))

    def test_signed_in_settings(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("index"))

        self.assertEqual(tool_settings(response)["urls"]["profile"], "/u/neo/")
        self.assertNotIn("neo@example.com", json.dumps(tool_settings(response)))
        self.assertContains(response, "data-clear-drafts")

    def test_note_page_loads_its_helpers(self):
        response = self.client.get(reverse("read_note", args=[self.note.pk]))

        self.assertContains(response, "notes/js/read_note.js")
        self.assertContains(response, "data-palette-open")

    def test_palette_can_be_turned_off(self):
        with mock.patch.object(config, "PALETTE_ENABLED", False):
            response = self.client.get(reverse("index"))

        self.assertNotContains(response, "data-palette-open")
        self.assertFalse(tool_settings(response)["palette"])

    def test_brake_settings_and_switch(self):
        response = self.client.get(reverse("index"))
        self.assertContains(response, "core/js/brake.js")
        self.assertEqual(
            tool_settings(response)["brake"]["windowMs"],
            config.BRAKE_WINDOW_SECONDS * 1000,
        )

        with mock.patch.object(config, "BRAKE_ENABLED", False):
            response = self.client.get(reverse("index"))
        self.assertNotContains(response, "core/js/brake.js")
        self.assertIsNone(tool_settings(response)["brake"])

    def test_forms_are_marked_for_drafts(self):
        self.client.force_login(self.user)
        create = self.client.get(reverse("create_note"))
        update = self.client.get(reverse("update_note", args=[self.note.pk]))

        self.assertContains(create, 'data-draft="new"')
        self.assertContains(update, f'data-draft="{self.note.pk}"')
        self.assertNotContains(create, "data-draft-rejected")

    def test_saving_tells_the_browser_to_drop_the_draft(self):
        self.client.force_login(self.user)
        created = self.client.post(
            reverse("create_note"), {"title": "new one", "content": "text"}
        )
        updated = self.client.post(
            reverse("update_note", args=[self.note.pk]),
            {"title": "a", "content": "changed"},
        )

        self.assertEqual(created.cookies[SAVED_COOKIE].value, "new")
        self.assertEqual(updated.cookies[SAVED_COOKIE].value, str(self.note.pk))

    def test_a_rejected_form_keeps_the_draft(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse("create_note"), {"title": "a"})

        self.assertNotIn(SAVED_COOKIE, response.cookies)
        self.assertContains(response, 'data-draft-rejected="true"')

    def test_scripts_never_call_the_server(self):
        for name in SCRIPTS:
            with self.subTest(script=name):
                self.assertNotRegex(
                    (STATIC / name).read_text(),
                    r"fetch\(|XMLHttpRequest|sendBeacon|WebSocket|EventSource",
                )

    def test_colors_come_from_the_tokens(self):
        for name in ("tools.css", "password.css"):
            css = (STATIC / "core" / "css" / name).read_text()
            css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)

            with self.subTest(style=name):
                self.assertNotRegex(css, r"#[0-9a-fA-F]{3,8}\b")
                self.assertNotRegex(css, r"rgba?\(\s*\d")
