import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from core import csp

TEMPLATES = settings.BASE_DIR / "templates"


def directives(header: str) -> dict[str, list[str]]:
    parts = (part.split() for part in header.split(";") if part.strip())
    return {name: sources for name, *sources in parts}


class PolicyTests(TestCase):
    def test_pages_carry_a_strict_policy(self):
        policy = directives(
            self.client.get(reverse("login"))["Content-Security-Policy"]
        )
        self.assertEqual(policy["default-src"], ["'none'"])
        self.assertEqual(policy["script-src"], ["'self'"])
        self.assertEqual(policy["frame-ancestors"], ["'none'"])
        self.assertEqual(policy["base-uri"], ["'none'"])
        self.assertEqual(policy["form-action"], ["'self'"])
        self.assertNotIn("'unsafe-inline'", policy["style-src"])

    def test_the_admin_has_it_too(self):
        response = self.client.get(reverse("admin:login"))
        self.assertIn("script-src 'self'", response["Content-Security-Policy"])

    def test_the_stylesheet_taken_from_elsewhere_is_the_one_allowed(self):
        base = (TEMPLATES / "base.html").read_text(encoding="utf-8")
        self.assertEqual(
            re.findall(r'href="(https://[^"]+)"', base), [csp.BOOTSTRAP_CSS]
        )

    def test_the_error_page_keeps_its_style(self):
        hashes = csp.style_hashes(TEMPLATES / "500.html")
        self.assertEqual(len(hashes), 1)
        self.assertIn(hashes[0], settings.SECURE_CSP["style-src"])

    def test_the_editor_gets_the_nonce_of_the_header(self):
        user = get_user_model().objects.create_user("ada", password="x")
        self.client.force_login(user)
        response = self.client.get(reverse("create_note"))
        tag = re.search(r'editor\.js" nonce="([^"]+)"', response.content.decode())
        self.assertIsNotNone(tag)
        self.assertIn(f"'nonce-{tag[1]}'", response["Content-Security-Policy"])

    def test_no_template_writes_inline_scripts_or_handlers(self):
        # The policy would silently block them. Data blocks (json_script) are
        # written by Django, not in the templates.
        pattern = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>|\son[a-z]+=\"|javascript:")
        for template in TEMPLATES.rglob("*.html"):
            with self.subTest(template=template.name):
                self.assertIsNone(pattern.search(template.read_text(encoding="utf-8")))

    def test_without_pictures_in_notes_only_the_avatar_loads_from_outside(self):
        policy = csp.policy(
            templates=TEMPLATES,
            note_images=False,
            avatar_url="https://avatars.example.com/u/1?v=4",
        )
        self.assertEqual(
            policy["img-src"], ["'self'", "data:", "https://avatars.example.com"]
        )

    @override_settings(SECURE_CSP={}, SECURE_CSP_REPORT_ONLY={})
    def test_it_can_be_switched_off(self):
        response = self.client.get(reverse("login"))
        self.assertNotIn("Content-Security-Policy", response)
        self.assertNotIn("Content-Security-Policy-Report-Only", response)
