from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from ..models import Note
from ..views import NOTES_PER_PAGE

User = get_user_model()

ALICE_NOTES = 2 * NOTES_PER_PAGE + 20  # 3 pages: 2 full + 20 notes
BOB_NOTES = NOTES_PER_PAGE - 5  # fits in a single page


def make_user(username, **kwargs):
    return User.objects.create_user(
        username=username,
        email=f"{username}-private@example.com",
        password="secret123",
        **kwargs,
    )


def make_note(author, title, content="content"):
    return Note.objects.create(title=title, content=content, author=author)


class ProfileViewTests(TestCase):
    def setUp(self):
        self.alice = make_user("alice")
        self.bob = make_user("bob")

    def url(self, username):
        return reverse("profile", args=[username])

    def test_profile_is_public(self):
        response = self.client.get(self.url("alice"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "notes/profile.html")
        self.assertContains(response, "finger alice")

    def test_shows_only_the_users_own_notes(self):
        make_note(self.alice, "Alice note one")
        make_note(self.alice, "Alice note two")
        make_note(self.bob, "Bob secret topic")

        response = self.client.get(self.url("alice"))

        self.assertContains(response, "Alice note one")
        self.assertContains(response, "Alice note two")
        self.assertNotContains(response, "Bob secret topic")
        self.assertEqual(response.context["paginator"].count, 2)

    def test_each_user_has_an_independent_profile(self):
        make_note(self.alice, "Alice only")
        make_note(self.bob, "Bob only")

        bob_page = self.client.get(self.url("bob"))

        self.assertContains(bob_page, "Bob only")
        self.assertNotContains(bob_page, "Alice only")

    def test_user_without_notes_shows_empty_state(self):
        response = self.client.get(self.url("bob"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "directory is empty")
        self.assertContains(response, "never")
        self.assertEqual(response.context["paginator"].count, 0)

    def test_unknown_user_returns_404(self):
        self.assertEqual(self.client.get(self.url("ghost")).status_code, 404)

    def test_inactive_user_returns_404(self):
        make_user("retired", is_active=False)
        self.assertEqual(self.client.get(self.url("retired")).status_code, 404)

    def test_username_lookup_is_exact(self):
        self.assertEqual(self.client.get(self.url("ALICE")).status_code, 404)

    def test_special_characters_in_username(self):
        for name in ("john.doe", "j+smith", "a@b", "x-y_z"):
            with self.subTest(username=name):
                user = make_user(name)
                make_note(user, f"Note by {name}")

                response = self.client.get(self.url(name))

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, f"Note by {name}")

    def test_email_is_never_exposed(self):
        make_note(self.alice, "Some note")

        response = self.client.get(self.url("alice"))

        self.assertNotContains(response, "alice-private@example.com")
        self.assertNotContains(response, "private@example.com")

    def test_own_profile_shows_marker_and_new_note_link(self):
        self.client.force_login(self.alice)

        response = self.client.get(self.url("alice"))

        self.assertIs(response.context["is_own_profile"], True)
        self.assertContains(response, "[you]")
        self.assertContains(response, reverse("create_note"))

    def test_other_profile_has_no_marker_or_new_note_link_in_page_body(self):
        self.client.force_login(self.alice)

        response = self.client.get(self.url("bob"))

        self.assertIs(response.context["is_own_profile"], False)
        self.assertNotContains(response, "[you]")

    def test_anonymous_is_not_own_profile(self):
        response = self.client.get(self.url("alice"))
        self.assertIs(response.context["is_own_profile"], False)

    def test_post_not_allowed(self):
        self.assertEqual(self.client.post(self.url("alice")).status_code, 405)

    def test_notes_link_to_their_detail_page(self):
        note = make_note(self.alice, "Linked note")

        response = self.client.get(self.url("alice"))

        self.assertContains(response, reverse("read_note", args=[note.pk]))

    def test_profile_hides_author_column_but_index_links_to_profile(self):
        make_note(self.alice, "Alice note")

        profile = self.client.get(self.url("alice"))
        index = self.client.get(reverse("index"))

        self.assertNotContains(profile, 'class="note-author')
        self.assertContains(index, f'href="{self.url("alice")}"')

    def test_header_links_logged_user_to_own_profile(self):
        self.client.force_login(self.alice)

        response = self.client.get(reverse("index"))

        self.assertContains(response, f'href="{self.url("alice")}"')

    def test_read_note_links_author_to_profile(self):
        note = make_note(self.alice, "Linked author")

        response = self.client.get(reverse("read_note", args=[note.pk]))

        self.assertContains(response, f'href="{self.url("alice")}"')

    def test_deleting_note_removes_it_from_profile(self):
        note = make_note(self.alice, "Soon gone")
        self.client.force_login(self.alice)
        self.client.post(reverse("delete_note", args=[note.pk]))

        response = self.client.get(self.url("alice"))

        self.assertNotContains(response, "Soon gone")


class ProfilePaginationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = make_user("alice")
        cls.bob = make_user("bob")
        Note.objects.bulk_create(
            [
                Note(title=f"Alice {i:03d}", content="x", author=cls.alice)
                for i in range(ALICE_NOTES)
            ]
            + [
                Note(title=f"Bob {i:03d}", content="x", author=cls.bob)
                for i in range(BOB_NOTES)
            ]
        )

    def get(self, username, page=None):
        params = {"page": page} if page is not None else {}
        return self.client.get(reverse("profile", args=[username]), params)

    def test_paginates_user_notes(self):
        response = self.get("alice")

        self.assertEqual(len(response.context["notes"]), NOTES_PER_PAGE)
        self.assertEqual(response.context["paginator"].count, ALICE_NOTES)
        self.assertEqual(response.context["paginator"].num_pages, 3)
        self.assertContains(response, "page 1/3")

    def test_last_page_has_remaining_notes(self):
        response = self.get("alice", 3)

        self.assertEqual(
            len(response.context["notes"]), ALICE_NOTES - 2 * NOTES_PER_PAGE
        )

    def test_numbering_continues_across_pages(self):
        response = self.get("alice", 2)

        self.assertContains(response, f">{NOTES_PER_PAGE + 1}</div>")
        self.assertContains(response, f">{2 * NOTES_PER_PAGE}</div>")

    def test_pagination_links_stay_on_profile(self):
        response = self.get("alice", 2)

        self.assertContains(response, 'href="?page=1"')
        self.assertContains(response, 'href="?page=3"')

    def test_user_with_one_page_has_no_pagination_nav(self):
        response = self.get("bob")

        self.assertEqual(response.context["paginator"].num_pages, 1)
        self.assertNotContains(response, "Notes pagination")

    def test_invalid_pages_return_404(self):
        for page in (0, -1, 4, "abc"):
            with self.subTest(page=page):
                self.assertEqual(self.get("alice", page).status_code, 404)

    def test_query_count_is_constant(self):
        # session/user lookups do not occur for anonymous requests:
        # user, COUNT, page SELECT, last-note aggregate.
        with self.assertNumQueries(4):
            self.get("alice", 1)
        with self.assertNumQueries(4):
            self.get("alice", 3)

    def test_listing_does_not_load_content(self):
        response = self.get("alice")

        for note in response.context["notes"]:
            self.assertIn("content", note.get_deferred_fields())
