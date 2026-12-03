from datetime import timedelta

from django.contrib.auth import get_user_model
from django.template.loader import render_to_string
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from ..models import SUMMARY_LENGTH, Note

User = get_user_model()


def make_user(username="tester", **kwargs):
    return User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="secret123",
        **kwargs,
    )


def make_note(author, title="A note", content="Some content"):
    return Note.objects.create(title=title, content=content, author=author)


class NoteModelTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_str_returns_title(self):
        note = make_note(self.user, title="My title")
        self.assertEqual(str(note), "My title")

    def test_was_published_recently_with_future_note(self):
        note = make_note(self.user)
        note.created_at = timezone.now() + timedelta(days=30)
        self.assertIs(note.was_published_recently(), False)

    def test_was_published_recently_with_old_note(self):
        note = make_note(self.user)
        note.created_at = timezone.now() - timedelta(days=4)
        self.assertIs(note.was_published_recently(), False)

    def test_was_published_recently_with_recent_note(self):
        note = make_note(self.user)
        note.created_at = timezone.now() - timedelta(hours=1)
        self.assertIs(note.was_published_recently(), True)

    def test_note_summary_truncates_long_content(self):
        note = make_note(self.user, content="a" * 120)
        self.assertEqual(note.note_summary(), "a" * SUMMARY_LENGTH + "...")

    def test_note_summary_keeps_short_content(self):
        note = make_note(self.user, content="short")
        self.assertEqual(note.note_summary(), "short")

    def test_age_includes_days(self):
        note = make_note(self.user)
        note.created_at = timezone.now() - timedelta(days=2, hours=3, minutes=4)
        self.assertTrue(note.age().startswith("2d 03h 04m"))

    def test_get_absolute_url(self):
        note = make_note(self.user)
        self.assertEqual(note.get_absolute_url(), reverse("read_note", args=[note.pk]))


class IndexViewTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_lists_existing_notes_for_anonymous_user(self):
        note = make_note(self.user, title="First note")

        response = self.client.get(reverse("index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "First note")
        self.assertIn(note, response.context["notes"])

    def test_empty_state(self):
        response = self.client.get(reverse("index"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "directory is empty")

    def test_post_not_allowed(self):
        response = self.client.post(reverse("index"))
        self.assertEqual(response.status_code, 405)


class CreateNoteViewTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_requires_login(self):
        url = reverse("create_note")

        response = self.client.get(url)

        self.assertRedirects(response, f"{reverse('login')}?next={url}")

    def test_get_renders_form(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("create_note"))

        self.assertEqual(response.status_code, 200)
        self.assertIn("form", response.context)

    def test_post_creates_note_with_current_user_as_author(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("create_note"),
            {"title": "New note", "content": "Created through tests"},
        )

        note = Note.objects.get(title="New note")
        self.assertEqual(note.author, self.user)
        self.assertRedirects(response, reverse("read_note", args=[note.pk]))

    def test_post_invalid_form_rerenders_with_errors(self):
        self.client.force_login(self.user)

        response = self.client.post(
            reverse("create_note"), {"title": "", "content": ""}
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(Note.objects.count(), 0)

    def test_post_duplicate_title_is_rejected(self):
        self.client.force_login(self.user)
        make_note(self.user, title="Same title")

        response = self.client.post(
            reverse("create_note"), {"title": "Same title", "content": "x"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("title", response.context["form"].errors)
        self.assertEqual(Note.objects.count(), 1)

    def test_put_not_allowed(self):
        self.client.force_login(self.user)
        response = self.client.put(reverse("create_note"))
        self.assertEqual(response.status_code, 405)


class ReadNoteViewTests(TestCase):
    def setUp(self):
        self.author = make_user("author")
        self.other = make_user("other")
        self.note = make_note(self.author, title="Read me", content="Body content")
        self.url = reverse("read_note", args=[self.note.pk])

    def test_shows_note_to_anonymous_user(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Read me")
        self.assertContains(response, "Body content")
        self.assertIs(response.context["is_author"], False)

    def test_author_sees_actions(self):
        self.client.force_login(self.author)

        response = self.client.get(self.url)

        self.assertIs(response.context["is_author"], True)
        self.assertContains(response, reverse("update_note", args=[self.note.pk]))
        self.assertContains(response, reverse("delete_note", args=[self.note.pk]))

    def test_other_user_does_not_see_actions(self):
        self.client.force_login(self.other)

        response = self.client.get(self.url)

        self.assertIs(response.context["is_author"], False)
        self.assertNotContains(response, reverse("update_note", args=[self.note.pk]))

    def test_missing_note_returns_404(self):
        response = self.client.get(reverse("read_note", args=[9999]))
        self.assertEqual(response.status_code, 404)

    def test_escapes_html_in_content(self):
        note = make_note(self.author, title="XSS", content="<script>alert(1)</script>")

        response = self.client.get(reverse("read_note", args=[note.pk]))

        self.assertNotContains(response, "<script>alert(1)</script>")


class UpdateNoteViewTests(TestCase):
    def setUp(self):
        self.author = make_user("author")
        self.other = make_user("other")
        self.note = make_note(self.author, title="Old title", content="Old content")
        self.url = reverse("update_note", args=[self.note.pk])

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('login')}?next={self.url}")

    def test_author_can_get_form(self):
        self.client.force_login(self.author)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)

    def test_author_can_update(self):
        self.client.force_login(self.author)

        response = self.client.post(
            self.url, {"title": "Updated title", "content": "Updated content"}
        )

        self.assertRedirects(response, reverse("read_note", args=[self.note.pk]))
        self.note.refresh_from_db()
        self.assertEqual(self.note.title, "Updated title")
        self.assertEqual(self.note.content, "Updated content")

    def test_invalid_update_rerenders_form(self):
        self.client.force_login(self.author)

        response = self.client.post(self.url, {"title": "", "content": "x"})

        self.assertEqual(response.status_code, 200)
        self.note.refresh_from_db()
        self.assertEqual(self.note.title, "Old title")

    def test_other_user_gets_403_on_get(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_other_user_cannot_update(self):
        self.client.force_login(self.other)

        response = self.client.post(self.url, {"title": "Hacked", "content": "Hacked"})

        self.assertEqual(response.status_code, 403)
        self.note.refresh_from_db()
        self.assertEqual(self.note.title, "Old title")


class DeleteNoteViewTests(TestCase):
    def setUp(self):
        self.author = make_user("author")
        self.other = make_user("other")
        self.note = make_note(self.author, title="Delete me")
        self.url = reverse("delete_note", args=[self.note.pk])

    def test_requires_login(self):
        response = self.client.post(self.url)
        self.assertRedirects(response, f"{reverse('login')}?next={self.url}")
        self.assertTrue(Note.objects.filter(pk=self.note.pk).exists())

    def test_get_shows_confirmation_and_keeps_note(self):
        self.client.force_login(self.author)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(Note.objects.filter(pk=self.note.pk).exists())

    def test_author_can_delete(self):
        self.client.force_login(self.author)

        response = self.client.post(self.url)

        self.assertRedirects(response, reverse("index"))
        self.assertFalse(Note.objects.filter(pk=self.note.pk).exists())

    def test_other_user_gets_403_and_note_survives(self):
        self.client.force_login(self.other)

        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.post(self.url).status_code, 403)
        self.assertTrue(Note.objects.filter(pk=self.note.pk).exists())


class AuthViewTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_login_page_renders(self):
        response = self.client.get(reverse("login"))
        self.assertEqual(response.status_code, 200)

    def test_login_redirects_to_index(self):
        response = self.client.post(
            reverse("login"), {"username": "tester", "password": "secret123"}
        )
        self.assertRedirects(response, reverse("index"))

    def test_logout_requires_post_and_redirects_to_login(self):
        self.client.force_login(self.user)

        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)

        response = self.client.post(reverse("logout"))

        self.assertRedirects(response, reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)


class ErrorPageTests(TestCase):
    def test_404_uses_custom_template(self):
        response = self.client.get("/this/does/not/exist/")

        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertContains(response, "[404]", status_code=404)

    def test_403_uses_custom_template(self):
        author = make_user("author")
        other = make_user("other")
        note = make_note(author)
        self.client.force_login(other)

        response = self.client.get(reverse("update_note", args=[note.pk]))

        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, "403.html")
        self.assertContains(response, "[403]", status_code=403)

    def test_500_template_renders_standalone(self):
        html = render_to_string("500.html")

        self.assertIn("[500]", html)
        self.assertNotIn("{%", html)
