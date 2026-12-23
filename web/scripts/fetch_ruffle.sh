#!/bin/sh
# Fetch the pinned self-hosted Ruffle build into orchive/static_extra/ruffle (not committed: ~30 MB of wasm).
set -e
VERSION=$(cat "$(dirname "$0")/../orchive/static_extra/ruffle/VERSION")
DEST="$(dirname "$0")/../orchive/static_extra/ruffle"
TMP=$(mktemp -d)
curl -sL -o "$TMP/ruffle.zip" "https://github.com/ruffle-rs/ruffle/releases/download/$VERSION/ruffle-${VERSION#v}-web-selfhosted.zip"
unzip -qo "$TMP/ruffle.zip" -d "$DEST"
rm -f "$DEST/ruffle.js.map"
rm -rf "$TMP"
echo "Ruffle $VERSION in $DEST"
