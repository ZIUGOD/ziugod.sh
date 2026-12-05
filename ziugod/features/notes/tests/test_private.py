"""Private notes: only the author sees them, wherever notes show up."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from features.notes.models import Note
from features.vault.models import Vault


class PrivateNoteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.owner = users.create_user("owner", password="x")
        cls.other = users.create_user("other", password="x")
        cls.admin = users.create_superuser("boss", password="x")
        cls.secret = Note.objects.create(
            title="Secret plan", content="hidden", author=cls.owner, is_private=True
        )
        cls.public = Note.objects.create(
            title="Open note", content="see [[Secret plan]]", author=cls.owner
        )

    def url(self, name, note=None):
        return reverse(name, args=[(note or self.secret).pk])

    def test_only_the_owner_finds_it_in_lists(self):
        pages = (reverse("index"), reverse("profile", args=["owner"]))
        for user in (None, self.other, self.admin, self.owner):
            self.client.logout()
            if user:
                self.client.force_login(user)
            for page in pages:
                with self.subTest(user=user, page=page):
                    response = self.client.get(page)
                    mine = user == self.owner
                    self.assertEqual("Secret plan" in response.content.decode(), mine)
                    self.assertEqual(response.context["paginator"].count, 1 + mine)

    def test_others_get_404_on_every_route(self):
        for user in (self.other, self.admin):
            self.client.force_login(user)
            for name in ("read_note", "update_note", "delete_note"):
                with self.subTest(user=user, route=name):
                    self.assertEqual(self.client.get(self.url(name)).status_code, 404)
            self.client.post(self.url("delete_note"))
        self.client.logout()
        self.assertEqual(self.client.get(self.url("read_note")).status_code, 404)
        self.assertTrue(Note.objects.filter(pk=self.secret.pk).exists())

    def test_owner_reads_it_without_caching(self):
        self.client.force_login(self.owner)
        response = self.client.get(self.url("read_note"))

        self.assertContains(response, "PRIVATE")
        self.assertContains(response, "data-private")
        self.assertIn("no-store", response["Cache-Control"])

    def test_wikilinks_do_not_reveal_it(self):
        address = f'href="{self.url("read_note")}"'
        page = self.url("read_note", self.public)

        self.assertNotContains(self.client.get(page), address)
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(page), address)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(page), address)

    def test_admin_hides_other_peoples_private_notes(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("admin:notes_note_changelist"))

        self.assertContains(response, "Open note")
        self.assertNotContains(response, "Secret plan")

    def test_create_and_publish(self):
        self.client.force_login(self.other)
        Vault.create(self.other, "x")
        self.client.post(reverse("vault_unlock"), {"password": "x"})
        self.client.post(
            reverse("create_note"),
            {"title": "Mine", "content": "x", "is_private": "on"},
        )
        note = Note.objects.get(author=self.other)
        self.assertTrue(note.is_private and note.sealed)

        self.client.post(
            self.url("update_note", note), {"title": "Mine", "content": "x"}
        )
        note.refresh_from_db()
        self.assertFalse(note.is_private)

    def test_a_hidden_title_is_not_revealed(self):
        self.client.force_login(self.other)
        response = self.client.post(
            reverse("create_note"), {"title": "Secret plan", "content": "x"}
        )

        self.assertEqual(response.status_code, 302)

    def test_visible_titles_stay_unique(self):
        self.client.force_login(self.owner)
        for data in (
            {"title": "Open note"},
            {"title": "Open note", "is_private": "on"},
            {"title": "Secret plan"},
        ):
            with self.subTest(data=data):
                response = self.client.post(
                    reverse("create_note"), {"content": "x", **data}
                )
                self.assertContains(response, "already exists")

    def test_publishing_over_a_public_title_is_refused(self):
        Note.objects.create(title="Secret plan", content="x", author=self.other)
        self.client.force_login(self.owner)
        response = self.client.post(
            self.url("update_note"), {"title": "Secret plan", "content": "x"}
        )

        self.assertContains(response, "already exists")
