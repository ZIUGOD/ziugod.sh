"""Encrypted private notes: nobody but the author, with their password or
recovery code, gets the text back."""

import json
import re
from unittest import mock

from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.db import connection
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from core import config
from features.notes.models import Note, PlaintextRefused, Tag
from features.security.models import LoginFailure
from features.vault import crypto
from features.vault.keys import COOKIE
from features.vault.models import AssignedPassword, Vault

# Passwords that exist only in these tests.
OWN = "Vq7#mLz2!tRw9@pXe4&kBn6Wx3?Jm8!Ts5&Hd2^"
NEW = "Hd3$qWm8^sYc5*jFa1%gUt0Wx3?Jm8!Ts5&Hd2^"
BY_ADMIN = "Pn6!zXe2@Kv9#rTb4$Qs8&dLWx3?Jm8!Ts5&Hd2^"

SECRET_TITLE = "Orchid heist"
SECRET_TEXT = "the key is under the walrus #contraband"
FRAGMENTS = ("Orchid", "walrus", "contraband")


class CheapKeys:
    """scrypt at a toy cost: the tests check behaviour, not strength."""

    def setUp(self):
        super().setUp()
        for name, value in (("NOTES_KDF_LOG2_N", 10), ("NOTES_KDF_P", 1)):
            patcher = mock.patch.object(config, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)


class CryptoTests(CheapKeys, SimpleTestCase):
    def test_a_lock_opens_only_with_its_secret_and_context(self):
        key = crypto.new_key()
        lock = crypto.make_lock("secret", key, "mine")

        self.assertEqual(crypto.open_lock("secret", lock, "mine"), key)
        self.assertIsNone(crypto.open_lock("Secret", lock, "mine"))
        self.assertIsNone(crypto.open_lock("secret", lock, "yours"))
        self.assertNotIn(key, lock)

    def test_altered_or_moved_ciphertext_is_refused(self):
        key = crypto.new_key()
        blob = crypto.encrypt(key, b"text", "here")
        altered = blob[:-1] + bytes([blob[-1] ^ 1])

        self.assertEqual(crypto.decrypt(key, blob, "here"), b"text")
        for args in ((key, altered, "here"), (key, blob, "there"), (key, b"", "here")):
            with self.assertRaises(crypto.Unreadable):
                crypto.decrypt(*args)

    def test_the_same_text_never_encrypts_alike(self):
        key = crypto.new_key()
        self.assertNotEqual(
            crypto.encrypt(key, b"text", "c"), crypto.encrypt(key, b"text", "c")
        )

    def test_recovery_codes_forgive_how_they_are_typed(self):
        code = crypto.new_recovery_code()

        self.assertRegex(code, r"^([A-Z2-7]{4}-){7}[A-Z2-7]{4}$")
        self.assertEqual(
            crypto.normalize_code(f" {code.lower().replace('-', ' ')} "),
            code.replace("-", ""),
        )
        self.assertEqual(crypto.normalize_code("0-1-8"), "OIB")


class VaultCase(CheapKeys, TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.owner = users.create_user("owner", password=OWN)
        cls.other = users.create_user("other", password=OWN)
        cls.admin = users.create_superuser("boss", password=OWN)

    def sign_in(self, name="owner", password=OWN):
        return self.client.post(
            reverse("login"), {"username": name, "password": password}
        )

    def set_up_vault(self, name="owner", password=OWN) -> str:
        self.sign_in(name, password)
        response = self.client.post(reverse("vault_setup"), {"password": password})
        return response.context["code"]

    def write(self, title=SECRET_TITLE, content=SECRET_TEXT, private=True):
        data = {"title": title, "content": content}
        if private:
            data["is_private"] = "on"
        return self.client.post(reverse("create_note"), data)

    def url(self, name, note):
        return reverse(name, args=[note.pk])

    def assert_not_in_database(self, *fragments):
        with connection.cursor() as cursor:
            for table in connection.introspection.table_names(cursor):
                cursor.execute(f'SELECT * FROM "{table}"')
                stored = repr(cursor.fetchall())
                for fragment in fragments:
                    self.assertNotIn(fragment, stored, table)


class EncryptedNoteTests(VaultCase):
    def test_nothing_readable_reaches_the_database(self):
        self.set_up_vault()
        self.write()
        note = Note.objects.get()

        self.assertTrue(note.sealed)
        self.assertEqual((note.title, note.content), ("", ""))
        self.assertFalse(Tag.objects.exists())
        self.assert_not_in_database(*FRAGMENTS)

    def test_the_owner_reads_lists_edits_and_deletes_it(self):
        self.set_up_vault()
        self.write()
        note = Note.objects.get()

        read = self.client.get(self.url("read_note", note))
        self.assertContains(read, "walrus")
        self.assertIn("no-store", read["Cache-Control"])
        self.assertNotRegex(read.content.decode(), r"<title>[^<]*Orchid")
        listing = self.client.get(reverse("index"))
        self.assertContains(listing, SECRET_TITLE)
        self.assertIn("no-store", listing["Cache-Control"])
        self.assertContains(self.client.get(self.url("update_note", note)), "walrus")
        self.assertContains(
            self.client.get(self.url("delete_note", note)), SECRET_TITLE
        )

        self.client.post(
            self.url("update_note", note),
            {"title": SECRET_TITLE, "content": "moved the walrus", "is_private": "on"},
        )
        self.assertContains(self.client.get(self.url("read_note", note)), "moved")
        self.assert_not_in_database(*FRAGMENTS)

    def test_publishing_and_hiding_again(self):
        self.set_up_vault()
        self.write()
        note = Note.objects.get()

        self.client.post(
            self.url("update_note", note),
            {"title": SECRET_TITLE, "content": SECRET_TEXT},
        )
        note.refresh_from_db()
        self.assertEqual(
            (note.sealed, note.title, note.content), (False, SECRET_TITLE, SECRET_TEXT)
        )
        self.assertEqual([tag.name for tag in note.tags.all()], ["contraband"])

        self.client.post(
            self.url("update_note", note),
            {"title": SECRET_TITLE, "content": SECRET_TEXT, "is_private": "on"},
        )
        self.assertFalse(Tag.objects.exists())
        self.assert_not_in_database(*FRAGMENTS)

    def test_the_author_filters_encrypted_notes_by_tag_while_unlocked(self):
        self.set_up_vault()
        self.write()
        self.write(title="Open", content="#contraband in public", private=False)
        address = reverse("tag", args=["contraband"])

        response = self.client.get(address)
        self.assertContains(response, SECRET_TITLE)
        self.assertContains(response, "Open")
        self.assertIn("no-store", response["Cache-Control"])
        cloud = self.client.get(reverse("index"))
        self.assertEqual(cloud.context["tags"], [{"name": "contraband", "total": 2}])
        self.assertIn("no-store", cloud["Cache-Control"])
        # Reading the tags stores nothing about them.
        self.assertEqual(Tag.objects.get().notes.count(), 1)

        self.client.post(reverse("vault_lock"))
        response = self.client.get(address)
        self.assertNotContains(response, SECRET_TITLE)
        self.assertContains(response, "are not searched")
        self.assertEqual(
            self.client.get(reverse("index")).context["tags"],
            [{"name": "contraband", "total": 1}],
        )

    def test_nobody_else_finds_an_encrypted_note_by_its_tag(self):
        self.set_up_vault()
        self.write()
        self.client.logout()
        for name in ("other", "boss"):
            with self.subTest(name=name):
                self.sign_in(name)

                response = self.client.get(reverse("tag", args=["contraband"]))

                self.assertEqual(list(response.context["notes"]), [])
                self.assertNotContains(response, "are not searched")
                self.assertEqual(self.client.get(reverse("index")).context["tags"], [])
                self.client.logout()

    def test_titles_stay_unique_among_the_authors_encrypted_notes(self):
        self.set_up_vault()
        self.write()

        for private in (True, False):
            with self.subTest(private=private):
                self.assertContains(self.write(private=private), "already exists")
        self.assertEqual(Note.objects.count(), 1)
        self.write(title="Another")
        self.assertEqual(Note.objects.count(), 2)

    def test_a_private_note_needs_a_vault(self):
        self.sign_in()
        response = self.write()

        self.assertContains(response, reverse("vault_setup"))
        self.assertContains(response, "walrus")  # what was written stays
        self.assertFalse(Note.objects.exists())

    def test_plain_text_cannot_be_saved_by_mistake(self):
        self.set_up_vault()
        with self.assertRaises(PlaintextRefused):
            Note.objects.create(
                title="oops", content="x", author=self.owner, is_private=True
            )
        self.write()
        note = Note.objects.get()
        note.title = "oops"
        for private in (True, False):
            note.is_private = private
            with self.assertRaises(PlaintextRefused):
                note.save()

    def test_nobody_else_gets_it(self):
        self.set_up_vault()
        self.write()
        note = Note.objects.get()

        for name in ("other", "boss"):
            self.client.logout()
            self.sign_in(name)
            self.assertEqual(
                self.client.get(self.url("read_note", note)).status_code, 404
            )
            self.assertNotContains(self.client.get(reverse("index")), "Orchid")
        self.assertNotContains(
            self.client.get(reverse("admin:notes_note_changelist")), "Orchid"
        )


class UnlockTests(VaultCase):
    def setUp(self):
        super().setUp()
        self.code = self.set_up_vault()
        self.write()
        self.note = Note.objects.get()
        self.client.logout()

    def assert_locked(self):
        response = self.client.get(self.url("read_note", self.note))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("vault_unlock")))

    def assert_readable(self):
        self.assertContains(self.client.get(self.url("read_note", self.note)), "walrus")

    def test_signing_in_is_enough(self):
        self.sign_in()
        cookie = self.client.cookies[COOKIE]

        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assert_readable()

    def test_without_the_cookie_it_stays_locked(self):
        self.client.force_login(self.owner)
        self.client.cookies.pop(COOKIE, None)

        self.assert_locked()
        listing = self.client.get(reverse("index"))
        self.assertContains(listing, "[encrypted]")
        self.assertNotContains(listing, "Orchid")
        edit = self.client.get(self.url("update_note", self.note))
        self.assertTrue(edit.url.startswith(reverse("vault_unlock")))
        self.assertNotContains(
            self.client.get(self.url("delete_note", self.note)), "Orchid"
        )

    def test_unlocking_returns_to_the_note(self):
        self.client.force_login(self.owner)
        self.client.cookies.pop(COOKIE, None)
        target = self.url("read_note", self.note)

        response = self.client.post(
            reverse("vault_unlock"), {"password": OWN, "next": target}
        )

        self.assertRedirects(response, target)
        self.assert_readable()

    def test_next_never_leaves_the_site(self):
        self.client.force_login(self.owner)
        response = self.client.post(
            reverse("vault_unlock"),
            {"password": OWN, "next": "https://example.com/"},
        )

        self.assertEqual(response.url, reverse("vault"))

    def test_guesses_on_the_unlock_page_are_limited(self):
        self.client.force_login(self.owner)
        with mock.patch.object(config, "LOGIN_MAX_FAILURES", 3):
            for _ in range(3):
                self.client.post(reverse("vault_unlock"), {"password": "wrong"})
            response = self.client.post(reverse("vault_unlock"), {"password": OWN})

        self.assertContains(response, "Too many failed attempts")
        self.assertNotIn(COOKIE, response.cookies)
        self.assertTrue(LoginFailure.objects.exists())

    def test_logging_out_takes_the_key_away_and_kills_the_cookie(self):
        self.sign_in()
        stolen = self.client.cookies[COOKIE].value

        response = self.client.post(reverse("logout"))
        self.assertEqual(response.cookies[COOKIE].value, "")

        self.client.force_login(self.owner)
        self.client.cookies[COOKIE] = stolen
        self.assert_locked()

    def test_a_cookie_serves_only_its_own_user(self):
        self.sign_in()
        stolen = self.client.cookies[COOKIE].value
        self.client.logout()

        self.client.force_login(self.other)
        self.client.cookies[COOKIE] = stolen

        self.assertEqual(
            self.client.get(self.url("read_note", self.note)).status_code, 404
        )

    def test_changing_the_password_keeps_the_notes(self):
        self.sign_in()
        response = self.client.post(
            reverse("password_change"),
            {"old_password": OWN, "new_password1": NEW, "new_password2": NEW},
        )
        self.assertRedirects(response, reverse("password_change_done"))
        self.assert_readable()

        self.client.logout()
        self.sign_in(password=NEW)
        self.assert_readable()

    def reset_by_admin(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse("admin:auth_user_password_change", args=[self.owner.pk]),
            {"password1": BY_ADMIN, "password2": BY_ADMIN, "usable_password": "true"},
        )
        self.client.logout()

    def test_a_password_reset_by_the_admin_opens_nothing(self):
        self.reset_by_admin()
        self.assertTrue(AssignedPassword.objects.filter(user=self.owner).exists())

        response = self.sign_in(password=BY_ADMIN)

        self.assertTrue(response.url.startswith(reverse("vault_recover")))
        self.assert_locked()
        again = self.client.post(reverse("vault_unlock"), {"password": BY_ADMIN})
        self.assertTrue(again.url.startswith(reverse("vault_recover")))

    def test_the_recovery_code_brings_the_notes_back(self):
        self.reset_by_admin()
        self.sign_in(password=BY_ADMIN)
        data = {
            "password": BY_ADMIN,
            "recovery_code": self.code.lower(),
            "new_password1": NEW,
            "new_password2": NEW,
        }

        response = self.client.post(reverse("vault_recover"), data)

        fresh = response.context["code"]
        self.assertNotEqual(fresh, self.code)
        self.assert_readable()
        self.assertFalse(AssignedPassword.objects.exists())
        vault = Vault.objects.get()
        self.assertIsNone(vault.open_with_code(self.code))
        self.assertIsNotNone(vault.open_with_code(fresh))
        self.assertIsNone(vault.open_with_password(BY_ADMIN))
        self.client.logout()
        self.sign_in(password=NEW)
        self.assert_readable()

    def test_a_wrong_recovery_code_changes_nothing(self):
        self.reset_by_admin()
        self.sign_in(password=BY_ADMIN)
        response = self.client.post(
            reverse("vault_recover"),
            {
                "password": BY_ADMIN,
                "recovery_code": crypto.new_recovery_code(),
                "new_password1": NEW,
                "new_password2": NEW,
            },
        )

        self.assertContains(response, "does not open your vault")
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.check_password(BY_ADMIN))
        self.assertTrue(LoginFailure.objects.exists())

    def test_a_new_recovery_code_replaces_the_old_one(self):
        self.sign_in()
        response = self.client.post(reverse("vault_new_code"), {"password": OWN})

        vault = Vault.objects.get()
        self.assertIsNone(vault.open_with_code(self.code))
        self.assertIsNotNone(vault.open_with_code(response.context["code"]))

    def test_locking_by_hand(self):
        self.sign_in()
        self.client.post(reverse("vault_lock"))
        self.assert_locked()


class SetupTests(VaultCase):
    def test_the_recovery_code_is_shown_once_and_not_stored(self):
        code = self.set_up_vault()

        self.assertEqual(Vault.objects.count(), 1)
        self.assert_not_in_database(code, code.replace("-", ""), OWN)
        self.assertRedirects(self.client.get(reverse("vault_setup")), reverse("vault"))

    def test_a_vault_made_by_a_simultaneous_request_is_not_an_error(self):
        self.set_up_vault()
        first = bytes(Vault.objects.get().password_lock)

        # As the second of two requests sees it: no vault when it looked.
        with mock.patch("features.vault.views._vault_of", return_value=None):
            response = self.client.post(reverse("vault_setup"), {"password": OWN})

        self.assertRedirects(response, reverse("vault"), fetch_redirect_response=False)
        self.assertEqual(bytes(Vault.objects.get().password_lock), first)

    def test_a_weak_password_cannot_protect_a_vault(self):
        get_user_model().objects.create_user("weak", password="short")
        self.sign_in("weak", "short")

        response = self.client.post(reverse("vault_setup"), {"password": "short"})

        self.assertContains(response, "weaker than the site now asks")
        self.assertFalse(Vault.objects.exists())

    def test_a_password_chosen_by_the_admin_cannot_protect_a_vault(self):
        self.client.force_login(self.admin)
        self.client.post(
            reverse("admin:auth_user_add"),
            {
                "username": "newcomer",
                "usable_password": "true",
                "password1": BY_ADMIN,
                "password2": BY_ADMIN,
            },
        )
        self.client.logout()
        self.sign_in("newcomer", BY_ADMIN)

        response = self.client.post(reverse("vault_setup"), {"password": BY_ADMIN})
        self.assertContains(response, "Somebody else chose")
        self.assertFalse(Vault.objects.exists())

        self.client.post(
            reverse("password_change"),
            {"old_password": BY_ADMIN, "new_password1": NEW, "new_password2": NEW},
        )
        self.client.post(reverse("vault_setup"), {"password": NEW})
        self.assertTrue(Vault.objects.filter(user__username="newcomer").exists())

    def test_older_private_notes_are_encrypted(self):
        note = Note.objects.create(
            title=SECRET_TITLE, content=SECRET_TEXT, author=self.owner, is_private=True
        )
        LogEntry.objects.create(
            user=self.owner,
            content_type=ContentType.objects.get_for_model(Note),
            object_id=str(note.pk),
            object_repr=SECRET_TITLE,
            action_flag=CHANGE,
        )
        written = Note.objects.get().updated_at

        response = self.sign_in()
        self.assertTrue(response.url.startswith(reverse("vault_setup")))
        self.client.post(reverse("vault_setup"), {"password": OWN})

        note.refresh_from_db()
        self.assertTrue(note.sealed)
        self.assertEqual(note.updated_at, written)
        self.assert_not_in_database(*FRAGMENTS)
        self.assertContains(self.client.get(self.url("read_note", note)), "walrus")

    def test_deleting_a_user_in_the_admin_shows_no_private_title(self):
        Note.objects.create(
            title=SECRET_TITLE, content=SECRET_TEXT, author=self.owner, is_private=True
        )
        self.client.force_login(self.admin)

        response = self.client.get(
            reverse("admin:auth_user_delete", args=[self.owner.pk])
        )

        self.assertContains(response, "private note #")
        self.assertNotContains(response, "Orchid")


class PasswordPagesTests(VaultCase):
    def rules(self, response, field):
        tag = re.search(
            rf'<input[^>]*name="{field}"[^>]*>', response.content.decode()
        ).group()
        value = re.search(r'data-password-rules="([^"]*)"', tag).group(1)
        return json.loads(value.replace("&quot;", '"'))

    def test_every_place_a_password_is_created_lists_the_requirements(self):
        self.client.force_login(self.admin)
        pages = (
            (reverse("password_change"), "new_password1", "id_new_password2"),
            (reverse("admin:auth_user_add"), "password1", "id_password2"),
            (
                reverse("admin:auth_user_password_change", args=[self.owner.pk]),
                "password1",
                "id_password2",
            ),
        )
        for page, field, confirm in pages:
            with self.subTest(page=page):
                response = self.client.get(page)
                self.assertContains(response, "core/js/password.js")
                rules = self.rules(response, field)
                self.assertEqual(rules["minLength"], config.PASSWORD_MIN_LENGTH)
                self.assertEqual(rules["confirm"], confirm)

    def test_ones_own_password_always_goes_through_the_site(self):
        self.client.force_login(self.admin)
        for page in (
            "/admin/password_change/",
            reverse("admin:auth_user_password_change", args=[self.admin.pk]),
        ):
            with self.subTest(page=page):
                self.assertRedirects(self.client.get(page), reverse("password_change"))

    def test_changing_a_password_without_a_vault(self):
        self.sign_in()
        response = self.client.post(
            reverse("password_change"),
            {"old_password": OWN, "new_password1": NEW, "new_password2": NEW},
        )

        self.assertRedirects(response, reverse("password_change_done"))
        self.assertFalse(Vault.objects.exists())
