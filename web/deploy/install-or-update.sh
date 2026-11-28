#!/usr/bin/env bash
set -euo pipefail
source_dir=$(realpath "${1:?Pass the extracted syncplayer-web-dist directory}")
tag=${2:?Pass a release tag}
[[ "$tag" =~ ^[A-Za-z0-9._-]+$ ]] || { echo 'Invalid release tag'; exit 1; }
test -f "$source_dir/index.html"
test -f "$source_dir/src/app.js"
test -f "$source_dir/version.json"
root=/var/www/syncplayer-web
release="$root/releases/$tag"
test ! -e "$release" || { echo 'Release tag already exists; use a new tag'; exit 1; }
mkdir -p "$release"
cp -a "$source_dir/." "$release/"
chmod -R a+rX "$release"
ln -s "$release" "$root/current.new"
mv -Tf "$root/current.new" "$root/current"
echo "Static web release activated: $tag"
echo 'Coordinator, room database and voice services were not changed.'
