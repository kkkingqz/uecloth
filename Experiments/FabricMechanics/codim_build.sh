#!/usr/bin/env bash
set -euo pipefail
lib="$(realpath "$1")/Library"
out="$(realpath "$2")"
(cd "$lib" && sha256sum -c - <<'HASH'
0aab186677eaea5a6f9ed433461c3a722f1afbffcbe70d1cc5be283c4bc97209  FEM/Shell/INEXT.h
877ebbac97271e622602bd52a04cdd6bce095cdd5790e6477400caf183a48fb8  FEM/Shell/ANISO_INEXT.h
173b02d3a69a4de8d998b3ab054c878f45f188b455e2a64b810e823e3aaf34a1  Math/UTILS.h
8c33ac7e0c8568ba60f11dce08983505559bb682cc9b77ec7e5e5550e6c62258  Math/DIHEDRAL_ANGLE.h
HASH
)
for file in UTILS.h DIHEDRAL_ANGLE.h; do
    sed '/pybind11/d' "$lib/Math/$file" >"$out/$file"
done
g++ -std=c++17 -O3 -DNDEBUG -fPIC -shared -I"$out" -I"$lib" \
    -I"${EIGEN_INCLUDE:-/usr/include/eigen3}" "$(dirname "$0")/codim_panel.cpp" -o "$out/panel.so"
