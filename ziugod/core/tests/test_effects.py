"""The "living terminal" effects: switches, page markup, at no server cost."""

import json
import re
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from core import config
from core.effects import EFFECTS
from features.notes.models import Note

STATIC = settings.BASE_DIR / "static" / "core"
NAMES = [name for name, *_ in EFFECTS]


def page_settings(response):
    match = re.search(
        r'<script id="fx-settings" type="application/json">(.*?)</script>',
        response.content.decode(),
        re.S,
    )
    return json.loads(match.group(1)) if match else None


def switches(**overrides):
    """Every effect on, whatever the environment says, except the overrides."""
    values = {"EFFECTS_ENABLED": True, "EFFECTS_PANEL": True}
    values.update({switch: True for _, switch, *_ in EFFECTS})
    values.update(overrides)
    return mock.patch.multiple(config, **values)


class EffectsPageTests(TestCase):
    def test_all_effects_are_offered_with_their_switches(self):
        with switches():
            response = self.client.get(reverse("index"))

        self.assertEqual(page_settings(response)["effects"], NAMES)
        self.assertContains(response, "core/js/effects.js")
        self.assertContains(response, "core/css/effects.css")
        self.assertContains(response, "data-fx-idle")
        self.assertContains(response, "data-fx-type")
        for name in NAMES:
            self.assertContains(response, f'data-fx-toggle="{name}"')

    def test_effects_cost_the_server_nothing(self):
        author = get_user_model().objects.create_user("neo", password="x")
        Note.objects.create(title="a", content="b", author=author)
        queries = []
        for enabled in (False, True):
            with switches(EFFECTS_ENABLED=enabled):
                with CaptureQueriesContext(connection) as captured:
                    response = self.client.get(reverse("index"))
            queries.append(len(captured))

        self.assertEqual(queries[0], queries[1])
        self.assertNotIn("statsUrl", page_settings(response))
        self.assertContains(response, 'data-fx-total="1"')
        self.assertEqual(self.client.get("/effects/stats/").status_code, 404)
        script = (STATIC / "js" / "effects.js").read_text()
        self.assertNotRegex(script, r"fetch\(|XMLHttpRequest|sendBeacon|WebSocket")

    def test_master_switch_removes_everything(self):
        with switches(EFFECTS_ENABLED=False):
            response = self.client.get(reverse("index"))

        self.assertIsNone(page_settings(response))
        self.assertNotContains(response, "effects.js")
        self.assertNotContains(response, "data-fx-idle")
        self.assertNotContains(response, "data-fx-panel")

    def test_one_effect_can_be_removed(self):
        with switches(EFFECT_RAIN=False, EFFECT_IDLE_TERMINAL=False):
            response = self.client.get(reverse("index"))

        self.assertEqual(
            page_settings(response)["effects"], ["pulse", "avatar", "boot"]
        )
        self.assertNotContains(response, 'data-fx-toggle="rain"')
        self.assertNotContains(response, "data-fx-idle")

    def test_panel_can_be_hidden(self):
        with switches(EFFECTS_PANEL=False):
            response = self.client.get(reverse("index"))

        self.assertNotContains(response, "data-fx-panel")
        self.assertEqual(page_settings(response)["effects"], NAMES)

    def test_whoami_and_hostile_phrases_are_safe(self):
        user = get_user_model().objects.create_user("neo", password="x")
        self.client.force_login(user)
        hostile = "</script><script>alert(1)</script>"

        with switches(IDLE_TERMINAL_PHRASES=[hostile]):
            response = self.client.get(reverse("index"))

        self.assertNotContains(response, hostile)
        self.assertEqual(page_settings(response)["user"], "neo")
        self.assertEqual(page_settings(response)["phrases"], [hostile])


class EffectsStylesTests(TestCase):
    def test_colors_come_from_the_tokens(self):
        css = (STATIC / "css" / "effects.css").read_text()
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)

        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,8}\b")
        self.assertNotRegex(css, r"rgba?\(\s*\d")
