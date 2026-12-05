"""The Content-Security-Policy sent with every page.

It tells the browser what a page may load and run, so that text injected into a
page cannot run as a script. Django adds the header (SECURE_CSP in settings);
static files served by WhiteNoise do not need it.

- Scripts come only from this site: no inline script, no eval, no other origin.
- Style sheets: this site, the one Bootstrap file in templates/base.html, the
  <style> elements the editor creates (marked with the request's nonce) and the
  one inside templates/500.html (allowed by its hash).
- ``style="..."`` attributes are allowed: tables and math are rendered with them.
- Nothing may frame the site, and forms only send to it.
"""

import base64
import hashlib
import re
from pathlib import Path
from urllib.parse import urlsplit

from django.utils.csp import CSP

BOOTSTRAP_CSS = (
    "https://cdn.jsdelivr.net/npm/bootstrap@5.3.9/dist/css/bootstrap.min.css"
)


def style_hashes(template: Path) -> list[str]:
    """CSP sources allowing the <style> elements written in a static template."""
    text = template.read_text(encoding="utf-8")
    return [
        f"'sha256-{base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()}'"
        for body in re.findall(r"<style>(.*?)</style>", text, re.DOTALL)
    ]


def _origin(url: str) -> list[str]:
    parts = urlsplit(url)
    return [f"{parts.scheme}://{parts.netloc}"] if parts.netloc else []


def policy(*, templates: Path, note_images: bool, avatar_url: str) -> dict:
    # Pictures in notes may live anywhere; without them only the avatar does.
    # data: is for the small drawings inside Bootstrap's and Temml's style sheets.
    images = ["https:", "http:"] if note_images else _origin(avatar_url)
    return {
        "default-src": [CSP.NONE],
        "script-src": [CSP.SELF],
        "style-src": [
            CSP.SELF,
            BOOTSTRAP_CSS,
            CSP.NONCE,
            *style_hashes(templates / "500.html"),
        ],
        "style-src-attr": [CSP.UNSAFE_INLINE],
        "img-src": [CSP.SELF, "data:", *images],
        "font-src": [CSP.SELF],
        "manifest-src": [CSP.SELF],
        "form-action": [CSP.SELF],
        "base-uri": [CSP.NONE],
        "frame-ancestors": [CSP.NONE],
    }
