#!/bin/sh
# Rewrites the visible text of the prebuilt Plane backend (AGPL-3.0): e-mails, their subjects and the bot's name.
set -eu
backend=$1
site=$2
logo=$site/ofis-mail-logo.png

fail() { echo "backend: $*" >&2; exit 1; }

mails=$(grep -rlw 'Plane' "$backend/templates/emails" || true)
[ -n "$mails" ] || fail "no e-mail template mentions Plane"
echo "$mails" | xargs perl -pi -e '
  s/Plane Software, Inc\./Ofis/g;
  s/\bTeam Plane\b/Ofis/g;
  s/\b([Aa]) Plane\b/$1n Ofis/g;
  s/\bPlane\b/Ofis/g'
grep -rl 'media\.docs\.plane\.so/logo/' "$backend/templates/emails" | LOGO=$logo xargs perl -pi -e \
  's{https://media\.docs\.plane\.so/logo/new-logo-(?:white|dark)\.png}{$ENV{LOGO}}g'
grep -rlE 'href="https://(forum\.plane\.so|plane\.so/|plane\.sh/|github\.com/makeplane)' "$backend/templates/emails" \
  | SITE=$site xargs perl -pi -e 's{href="https://(?:forum\.plane\.so|plane\.so/|plane\.sh/|github\.com/makeplane)[^"]*"}{href="$ENV{SITE}"}g'
! grep -rqE 'plane\.(so|sh)/|github\.com/makeplane' "$backend/templates/emails" || fail "an e-mail still links to Plane"
! grep -rqw 'Plane' "$backend/templates/emails" || fail "an e-mail template still says Plane"
! grep -rq 'media\.docs\.plane\.so' "$backend/templates/emails" || fail "an e-mail still loads the Plane logo"

code=$(find "$backend/plane/bgtasks" "$backend/plane/license" "$backend/plane/db/management" -name '*.py' \
  -exec grep -lE '(subject|message|comment|display_name|first_name|instance_name)[[:space:]]*=.*Plane|Team Plane' {} + || true)
[ -n "$code" ] || fail "no e-mail subject mentions Plane"
echo "$code" | xargs perl -pi -e '
  s/Plane Community Edition/Ofis/g; s/\b([Aa]) Plane\b/$1n Ofis/g; s/\bPlane\b/Ofis/g if /(subject|message|comment|display_name|first_name|instance_name)\s*=|Team Plane/'
install -m 0644 "$(dirname "$0")/backend/ofis.py" "$backend/plane/authentication/views/app/ofis.py"
urls="$backend/plane/urls.py"
grep -q 'path("api/", include("plane.app.urls")),' "$urls" || fail "plane/urls.py no longer has the api include"
perl -0pi -e 's{^(from django\.urls import include, path, re_path\n)}{$1from plane.authentication.views.app.ofis import OfisHandoffEndpoint\n}m;
  s{^(urlpatterns = \[\n)}{$1    path("api/auth/ofis/handoff", OfisHandoffEndpoint.as_view(), name="ofis-handoff"),\n}m' "$urls"
[ "$(grep -c 'OfisHandoffEndpoint' "$urls")" -eq 2 ] || fail "the Ofis sign-in route is not in plane/urls.py"
for symbol in "plane/authentication/utils/login.py:def user_login" "plane/bgtasks/workspace_seed_task.py:def workspace_seed" \
  "plane/utils/host.py:def base_host" "plane/utils/path_validator.py:def validate_next_path" \
  "plane/db/models/__init__.py: Profile" "plane/db/models/__init__.py: User" "plane/db/models/__init__.py: Workspace" \
  "plane/db/models/__init__.py: WorkspaceMember"; do
  grep -qw "${symbol#*:}" "$backend/${symbol%%:*}" || fail "ofis.py imports ${symbol#*:} from ${symbol%%:*}, which no longer has it"
done
python3 -m compileall -q "$backend/plane/bgtasks" "$backend/plane/license" "$backend/plane/db/management" "$backend/plane/authentication" "$urls" || fail "a renamed Python file no longer compiles"
find "$backend/plane" -name '__pycache__' -type d -prune -exec rm -rf {} +

echo "backend: $(echo "$mails" | wc -l) e-mail templates and $(echo "$code" | wc -l) Python files renamed to Ofis"
