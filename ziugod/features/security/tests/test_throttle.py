"""Failed sign-ins are limited, per address and per address and name."""

from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from core import config
from features.security.models import LoginFailure
from features.security.throttle import claim, release

# A password that exists only in the test database.
GOOD = "correct-test-password"


@mock.patch.object(config, "LOGIN_MAX_FAILURES", 3)
@mock.patch.object(config, "LOGIN_MAX_FAILURES_PER_ADDRESS", 5)
class LoginThrottleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.user = users.create_user("neo", password=GOOD)
        cls.boss = users.create_superuser("boss", password=GOOD)

    def sign_in(self, name="neo", password="wrong", url=None, **extra):
        response = self.client.post(
            url or reverse("login"), {"username": name, "password": password}, **extra
        )
        self.client.logout()
        return response

    def fail(self, times, name="neo", **extra):
        return [self.sign_in(name, **extra).status_code for _ in range(times)]

    def test_name_is_locked_after_too_many_failures(self):
        self.assertEqual(self.fail(3), [200, 200, 200])
        response = self.sign_in(password=GOOD)

        self.assertContains(response, "Too many failed sign-ins", status_code=429)
        self.assertGreater(int(response["Retry-After"]), 0)

    def test_case_of_the_name_does_not_buy_more_tries(self):
        self.fail(3)

        self.assertEqual(self.sign_in("NEO").status_code, 429)

    def test_another_address_can_still_sign_in(self):
        self.fail(3)

        response = self.sign_in(password=GOOD, REMOTE_ADDR="10.0.0.9")

        self.assertEqual(response.status_code, 302)

    def test_address_is_locked_whatever_the_name(self):
        for number in range(5):
            self.sign_in(f"guess{number}")

        self.assertEqual(self.sign_in("boss", GOOD).status_code, 429)

    def test_admin_sign_in_is_limited_too(self):
        url = reverse("admin:login")
        for _ in range(3):
            self.sign_in("boss", url=url)

        self.assertEqual(self.sign_in("boss", GOOD, url=url).status_code, 429)

    def test_success_clears_the_name_but_not_the_address(self):
        self.fail(2)
        self.assertEqual(self.sign_in(password=GOOD).status_code, 302)
        self.assertEqual(self.fail(3), [200, 200, 200])

        self.assertEqual(self.sign_in("boss", GOOD).status_code, 429)

    def test_lock_ends_after_the_waiting_time(self):
        self.fail(3)
        past = timezone.now() - timedelta(minutes=config.LOGIN_LOCK_MINUTES, seconds=1)
        LoginFailure.objects.update(last=past)

        self.assertEqual(self.sign_in(password=GOOD).status_code, 302)

    def test_forwarded_address_counts_only_behind_a_trusted_proxy(self):
        forged = [
            self.sign_in(HTTP_X_FORWARDED_FOR=f"1.1.1.{number}").status_code
            for number in range(4)
        ]
        self.assertEqual(forged, [200, 200, 200, 429])

        LoginFailure.objects.all().delete()
        with mock.patch.object(config, "TRUSTED_PROXIES", 1):
            # The proxy appends the real address; what comes before is forged.
            real = [
                self.sign_in(
                    HTTP_X_FORWARDED_FOR=f"1.1.1.{number}, 2.2.2.2"
                ).status_code
                for number in range(4)
            ]
            other = self.sign_in(password=GOOD, HTTP_X_FORWARDED_FOR="3.3.3.3")

        self.assertEqual(real, [200, 200, 200, 429])
        self.assertEqual(other.status_code, 302)

    def test_other_spellings_of_a_name_count_as_the_name(self):
        # Full-width letters: Django signs these in as "neo".
        wide = "\uff4e\uff45\uff4f"
        self.assertEqual(self.fail(2) + self.fail(1, name=wide), [200] * 3)

        self.assertEqual(self.sign_in(password=GOOD).status_code, 429)
        self.assertEqual(self.sign_in(wide, GOOD).status_code, 429)

    def test_ipv6_addresses_of_one_network_share_a_count(self):
        codes = [
            self.sign_in(REMOTE_ADDR=f"2001:db8:1:2::{number}").status_code
            for number in range(4)
        ]

        self.assertEqual(codes, [200, 200, 200, 429])
        other = self.sign_in(password=GOOD, REMOTE_ADDR="2001:db8:1:3::1")
        self.assertEqual(other.status_code, 302)

    def test_tries_not_yet_decided_count_too(self):
        # As many requests at once: each asks before any password is checked.
        requests = [RequestFactory().post("/") for _ in range(5)]

        waits = [claim(request, "neo") for request in requests]

        self.assertEqual([bool(wait) for wait in waits], [False] * 3 + [True] * 2)
        for request in requests[:3]:
            release(request)
        self.assertEqual(claim(RequestFactory().post("/"), "neo"), 0)

    def test_a_failed_sign_in_counts_once(self):
        self.fail(1)

        self.assertEqual(
            list(LoginFailure.objects.values_list("count", flat=True)), [1, 1]
        )

    def test_a_good_sign_in_costs_the_address_nothing(self):
        for _ in range(8):
            self.assertEqual(self.sign_in(password=GOOD).status_code, 302)

    def test_a_request_that_checks_no_password_is_not_counted(self):
        for _ in range(8):
            self.assertEqual(self.sign_in(password="").status_code, 200)

        self.assertEqual(self.sign_in(password=GOOD).status_code, 302)

    def test_a_refused_try_leaves_nothing_behind(self):
        for number in range(5):
            self.sign_in(f"guess{number}")
        rows = LoginFailure.objects.count()

        self.sign_in("someone-else")

        self.assertEqual(LoginFailure.objects.count(), rows)

    def test_can_be_turned_off(self):
        with mock.patch.object(config, "LOGIN_THROTTLE_ENABLED", False):
            self.assertEqual(self.fail(8), [200] * 8)

        self.assertFalse(LoginFailure.objects.exists())

    def test_reading_pages_costs_no_extra_query(self):
        # With no notes: the count alone, as without the limits.
        with self.assertNumQueries(1):
            self.client.get(reverse("index"))
