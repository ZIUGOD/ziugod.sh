"""Saves made at the same moment must not both find a title free."""

from unittest import mock

from django.db import connection
from django.test import TransactionTestCase
from django.urls import reverse

from ..forms import NoteForm
from ..models import Note
from .test_notes import make_note, make_user


class SaveTransactionTests(TransactionTestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)

    def test_a_transaction_takes_the_write_lock_as_it_starts(self):
        self.assertEqual(connection.transaction_mode, "IMMEDIATE")

    def test_the_title_is_checked_in_the_transaction_that_saves(self):
        note = make_note(self.user)
        inside = []
        check = NoteForm.clean_title

        def clean_title(form):
            inside.append(connection.in_atomic_block)
            return check(form)

        with mock.patch.object(NoteForm, "clean_title", clean_title):
            for url in (reverse("create_note"), reverse("update_note", args=[note.pk])):
                self.client.post(url, {"title": f"At {url}", "content": "x"})

        self.assertEqual(inside, [True, True])
        self.assertEqual(Note.objects.count(), 2)
