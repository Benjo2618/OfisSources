#!/bin/sh
# Turns a Twenty checkout (AGPL-3.0, https://github.com/twentyhq/twenty) into Ofis CRM: patch, icons, page title and
# every translatable string that names Twenty. Fails when a translatable string still says Twenty.
set -eu
src=$1
here=$(dirname "$0")
fail() { echo "rebrand: $*" >&2; exit 1; }
cd "$src"

git apply --whitespace=nowarn "$here/ofis.patch" || fail "ofis.patch no longer applies"

icons=packages/twenty-front/public/images/icons
[ -d "$icons" ] || fail "no icon folder at $icons"
[ "$(find "$icons" -name '*.png' | wc -l)" -ge 20 ] || fail "fewer than 20 icons at $icons: Twenty moved them"
find "$icons" -name '*.png' | while read -r png; do
  size=$(magick identify -format '%wx%h' "$png")
  magick "$here/icon.png" -resize "$size" -background none -gravity center -extent "$size" "$png"
done

front=packages/twenty-front
perl -0pi -e 's/"short_name": "Twenty"/"short_name": "Ofis CRM"/; s/"name": "Twenty"/"name": "Ofis CRM"/' "$front/public/manifest.json"
perl -0pi -e 's{<title>Twenty</title>}{<title>Ofis CRM</title>}; s{content="Twenty"}{content="Ofis CRM"}g;
  s{A modern open-source CRM}{Ofis CRM}g; s{\n\s*<meta\s+(?:property="og:image"|name="twitter:image")\s+content="[^"]*"\s*/>}{}g' \
  "$front/index.html"
! grep -v 'Twenty Config -->' "$front/index.html" | cat - "$front/public/manifest.json" | grep -q 'Twenty\|social-card' \
  || fail "the page head still says Twenty"

sources=$(find packages/twenty-front/src packages/twenty-ui/src packages/twenty-server/src packages/twenty-emails/src \
  \( -name '*.ts' -o -name '*.tsx' \) ! -path '*/generated/*' ! -name '*.test.*' ! -name '*.spec.*' ! -name '*.stories.*')
echo "$sources" | xargs perl -0pi -e '
  1 while s/(\b(?:t|msg)`[^`]*?)\bTwenty\b/$1Ofis/g;
  1 while s/(<Trans>[^<]*?)\bTwenty\b/$1Ofis/g;
  1 while s/(\bi18n\._\((["\x27])(?:(?!\2).)*?)\bTwenty\b/$1Ofis/g;'

find packages -name '*.po' ! -path '*/node_modules/*' | xargs perl -pi -e '
  if (/^msg(?:id|str) /) { s/\bTwenty\x27s\b/Ofis\x27s/g; s/\bTwenty\b/Ofis/g; }'
find packages -name 'fr-FR.po' ! -path '*/node_modules/*' | xargs perl -pi -e '
  if (/^msgstr /) { s/\b([Dd])e Ofis\b/$1\x27Ofis/g; s/\b([Ll])e Ofis\b/Ofis/g; }'

left=$(echo "$sources" | xargs perl -0ne 'while (/\b(?:t|msg)`[^`]*\bTwenty\b[^`]*`|<Trans>[^<]*\bTwenty\b[^<]*<\/Trans>|\bi18n\._\((["\x27])(?:(?!\1).)*\bTwenty\b/g) { print "$ARGV: $&\n" }')
[ -z "$left" ] || { echo "$left" >&2; fail "a translatable string still says Twenty"; }
! grep -l '^msgid .*\bTwenty\b' $(find packages -name 'en.po' ! -path '*/node_modules/*') || fail "an English catalog still says Twenty"
echo "rebrand: Twenty is now Ofis CRM"
