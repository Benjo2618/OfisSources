import base64
import hashlib
import hmac
import json
import sys
import types
import unittest
from pathlib import Path

STUBS = {
    "django.core.cache": {"cache": None},
    "django.db": {"IntegrityError": type("IntegrityError", (Exception,), {}), "transaction": None},
    "django.http": {"HttpResponse": object, "HttpResponseRedirect": object},
    "django.middleware.csrf": {"get_token": None},
    "django.utils": {"timezone": None},
    "django.utils.decorators": {"method_decorator": lambda *a, **k: (lambda c: c)},
    "django.views": {"View": object},
    "django.views.decorators.csrf": {"csrf_protect": None},
    "plane.authentication.utils.login": {"user_login": None},
    "plane.bgtasks.workspace_seed_task": {"workspace_seed": None},
    "plane.db.models": {"Profile": None, "User": None, "Workspace": None, "WorkspaceMember": None},
    "plane.utils.host": {"base_host": None},
    "plane.utils.path_validator": {"validate_next_path": lambda path: path},
}
for module_name, attributes in STUBS.items():
    parts = module_name.split(".")
    for depth in range(1, len(parts) + 1):
        sys.modules.setdefault(".".join(parts[:depth]), types.ModuleType(".".join(parts[:depth])))
    for attribute, value in attributes.items():
        setattr(sys.modules[module_name], attribute, value)
sys.path.insert(0, str(Path(__file__).parent))

import ofis  # noqa: E402

MASTER = "m" * 40
IAT = 1764000000
# Signed by server/linked-tool.ts signLinkedToken("projets", "handoff", ...) for space team-acme-1, so both sides agree.
OFIS_TOKEN = (
    "v1.eyJ2IjoxLCJzcGFjZSI6eyJpZCI6InRlYW0tYWNtZS0xIiwibmFtZSI6IkFjbWUifSwiZW1haWwiOiJCZW5AQWNtZS50ZXN0IiwibmFtZSI6IkJlbiIs"
    "InJvbGUiOiJhZG1pbiIsImlhdCI6MTc2NDAwMDAwMCwiZXhwIjoxNzY0MDAwMDYwLCJqdGkiOiJhYmNkZWZnaGlqa2xtbm9wcXJzdHV2d3gifQ"
    ".TrHDif-dMPDm5p3sO_Y9hBsRtrSBgxbRAWqDbiXl2dk"
)


def sign(payload, master=MASTER):
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    key = ofis.space_key(master, payload["space"]["id"])
    mac = hmac.new(key.encode(), f"ofis-projets-v1\n{body}".encode(), hashlib.sha256).digest()
    return f"v1.{body}.{base64.urlsafe_b64encode(mac).rstrip(b'=').decode()}"


def claims(**changes):
    payload = {
        "v": 1,
        "space": {"id": "team-acme-1", "name": "Acme"},
        "email": "ben@acme.test",
        "name": "Ben",
        "role": "member",
        "iat": IAT,
        "exp": IAT + 60,
        "jti": "abcdefghijklmnopqrstuvwx",
    }
    payload.update(changes)
    return payload


class VerifyHandoff(unittest.TestCase):
    def test_accepts_a_token_signed_by_ofis(self):
        handoff, refusal = ofis.verify_handoff(MASTER, OFIS_TOKEN, IAT + 10)
        self.assertIsNone(refusal)
        self.assertEqual(handoff["email"], "ben@acme.test")
        self.assertEqual((handoff["space_id"], handoff["role"]), ("team-acme-1", "admin"))

    def test_refusals(self):
        cases = {
            "expired": (sign(claims()), IAT + 60 + ofis.CLOCK_SKEW_S + 1),
            "not-yet-valid": (sign(claims()), IAT - ofis.CLOCK_SKEW_S - 1),
            "too-long-lived": (sign(claims(exp=IAT + ofis.TOKEN_MAX_AGE_S + 1)), IAT),
            "bad-signature": (OFIS_TOKEN[:-2] + ("AA" if not OFIS_TOKEN.endswith("AA") else "BB"), IAT),
        }
        for expected, (token, now) in cases.items():
            with self.subTest(expected):
                self.assertEqual(ofis.verify_handoff(MASTER, token, now), (None, expected))

    def test_another_master_does_not_verify(self):
        self.assertEqual(ofis.verify_handoff("x" * 40, OFIS_TOKEN, IAT), (None, "bad-signature"))

    def test_malformed(self):
        for token in [
            sign(claims(extra=1)),
            sign(claims(role="guest")),
            sign(claims(email="not-an-address")),
            sign(claims(iat=True)),
            sign(claims(space={"id": "team-acme-1", "name": "Acme", "x": 1})),
            "v2.a.b",
            "v1.%%%.b",
            "v1." + "a" * ofis.TOKEN_MAX_CHARS + ".b",
            "v1." + base64.urlsafe_b64encode(b"[" * 100000).decode() + ".b",
        ]:
            with self.subTest(token[:40]):
                self.assertEqual(ofis.verify_handoff(MASTER, token, IAT), (None, "malformed"))


class Naming(unittest.TestCase):
    def test_slug_needs_the_master_and_fits_plane(self):
        slug = ofis.workspace_slug(MASTER, "team-acme-1")
        self.assertTrue(slug.startswith("ofis-team-acme-1-"))
        self.assertNotEqual(slug, ofis.workspace_slug("x" * 40, "team-acme-1"))
        self.assertLessEqual(len(ofis.workspace_slug(MASTER, "T" * 128)), 48)

    def test_one_account_per_space(self):
        first = ofis.account_email("team-acme-1", "ben@acme.test")
        self.assertRegex(first, r"^ben\+ofis[A-Za-z0-9]{12}@acme\.test$")
        self.assertNotEqual(first, ofis.account_email("team-other", "ben@acme.test"))

    def test_destination_stays_in_the_workspace(self):
        slug = ofis.workspace_slug(MASTER, "team-acme-1")
        self.assertEqual(ofis.safe_destination(f"/{slug}/projects/x/", slug), f"/{slug}/projects/x/")
        for value in ["//evil.example", "https://evil.example", "/other/", f"/{slug}//evil", f"/{slug}/\t/x", f"/{slug}\\x", None]:
            with self.subTest(value):
                self.assertEqual(ofis.safe_destination(value, slug), f"/{slug}/")


if __name__ == "__main__":
    unittest.main()
