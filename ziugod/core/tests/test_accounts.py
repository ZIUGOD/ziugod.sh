"""The account pages the site has, and the ones it must not have."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class AccountPageTests(TestCase):
    def test_there_is_no_password_reset_by_e_mail(self):
        get_user_model().objects.create_user("neo", email="neo@example.com")

        for path in (
            "/accounts/password_reset/",
            "/accounts/password_reset/done/",
            "/accounts/reset/MQ/set-password/",
            "/accounts/reset/done/",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)
                response = self.client.post(path, {"email": "neo@example.com"})
                self.assertEqual(response.status_code, 404)

    def test_the_pages_in_use_are_still_there(self):
        self.client.force_login(get_user_model().objects.create_user("neo"))

        for name in ("password_change", "password_change_done"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 200)
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))
