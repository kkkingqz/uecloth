#!/usr/bin/env bash
# Pack a tested Linux/ tree, then verify an independent extraction before delivery.
set -euo pipefail
out=$(realpath "${1:?package directory}")
id=${2:?build ID}
[[ $id =~ ^[A-Za-z0-9._-]+$ ]]
cd "$out"
archive="$id.tar.zst"
test ! -e "$archive"
test ! -e verify
(
    cd Linux
    test -x Anny.sh
    test "$(find Room -name sf7.bin |wc -l)" = 15
    test -z "$(find Room -type l -print -quit)"
    printf '%s\nUE 5.9.0 · Linux x86-64 · Development · Vulkan\n' "$id" >build-info.txt
    find . \( -path './TRP/Saved' -o -path './Engine/Saved' -o -path './Measurements' \) -prune -o \
        -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS
)
tar --exclude=Linux/TRP/Saved --exclude=Linux/Engine/Saved --exclude=Linux/Measurements \
    -cf - Linux | zstd -T6 -3 --quiet -o "$archive"
sha256sum "$archive" >"$archive.sha256"
sha256sum -c "$archive.sha256"
mkdir verify
tar --zstd -xf "$archive" -C verify
./verify/Linux/Anny.sh --check
echo "TRP_ARCHIVE_VERIFIED $archive"
