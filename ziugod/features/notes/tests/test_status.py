from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from ..models import STATUS_MAX_LENGTH, Note, Profile

User = get_user_model()


def make_user(username):
    return User.objects.create_user(
        username=username, email=f"{username}@example.com", password="secret123"
    )


class StatusModelTests(TestCase):
    def test_user_has_no_status_by_default(self):
        user = make_user("alice")

        self.assertFalse(Profile.objects.filter(user=user).exists())
        self.assertFalse(hasattr(User.objects.get(pk=user.pk), "profile"))

    def test_status_field_has_no_default(self):
        field = Profile._meta.get_field("status")

        self.assertFalse(field.has_default())
        self.assertFalse(field.blank)

    def test_deleting_user_deletes_profile(self):
        user = make_user("alice")
        Profile.objects.create(user=user, status="hi")

        user.delete()

        self.assertEqual(Profile.objects.count(), 0)


class StatusDisplayTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice")
        self.bob = make_user("bob")
        self.profile_url = reverse("profile", args=["alice"])

    def test_no_status_row_is_shown_to_visitors(self):
        response = self.client.get(self.profile_url)

        self.assertIsNone(response.context["status"])
        self.assertNotContains(response, "status:")
        self.assertNotContains(response, reverse("edit_status"))

    def test_status_is_shown_publicly(self):
        Profile.objects.create(user=self.alice, status="Reading about Django")

        response = self.client.get(self.profile_url)

        self.assertContains(response, "Reading about Django")
        self.assertContains(response, "status:")

    def test_status_is_escaped(self):
        Profile.objects.create(user=self.alice, status="<script>alert(1)</script>")

        response = self.client.get(self.profile_url)

        self.assertNotContains(response, "<script>alert(1)</script>")

    def test_status_belongs_only_to_its_user(self):
        Profile.objects.create(user=self.alice, status="Alice status")

        response = self.client.get(reverse("profile", args=["bob"]))

        self.assertNotContains(response, "Alice status")
        self.assertIsNone(response.context["status"])

    def test_owner_sees_set_button_when_no_status(self):
        self.client.force_login(self.alice)

        response = self.client.get(self.profile_url)

        self.assertContains(response, reverse("edit_status"))
        self.assertContains(response, "set_status")
        self.assertNotContains(response, "update_status")

    def test_owner_sees_update_button_when_status_exists(self):
        Profile.objects.create(user=self.alice, status="Busy")
        self.client.force_login(self.alice)

        response = self.client.get(self.profile_url)

        self.assertContains(response, "update_status")
        self.assertNotContains(response, "set_status")

    def test_button_hidden_from_anonymous_visitors(self):
        Profile.objects.create(user=self.alice, status="Busy")

        response = self.client.get(self.profile_url)

        self.assertNotContains(response, reverse("edit_status"))
        self.assertNotContains(response, "update_status")

    def test_button_hidden_from_other_logged_users(self):
        Profile.objects.create(user=self.alice, status="Busy")
        self.client.force_login(self.bob)

        response = self.client.get(self.profile_url)

        self.assertNotContains(response, "update_status")
        self.assertNotContains(response, "set_status")

    def test_profile_query_count_is_unchanged_by_status(self):
        Profile.objects.create(user=self.alice, status="Busy")
        Note.objects.create(title="A note", content="x", author=self.alice)

        # user (+profile join), COUNT, page SELECT, last-note aggregate.
        # Same 4 queries as a profile without status: the status adds none.
        with self.assertNumQueries(4):
            self.client.get(self.profile_url)


class EditStatusViewTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice")
        self.bob = make_user("bob")
        self.url = reverse("edit_status")

    def test_requires_login(self):
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('login')}?next={self.url}")

        response = self.client.post(self.url, {"status": "hacked"})
        self.assertRedirects(response, f"{reverse('login')}?next={self.url}")
        self.assertEqual(Profile.objects.count(), 0)

    def test_get_renders_empty_form_without_default(self):
        self.client.force_login(self.alice)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"].initial["status"], "")
        self.assertIs(response.context["has_status"], False)
        self.assertContains(response, "set_status")

    def test_get_prefills_current_status(self):
        Profile.objects.create(user=self.alice, status="Busy")
        self.client.force_login(self.alice)

        response = self.client.get(self.url)

        self.assertEqual(response.context["form"].initial["status"], "Busy")
        self.assertContains(response, "update_status")

    def test_create_status_redirects_to_own_profile(self):
        self.client.force_login(self.alice)

        response = self.client.post(self.url, {"status": "Hello world"})

        self.assertRedirects(response, reverse("profile", args=["alice"]))
        self.assertEqual(Profile.objects.get(user=self.alice).status, "Hello world")

    def test_update_status_keeps_a_single_row(self):
        self.client.force_login(self.alice)
        self.client.post(self.url, {"status": "First"})
        self.client.post(self.url, {"status": "Second"})

        self.assertEqual(Profile.objects.filter(user=self.alice).count(), 1)
        self.assertEqual(Profile.objects.get(user=self.alice).status, "Second")

    def test_empty_status_removes_it(self):
        Profile.objects.create(user=self.alice, status="Busy")
        self.client.force_login(self.alice)

        response = self.client.post(self.url, {"status": ""})

        self.assertRedirects(response, reverse("profile", args=["alice"]))
        self.assertFalse(Profile.objects.filter(user=self.alice).exists())

    def test_blank_spaces_only_removes_it(self):
        Profile.objects.create(user=self.alice, status="Busy")
        self.client.force_login(self.alice)

        self.client.post(self.url, {"status": "   \t  "})

        self.assertFalse(Profile.objects.filter(user=self.alice).exists())

    def test_empty_status_without_existing_row_is_noop(self):
        self.client.force_login(self.alice)

        response = self.client.post(self.url, {"status": ""})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Profile.objects.count(), 0)

    def test_whitespace_is_normalized_to_a_single_line(self):
        self.client.force_login(self.alice)

        self.client.post(self.url, {"status": "  one \n two\t three  "})

        self.assertEqual(Profile.objects.get(user=self.alice).status, "one two three")

    def test_max_length_is_accepted(self):
        self.client.force_login(self.alice)

        self.client.post(self.url, {"status": "a" * STATUS_MAX_LENGTH})

        self.assertEqual(
            len(Profile.objects.get(user=self.alice).status), STATUS_MAX_LENGTH
        )

    def test_too_long_status_is_rejected_and_keeps_previous(self):
        Profile.objects.create(user=self.alice, status="Previous")
        self.client.force_login(self.alice)

        response = self.client.post(self.url, {"status": "a" * (STATUS_MAX_LENGTH + 1)})

        self.assertEqual(response.status_code, 200)
        self.assertIn("status", response.context["form"].errors)
        self.assertEqual(Profile.objects.get(user=self.alice).status, "Previous")

    def test_cannot_change_another_users_status(self):
        Profile.objects.create(user=self.bob, status="Bob original")
        self.client.force_login(self.alice)

        # Extra fields (user, user_id, username) must be ignored.
        self.client.post(
            self.url,
            {
                "status": "Alice text",
                "user": self.bob.pk,
                "user_id": self.bob.pk,
                "username": "bob",
            },
        )

        self.assertEqual(Profile.objects.get(user=self.bob).status, "Bob original")
        self.assertEqual(Profile.objects.get(user=self.alice).status, "Alice text")

    def test_removing_status_does_not_touch_other_users(self):
        Profile.objects.create(user=self.bob, status="Bob stays")
        self.client.force_login(self.alice)

        self.client.post(self.url, {"status": ""})

        self.assertEqual(Profile.objects.get(user=self.bob).status, "Bob stays")

    def test_put_and_delete_not_allowed(self):
        self.client.force_login(self.alice)

        self.assertEqual(self.client.put(self.url).status_code, 405)
        self.assertEqual(self.client.delete(self.url).status_code, 405)

    def test_header_link_for_special_username_redirects_correctly(self):
        user = make_user("john.doe")
        self.client.force_login(user)

        response = self.client.post(self.url, {"status": "Hi"})

        self.assertRedirects(response, reverse("profile", args=["john.doe"]))
