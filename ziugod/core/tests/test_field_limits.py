"""No field takes more than the site accepts."""

from html.parser import HTMLParser
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from core import config
from features.notes.models import Note

# A password that exists only in these tests.
MIXED = "Vq7#mLz2!tRw9@pXe4&kBn6Wx3?Jm8!Ts5&Hd2^"


class Fields(HTMLParser):
    """The text fields of a page, with their maximum."""

    def __init__(self, html):
        super().__init__()
        self.found = {}
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        kind = attrs.get("type", "text")
        if "hidden" in (attrs.get("class") or "").split():
            return  # the admin's unseen user name, there for password managers
        if tag == "textarea" or (tag == "input" and kind in ("text", "password")):
            self.found[attrs.get("name")] = attrs.get("maxlength")


class FieldLimitTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.user = users.create_user("neo", password=MIXED)
        cls.boss = users.create_superuser("boss", password=MIXED)
        cls.note = Note.objects.create(title="t", content="c", author=cls.boss)

    def assert_all_limited(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, path)
        fields = Fields(response.content.decode()).found
        self.assertTrue(fields, path)
        unlimited = [name for name, limit in fields.items() if not limit]
        self.assertEqual(unlimited, [], path)
        return fields

    def test_the_sign_in_pages(self):
        for path in (reverse("login"), reverse("admin:login")):
            with self.subTest(path=path):
                fields = self.assert_all_limited(path)
                self.assertEqual(fields["password"], str(config.PASSWORD_MAX_LENGTH))

    def test_the_pages_of_a_signed_in_user(self):
        self.client.force_login(self.user)

        for name in ("create_note", "edit_status", "password_change", "vault_setup"):
            with self.subTest(name=name):
                self.assert_all_limited(reverse(name))

    def test_the_admin_pages_that_take_passwords_and_notes(self):
        self.client.force_login(self.boss)

        for path in (
            reverse("admin:auth_user_add"),
            reverse("admin:auth_user_password_change", args=[self.user.pk]),
        ):
            with self.subTest(path=path):
                fields = self.assert_all_limited(path)
                self.assertEqual(fields["password1"], str(config.PASSWORD_MAX_LENGTH))
        response = self.client.get(
            reverse("admin:notes_note_change", args=[self.note.pk])
        )
        self.assertContains(response, f'maxlength="{config.NOTE_CONTENT_MAX_LENGTH}"')

    def test_a_password_past_the_maximum_is_refused(self):
        limit = config.PASSWORD_MAX_LENGTH
        longest = (MIXED * 10)[:limit]

        validate_password(longest)
        with self.assertRaises(ValidationError) as refused:
            validate_password(longest + "x")
        self.assertEqual(
            [error.code for error in refused.exception.error_list],
            ["password_too_long"],
        )

    def test_line_breaks_count_once_as_in_the_browser(self):
        self.client.force_login(self.user)

        with mock.patch.object(config, "NOTE_CONTENT_MAX_LENGTH", 1_000):
            self.client.post(
                reverse("create_note"), {"title": "lines", "content": "a\r\n" * 500}
            )

        self.assertTrue(Note.objects.filter(title="lines").exists())
