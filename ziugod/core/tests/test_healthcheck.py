from django.test import SimpleTestCase, TestCase, override_settings


class HealthCheckTests(TestCase):
    def test_ok_without_database_access(self):
        with self.assertNumQueries(0):
            response = self.client.get("/healthz/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"ok")

    def test_ok_with_host_not_in_allowed_hosts(self):
        # Load balancers probe by IP, which is never in ALLOWED_HOSTS.
        response = self.client.get("/healthz/", HTTP_HOST="10.0.12.34")

        self.assertEqual(response.status_code, 200)

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_ok_over_plain_http_when_https_redirect_is_on(self):
        response = self.client.get("/healthz/", secure=False)

        self.assertEqual(response.status_code, 200)

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_rest_of_site_still_redirects_to_https(self):
        response = self.client.get("/", secure=False)

        self.assertEqual(response.status_code, 301)

    def test_rest_of_site_still_rejects_unknown_hosts(self):
        response = self.client.get("/", HTTP_HOST="evil.example.com")

        self.assertEqual(response.status_code, 400)


class HealthCheckPathTests(SimpleTestCase):
    def test_path_comes_from_config(self):
        from core import config

        self.assertTrue(config.HEALTHCHECK_PATH.startswith("/"))
