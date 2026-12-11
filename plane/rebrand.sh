#!/bin/sh
# Plane is AGPL-3.0: this script and ofis.patch are the source of every change, published with the image.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
src=$1

fail() { echo "rebrand: $*" >&2; exit 1; }

if command -v magick >/dev/null 2>&1; then im() { magick "$@"; }; size_of() { magick identify -format '%wx%h' "$1"; }
else im() { convert "$@"; }; size_of() { identify -format '%wx%h' "$1"; }; fi

icon() {
  [ -f "$1" ] || fail "no $1"
  size=$(size_of "$1")
  im "$here/icon.png" -resize "$size" -background none -gravity center -extent "$size" "$1"
}

cd "$src"
git apply --whitespace=nowarn "$here/ofis.patch" || fail "ofis.patch does not apply"

for app in web space admin; do
  for f in apps/$app/app/assets/favicon/favicon-16x16.png apps/$app/app/assets/favicon/favicon-32x32.png \
    apps/$app/app/assets/favicon/apple-touch-icon.png apps/$app/public/favicon/android-chrome-192x192.png \
    apps/$app/public/favicon/android-chrome-512x512.png; do
    icon "$f"
  done
  im "$here/icon.png" -define icon:auto-resize=48,32,16 "apps/$app/app/assets/favicon/favicon.ico"
  for theme in light dark; do
    gif=apps/$app/app/assets/images/logo-spinner-$theme.gif
    [ -f "$gif" ] || fail "no $gif"
    im -dispose background -delay 7 -loop 0 \
      \( "$here/icon.png" -resize 120x120 -background none -gravity center -extent 552x308 \) \
      \( "$here/icon.png" -resize 128x128 -background none -gravity center -extent 552x308 \) \
      \( "$here/icon.png" -resize 136x136 -background none -gravity center -extent 552x308 \) \
      \( "$here/icon.png" -resize 128x128 -background none -gravity center -extent 552x308 \) \
      "$gif"
  done
done
for f in apps/web/app/assets/icons/icon-180x180.png apps/web/app/assets/icons/icon-512x512.png \
  apps/web/public/icons/icon-192x192.png apps/web/public/icons/icon-348x348.png apps/web/public/icons/icon-512x512.png; do
  icon "$f"
done
im "$here/icon.png" -resize 280x280 -background none -gravity center -extent 561x312 apps/web/app/assets/auth/gradient-logo.webp
im -size 1080x672 xc:none apps/web/app/assets/auth/gradient-bg-logo.webp
im "$here/icon.png" -resize 76x76 apps/web/public/ofis-mail-logo.png

# Visible text only: string literals and JSX text in the three front ends and their packages, plus the translations.
files=$(find apps/web apps/space apps/admin packages -path '*/node_modules' -prune -o -type f \
  \( -name '*.ts' -o -name '*.tsx' \) ! -name '*.test.*' ! -name '*.spec.*' ! -name '*.d.ts' -print \
  | xargs grep -lw 'Plane' || true)
[ -n "$files" ] || fail "no source file mentions Plane"
echo "$files" | xargs perl -0pi -e '
  s{("(?:[^"\\\n]|\\.)*"|'"'"'(?:[^'"'"'\\\n]|\\.)*'"'"'|`(?:[^`\\]|\\.)*`|(?<=[>\}])[^<>\{\}]*(?=[<\{]))}{ (my $t = $1) =~ s/\bPlane\b/Ofis/g; $t }ge;
  s/\b([Aa]) Ofis\b/$1n Ofis/g;
  s/Ofis Software, Inc\./Plane Software, Inc./g'
echo "$files" | xargs perl -pi -e '
  s/Ofis(?: Publish)? \| [^"`]*one-click[^"`]*/Ofis Projets/g;
  s/Ofis \| Simple, extensible, open-source project management tool\./Ofis Projets/g;
  s/Ofis Publish is a customer feedback management tool built on top of plane\.so/Tableau partagé par une équipe Ofis/g;
  s/\bOfis Publish\b/Ofis/g;
  s/\\nPlane\b/\\nOfis/g'
left=$(echo "$files" | xargs grep -nw 'Plane' | grep -vE ':[0-9]+:[[:space:]]*(//|/?\*|\{/\*)' | grep -v 'Plane Software, Inc\.' || true)
[ -z "$left" ] || fail "visible text still says Plane:
$left"

node "$here/locales.mjs" packages/i18n/src/locales

for m in apps/web/public/manifest.json apps/web/public/site.webmanifest.json apps/web/public/favicon/site.webmanifest \
  apps/web/manifest.json apps/admin/public/site.webmanifest.json apps/space/public/site.webmanifest.json \
  apps/space/app/assets/favicon/site.webmanifest; do
  [ -f "$m" ] || fail "no $m"
  perl -pi -e 's/\bPlane\b/Ofis/g; s/Ofis helps you plan your issues, cycles, and product modules\./Projets et tâches de ton équipe Ofis./' "$m"
  ! grep -qw 'Plane' "$m" || fail "$m still says Plane"
done

echo "rebrand: patch applied, icons replaced, $(echo "$files" | wc -l) source files rewritten"
