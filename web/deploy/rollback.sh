#!/usr/bin/env bash
set -euo pipefail
target=$(realpath "${1:?Pass an existing release directory}")
case "$target" in /var/www/syncplayer-web/releases/*) ;; *) echo 'Not a web release'; exit 1;; esac
test -f "$target/index.html"
ln -s "$target" /var/www/syncplayer-web/current.new
mv -Tf /var/www/syncplayer-web/current.new /var/www/syncplayer-web/current
echo 'Previous static web release restored.'
