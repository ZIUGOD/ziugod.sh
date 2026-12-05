from django.test import TestCase
from django.utils.html import escape

from core import config


class HeaderAvatarTests(TestCase):
    def test_header_uses_configured_avatar_and_links_home(self):
        response = self.client.get("/")

        # The "&" in the URL is correctly escaped as "&" inside the attribute.
        self.assertContains(response, f'src="{escape(config.SITE_AVATAR_URL)}"')
        self.assertContains(response, 'href="/"')

    def test_login_page_keeps_the_site_values(self):
        response = self.client.get("/accounts/login/")

        self.assertContains(response, f'src="{escape(config.SITE_AVATAR_URL)}"')
        self.assertContains(response, f"guest@{config.SITE_HOSTNAME}")
        self.assertContains(response, f"<title>{escape(config.SITE_NAME)}")

    def test_default_avatar_is_the_github_one(self):
        self.assertIn(
            "avatars.githubusercontent.com/u/34385377", config.SITE_AVATAR_URL
        )

    def test_avatar_is_served_over_https(self):
        self.assertTrue(config.SITE_AVATAR_URL.startswith("https://"))
