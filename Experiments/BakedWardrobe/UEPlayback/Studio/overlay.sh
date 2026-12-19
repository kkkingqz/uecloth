#!/usr/bin/env bash
# Make an overlay for the exact previous Studio package. No research streams are replaced.
set -euo pipefail
old=$(realpath "${1:?previous release folder}")
out=$(realpath "${2:?new release folder}")
cd "$out"
name="$(head -1 Linux/build-info.txt)_update.tar.zst"
test ! -e "$name"
test ! -e overlay-test
python3 - "$old/Linux/SHA256SUMS" >updated.txt <<'PY'
from pathlib import Path
import sys
def read(path):
    return {p:h for h,p in (s.split("  ",1) for s in Path(path).read_text().splitlines())}
old=read(sys.argv[1])
new=read("Linux/SHA256SUMS")
assert old.keys()==new.keys()
for path,h in new.items():
    if old[path]!=h:
        assert not path.startswith("./Room/") and ".." not in Path(path).parts
        print("Linux/"+path[2:])
print("Linux/SHA256SUMS")
PY
tar -cf - -T updated.txt | zstd -T4 -5 --quiet -o "$name"
sha256sum "$name" >"$name.sha256"
sha256sum -c "$name.sha256"
mkdir overlay-test
cp -a --reflink=auto "$old/Linux" overlay-test/Linux
tar --zstd -xf "$name" -C overlay-test
cmp Linux/SHA256SUMS overlay-test/Linux/SHA256SUMS
./overlay-test/Linux/Anny.sh --check
echo "TRP_OVERLAY_VERIFIED $name"
