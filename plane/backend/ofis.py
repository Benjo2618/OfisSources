# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import base64
import hashlib
import hmac
import html
import json
import logging
import os
import re
import time
import uuid
from urllib.parse import urlparse

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.http import HttpResponse, HttpResponseRedirect
from django.middleware.csrf import get_token
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_protect

from plane.authentication.utils.login import user_login
from plane.bgtasks.workspace_seed_task import workspace_seed
from plane.db.models import Profile, User, Workspace, WorkspaceMember
from plane.utils.host import base_host
from plane.utils.path_validator import validate_next_path

logger = logging.getLogger("plane.authentication")

TOKEN_MAX_AGE_S = 120
CLOCK_SKEW_S = 60
SPACE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
EMAIL = re.compile(r"^[!-;=?A-~]{1,64}@[!-;=?A-~]{1,189}$")
JTI = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
ROLES = {"owner": 20, "admin": 20, "member": 15}
HANDOFF_LABEL = "ofis-projets-v1"
SPACE_KEY_LABEL = "ofis-projets-space-v1"
SLUG_LABEL = "ofis-projets-slug-v1"
TOKEN_MAX_CHARS = 4096


def handoff_master():
    """Null when Projets is not opened from Ofis. A present but short value fails closed."""
    master = os.environ.get("OFIS_HANDOFF_MASTER")
    if master is None:
        return None
    master = master.strip()
    if len(master) < 32:
        logger.error("ofis handoff off: OFIS_HANDOFF_MASTER is shorter than 32 characters")
        return ""
    return master


def frame_ancestors():
    origins = []
    for value in re.split(r"[\s,]+", os.environ.get("OFIS_FRAME_ANCESTORS", "")):
        parsed = urlparse(value)
        if value and parsed.scheme == "https" and parsed.netloc and parsed.path in ("", "/") and not parsed.query:
            origins.append(f"https://{parsed.netloc}")
    return origins


def space_key(master, space_id):
    digest = hmac.new(master.encode(), f"{SPACE_KEY_LABEL}\n{space_id}".encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _b64decode(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def verify_handoff(master, token, now_s):
    """Security invariant: the signature is checked with the key of the space the token names, before any field is trusted."""
    if len(token) > TOKEN_MAX_CHARS:
        return None, "malformed"
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != "v1" or not parts[1] or not parts[2]:
        return None, "malformed"
    _, payload, given = parts
    try:
        raw = json.loads(_b64decode(payload).decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        return None, "malformed"
    space = raw.get("space") if isinstance(raw, dict) else None
    space_id = space.get("id") if isinstance(space, dict) else None
    if not isinstance(space_id, str) or not SPACE_ID.match(space_id):
        return None, "malformed"
    expected = hmac.new(space_key(master, space_id).encode(), f"{HANDOFF_LABEL}\n{payload}".encode(), hashlib.sha256).digest()
    try:
        presented = _b64decode(given)
    except ValueError:
        return None, "malformed"
    if not hmac.compare_digest(presented, expected):
        return None, "bad-signature"
    allowed = {"v", "space", "email", "name", "role", "iat", "exp", "jti"}
    if set(raw) - allowed or raw.get("v") != 1 or set(space) != {"id", "name"}:
        return None, "malformed"
    name = space.get("name")
    email = raw.get("email")
    person = raw.get("name", "")
    iat, exp, jti, role = raw.get("iat"), raw.get("exp"), raw.get("jti"), raw.get("role")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
        return None, "malformed"
    if not isinstance(email, str) or len(email) > 254 or not EMAIL.match(email.strip().lower()):
        return None, "malformed"
    if not isinstance(person, str) or len(person.strip()) > 120:
        return None, "malformed"
    if role not in ROLES or not isinstance(jti, str) or not JTI.match(jti):
        return None, "malformed"
    if not all(isinstance(value, int) and not isinstance(value, bool) for value in (iat, exp)):
        return None, "malformed"
    if exp - iat > TOKEN_MAX_AGE_S:
        return None, "too-long-lived"
    if iat > now_s + CLOCK_SKEW_S:
        return None, "not-yet-valid"
    if exp < now_s - CLOCK_SKEW_S:
        return None, "expired"
    return {
        "space_id": space_id,
        "space_name": name.strip(),
        "email": email.strip().lower(),
        "name": person.strip(),
        "role": role,
        "exp": exp,
        "jti": jti,
    }, None


def workspace_slug(master, space_id):
    """Security invariant: keyed by the master, so nobody can pre-create the workspace a space will open into."""
    clean = re.sub(r"[^a-z0-9-]", "-", space_id.lower())
    tag = hmac.new(master.encode(), f"{SLUG_LABEL}\n{space_id}".encode(), hashlib.sha256).hexdigest()[:16]
    return f"ofis-{clean[:24]}-{tag}"


def space_tag(space_id):
    return base64.urlsafe_b64encode(hashlib.sha256(space_id.encode()).digest()).decode()[:12].replace("-", "0").replace("_", "0")


def account_email(space_id, email):
    """Security invariant: an account here belongs to one Ofis space, so the same address in two spaces is two accounts."""
    at = email.rindex("@")
    return f"{email[:at]}+ofis{space_tag(space_id)}{email[at:]}"


def safe_destination(value, slug):
    """Security invariant: the destination stays inside this space's workspace on this instance."""
    if not isinstance(value, str) or not value.startswith(f"/{slug}/"):
        return f"/{slug}/"
    if any(ord(char) <= 0x20 or ord(char) == 0x7F for char in value) or "\\" in value or "//" in value:
        return f"/{slug}/"
    return validate_next_path(value) or f"/{slug}/"


MESSAGES = {
    "expired": ("Ce lien a expiré. Ouvrez-le à nouveau depuis Ofis.", "This link has expired. Open it again from Ofis."),
    "not-yet-valid": (
        "Ce lien n'est pas encore valable : les horloges d'Ofis et de ce service ne sont pas d'accord.",
        "This link is not valid yet: the clocks of Ofis and this service disagree.",
    ),
    "used": ("Ce lien a déjà servi. Ouvrez-le à nouveau depuis Ofis.", "This link was already used. Open it again from Ofis."),
    "refused": ("Ce compte ne peut pas ouvrir Projets.", "This account cannot open Projects."),
    "off": ("Projets ne s'ouvre pas depuis Ofis ici.", "Projects does not open from Ofis here."),
    "busy": ("Projets est momentanément indisponible. Réessayez dans un instant.", "Projects is briefly unavailable. Try again in a moment."),
}
CHECK_FAILED = ("Ce lien n'a pas pu être vérifié. Demandez à l'administrateur de votre Ofis.", "This link could not be checked. Ask your Ofis administrator.")

STYLE = (
    "body{margin:0;min-height:100vh;display:grid;place-items:center;font:16px/1.5 system-ui,sans-serif;background:#f7f7f8;color:#1d1d1f}"
    "main{max-width:26rem;padding:2rem;text-align:center}h1{font-size:1.25rem;margin:0 0 .5rem}"
    "button{font:inherit;padding:.6rem 1.2rem;border-radius:999px;border:0;background:#1084fe;color:#fff;cursor:pointer}"
)


def page(body, status=200, frameable=False):
    document = (
        '<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Ofis Projets</title><style>{STYLE}</style></head><body><main><h1>Ofis Projets</h1>{body}</main></body></html>"
    )
    response = HttpResponse(document, status=status, content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-store"
    ancestors = " ".join(frame_ancestors()) if frameable else ""
    response["Content-Security-Policy"] = f"frame-ancestors {ancestors}" if ancestors else "frame-ancestors 'none'"
    return response


def message_page(kind, status):
    french, english = MESSAGES.get(kind, CHECK_FAILED)
    return page(f'<p>{html.escape(french)}</p><p lang="en">{html.escape(english)}</p>', status, frameable=True)


def framed_by_ofis(request):
    if request.META.get("HTTP_SEC_FETCH_DEST") != "iframe":
        return False
    referer = urlparse(request.META.get("HTTP_REFERER", ""))
    origin = f"{referer.scheme}://{referer.netloc}" if referer.scheme and referer.netloc else ""
    return origin in frame_ancestors()


def open_space(request, master, handoff, to):
    replay_key = f"ofis-handoff:{handoff['jti']}"
    try:
        fresh = cache.add(replay_key, 1, timeout=TOKEN_MAX_AGE_S + 2 * CLOCK_SKEW_S)
    except Exception:
        logger.exception("ofis handoff refused: replay cache unavailable, space=%s", handoff["space_id"])
        return message_page("busy", 503)
    if not fresh:
        logger.warning("ofis handoff refused: replayed, space=%s", handoff["space_id"])
        return message_page("used", 401)
    try:
        opened = join_space(master, handoff)
    except IntegrityError:
        cache.delete(replay_key)
        logger.warning("ofis handoff raced another first sign-in, space=%s", handoff["space_id"])
        return message_page("busy", 503)
    except Exception:
        cache.delete(replay_key)
        raise
    if isinstance(opened, HttpResponse):
        return opened
    user, workspace, slug, created = opened
    if created:
        try:
            workspace_seed.delay(workspace.id)
        except Exception:
            logger.exception("ofis handoff: workspace seed not queued, workspace=%s", workspace.id)
    user_login(request=request, user=user, is_app=True)
    return HttpResponseRedirect(base_host(request=request, is_app=True).rstrip("/") + safe_destination(to, slug))


def join_space(master, handoff):
    email = account_email(handoff["space_id"], handoff["email"])
    slug = workspace_slug(master, handoff["space_id"])
    with transaction.atomic():
        user = User.objects.select_for_update().filter(email=email).first()
        if user and (user.is_bot or (not user.is_active and user.last_logout_time is not None)):
            logger.warning("ofis handoff refused: account closed, space=%s", handoff["space_id"])
            return message_page("refused", 403)
        if not user:
            user = User(email=email, username=uuid.uuid4().hex)
            user.set_password(uuid.uuid4().hex)
            user.is_password_autoset = True
            user.is_email_verified = True
            user.first_name = handoff["name"][:255]
            user.display_name = (handoff["name"] or handoff["email"].split("@")[0])[:255]
            user.save()
        workspace = Workspace.objects.select_related("owner").filter(slug=slug).first()
        created = workspace is None
        if created:
            workspace = Workspace.objects.create(name=handoff["space_name"][:80], slug=slug, owner=user)
        elif f"+ofis{space_tag(handoff['space_id'])}@" not in (workspace.owner.email if workspace.owner else ""):
            logger.error("ofis handoff refused: workspace %s is not owned by this space", workspace.id)
            return message_page("refused", 403)
        elif workspace.name != handoff["space_name"][:80]:
            workspace.name = handoff["space_name"][:80]
            workspace.save(update_fields=["name"])
        member, _ = WorkspaceMember.objects.get_or_create(
            workspace=workspace, member=user, defaults={"role": ROLES[handoff["role"]]}
        )
        if member.role != ROLES[handoff["role"]] or not member.is_active:
            member.role = ROLES[handoff["role"]]
            member.is_active = True
            member.save(update_fields=["role", "is_active"])
        profile, _ = Profile.objects.get_or_create(user=user)
        profile.is_onboarded = True
        profile.is_tour_completed = True
        profile.onboarding_step = {key: True for key in profile.onboarding_step}
        profile.last_workspace_id = workspace.id
        profile.save()
        user.is_active = True
        user.last_login_medium = "ofis"
        user.last_login_time = timezone.now()
        user.last_active = timezone.now()
        user.save()
    return user, workspace, slug, created


@method_decorator(csrf_protect, name="dispatch")
class OfisHandoffEndpoint(View):
    """GET /api/auth/ofis/handoff from Ofis. Security invariant: outside Ofis's own frame the person confirms the space and
    account first, by a same-origin POST from this page, so a link sent to someone else never signs them into the sender's space."""

    def get(self, request):
        master = handoff_master()
        if not master:
            return message_page("off", 404)
        token = request.GET.get("token", "")
        to = request.GET.get("to", "")
        handoff, refusal = verify_handoff(master, token, int(time.time()))
        if refusal:
            logger.warning("ofis handoff refused: %s", refusal)
            return message_page(refusal, 401)
        if framed_by_ofis(request):
            return open_space(request, master, handoff, to)
        csrf = get_token(request)
        destination = f'<input type="hidden" name="to" value="{html.escape(to)}">' if to else ""
        return page(
            f"<p>Ouvrir l'espace <strong>{html.escape(handoff['space_name'])}</strong> avec le compte "
            f"<strong>{html.escape(handoff['email'])}</strong> ?</p>"
            f'<p lang="en">Open the space {html.escape(handoff["space_name"])} as {html.escape(handoff["email"])}?</p>'
            '<form method="post" action="/api/auth/ofis/handoff">'
            f'<input type="hidden" name="csrfmiddlewaretoken" value="{html.escape(csrf)}">'
            f'<input type="hidden" name="token" value="{html.escape(token)}">{destination}'
            '<button type="submit">Ouvrir · Open</button></form>'
        )

    def post(self, request):
        master = handoff_master()
        if not master:
            return message_page("off", 404)
        handoff, refusal = verify_handoff(master, request.POST.get("token", ""), int(time.time()))
        if refusal:
            logger.warning("ofis handoff refused: %s", refusal)
            return message_page(refusal, 401)
        return open_space(request, master, handoff, request.POST.get("to", ""))
