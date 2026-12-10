#!/bin/sh
# The app icons (home screen, install) from the logo: the favicon on the cream background, inside the middle
# 70% so Android's round and squircle masks don't cut it. Needs rsvg-convert (brew install librsvg).
set -eu
cd "$(dirname "$0")/../sentinel_server/static"
inner=$(sed -e 's/^<svg[^>]*>//' -e 's#</svg>$##' apple-pi-favicon.svg)
tmp=$(mktemp -d)
printf '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120"><rect width="120" height="120" fill="#f8f4ee"/><g transform="translate(18 18) scale(0.7)">%s</g></svg>' "$inner" > "$tmp/icon.svg"
for n in 180 192 512; do rsvg-convert -w $n -h $n "$tmp/icon.svg" -o "icon-$n.png"; done
rm -r "$tmp"
