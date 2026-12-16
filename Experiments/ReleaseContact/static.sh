#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/../.."
source Experiments/GarmentOpening/paths.sh
new=Experiments/ReleaseContact
root="$PWD/Artifacts/GarmentOpening"
d=$(trp_result_directory "$PWD/Artifacts/ReleaseContact" Teagan_Simon_eight_edge_and_face_samples)
echo "$d"
cp "$new"/{series.md,static.py,sample.inl} "$d"
sed -e '/vector<Plane> planes(n);/a\    vector<Plane> samples(count+faces);' -e '/if(push>0) x\[i\]=x\[i\]+plane.normal\*push;/{n;r Experiments/ReleaseContact/sample.inl
}' Automation/shirt-placement.cpp >"$d/samples.cpp"
grep -q 'degreeAtSample' "$d/samples.cpp"
g++ -std=c++17 -O3 -fPIC -shared -IAutomation "$d/samples.cpp" -o "$d/samples.so" >"$d/gcc.log" 2>&1
opening_blender "$new/static.py" "$root/2026-12-15_21-04-23Z_Anny_Teagan_Simon_fixed_seams" "$root/2026-12-15_21-10-30-140627Z_Teagan_Simon_fallback/held30" "$PWD/Artifacts/GarmentRelease/2026-12-16_05-17-27Z_Teagan_Simon_eight_unresolved_static_compression" "$d" >"$d/static.log" 2>&1
