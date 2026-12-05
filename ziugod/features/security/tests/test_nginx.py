"""The nginx template and the compose file that fills it stay in step."""

import re

from django.conf import settings
from django.test import SimpleTestCase

DEPLOY = settings.BASE_DIR.parent / "deploy"


class NginxFilesTests(SimpleTestCase):
    def setUp(self):
        self.template = (DEPLOY / "nginx/ziugod.conf.template").read_text("utf-8")
        self.compose = (DEPLOY / "docker-compose.yml").read_text("utf-8")

    def test_every_value_of_the_template_has_a_default(self):
        used = set(re.findall(r"\$\{(\w+)\}", self.template))
        given = set(re.findall(r"^      (\w+):", self.compose, re.M))

        self.assertTrue(used)
        self.assertLessEqual(used, given)

    def test_braces_are_balanced(self):
        code = re.sub(r"#.*|\$\{\w+\}", "", self.template)

        self.assertEqual(code.count("{"), code.count("}"))

    def test_app_behind_nginx_trusts_one_proxy(self):
        self.assertIn('TRUSTED_PROXIES: "1"', self.compose)
