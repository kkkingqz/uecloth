#!/usr/bin/env bash
set -euo pipefail
out=$(realpath -e "${1:?packaged build folder}")
dest=$(realpath -e "${2:-$HOME/Downloads}")
id="TRP_V12_Linux_x86_64_$(date -u +%Y%m%d_%H%MZ)_$(git rev-parse --short HEAD)"
archive="$id.tar.zst"
test ! -e "$dest/$archive"
cd "$out/Linux"
test -x Anny.sh && test -x TRP.sh && test -s Room/V12.txt
printf '%s\nUE 5.9.0 · Linux x86-64 · Development · Vulkan\nV11 fast0 · 2403 · 60 Hz · 0.05 mm\n' "$id" > build-info.txt
find . \( -path './TRP/Saved' -o -path './Engine/Saved' \) -prune -o \
   -type f ! -name SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
cd "$out"
tar --exclude=Linux/TRP/Saved --exclude=Linux/Engine/Saved -cf - Linux |
    zstd -T5 -3 --quiet -o "$dest/$archive.partial"
mv "$dest/$archive.partial" "$dest/$archive"
cd "$dest"
sha256sum "$archive" > "$archive.sha256"
cat "$archive.sha256"
