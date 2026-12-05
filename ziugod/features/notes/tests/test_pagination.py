from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ..models import Note
from ..views import NOTES_PER_PAGE

TOTAL_NOTES = 10_000
TOTAL_PAGES = TOTAL_NOTES // NOTES_PER_PAGE  # 200


class LargeDatasetPaginationTests(TestCase):
    """10,000 notes, NOTES_PER_PAGE per page. Data is created once per class."""

    @classmethod
    def setUpTestData(cls):
        author = get_user_model().objects.create_user(
            username="bulk", password="secret123"
        )

        notes = [
            Note(
                title=f"Bulk note {i:05d}",
                content=("Varied content line. " * (1 + i % 40)) + f"(#{i})",
                author=author,
            )
            for i in range(TOTAL_NOTES)
        ]
        Note.objects.bulk_create(notes, batch_size=500)

        # Only 500 distinct timestamps for 10,000 notes (20 ties each), so the
        # "-pk" tie-breaker is really exercised.
        base = timezone.now()
        created = list(Note.objects.all())
        for i, note in enumerate(created):
            note.created_at = base - timedelta(minutes=i % 500)
        Note.objects.bulk_update(created, ["created_at"], batch_size=500)

    def get_page(self, number):
        return self.client.get(reverse("index"), {"page": number})

    def test_dataset_size(self):
        self.assertEqual(Note.objects.count(), TOTAL_NOTES)

    def test_first_page_is_full_and_has_global_totals(self):
        response = self.get_page(1)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["notes"]), NOTES_PER_PAGE)
        self.assertEqual(response.context["paginator"].count, TOTAL_NOTES)
        self.assertEqual(response.context["paginator"].num_pages, TOTAL_PAGES)
        self.assertContains(response, f"total {TOTAL_NOTES}")
        self.assertContains(response, f"page 1/{TOTAL_PAGES}")

    def test_default_page_is_first(self):
        response = self.client.get(reverse("index"))
        self.assertEqual(response.context["page_obj"].number, 1)

    def test_last_page_is_full(self):
        response = self.get_page(TOTAL_PAGES)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["notes"]), NOTES_PER_PAGE)
        self.assertFalse(response.context["page_obj"].has_next())

    def test_invalid_pages_return_404(self):
        for page in (0, -1, TOTAL_PAGES + 1, "abc", ""):
            with self.subTest(page=page):
                self.assertEqual(self.get_page(page).status_code, 404)

    def test_every_note_appears_exactly_once_in_order(self):
        seen = []
        for page in range(1, TOTAL_PAGES + 1):
            response = self.get_page(page)
            self.assertEqual(response.status_code, 200)
            seen.extend(
                (n.created_at, n.pk) for n in response.context["notes"].object_list
            )

        self.assertEqual(len(seen), TOTAL_NOTES)
        self.assertEqual(len({pk for _, pk in seen}), TOTAL_NOTES)  # no dup/skip
        # Globally ordered by (created_at desc, pk desc), across page borders.
        self.assertEqual(seen, sorted(seen, reverse=True))

    def test_query_count_is_constant(self):
        # Anonymous request: 1 COUNT + 1 page SELECT (author is joined).
        # The count and the page of notes: visitors get no tag cloud.
        with self.assertNumQueries(2):
            self.get_page(1)
        with self.assertNumQueries(2):
            self.get_page(TOTAL_PAGES)

    def test_listing_does_not_load_note_content(self):
        response = self.get_page(1)

        for note in response.context["notes"]:
            self.assertIn("content", note.get_deferred_fields())

    def test_index_numbering_continues_across_pages(self):
        response = self.get_page(3)
        first = 2 * NOTES_PER_PAGE + 1
        last = 3 * NOTES_PER_PAGE

        self.assertContains(response, f">{first}</div>")
        self.assertContains(response, f">{last}</div>")
        self.assertNotContains(response, f">{last + 1}</div>")

    def test_last_page_numbering_reaches_total(self):
        response = self.get_page(TOTAL_PAGES)
        self.assertContains(response, f">{TOTAL_NOTES}</div>")

    def test_pagination_links(self):
        response = self.get_page(100)

        self.assertContains(response, 'href="?page=99"')
        self.assertContains(response, 'href="?page=101"')
        self.assertContains(response, 'href="?page=1"')
        self.assertContains(response, f'href="?page={TOTAL_PAGES}"')
        # Elided range: not all 200 page links are rendered.
        self.assertNotContains(response, 'href="?page=50"')


class SeedNotesCommandTests(TestCase):
    def run_seed(self, **kwargs):
        out = StringIO()
        call_command("seed_notes", stdout=out, **kwargs)
        return out.getvalue()

    def test_refuses_to_run_without_debug(self):
        with self.assertRaises(CommandError):
            self.run_seed(count=5)
        self.assertEqual(Note.objects.count(), 0)

    @override_settings(DEBUG=True)
    def test_creates_requested_number_of_varied_notes(self):
        self.run_seed(count=120, batch_size=50)

        self.assertEqual(Note.objects.count(), 120)
        self.assertGreater(Note.objects.values("created_at").distinct().count(), 50)
        self.assertGreater(Note.objects.values("content").distinct().count(), 10)

    @override_settings(DEBUG=True)
    def test_is_repeatable_without_title_collisions(self):
        self.run_seed(count=30)
        self.run_seed(count=30)

        self.assertEqual(Note.objects.count(), 60)

    @override_settings(DEBUG=True)
    def test_clear_replaces_previous_seed(self):
        self.run_seed(count=30)
        self.run_seed(count=10, clear=True)

        self.assertEqual(Note.objects.count(), 10)
        self.assertEqual(get_user_model().objects.filter(username="seed").count(), 1)

    @override_settings(DEBUG=True)
    def test_rejects_invalid_count(self):
        with self.assertRaises(CommandError):
            self.run_seed(count=0)
