#!/usr/bin/env bash
# Prepare all known L placements for the current 2403 skeleton, without running UE.
source "$(dirname "$0")/../OutfitTransfer/env.sh"
export TRP_ANNY_BODY
TRP_ANNY_BODY=$(realpath -e "${TRP_ANNY_BODY:-Artifacts/makehuman104/body}")
test -s "$TRP_ANNY_BODY/bodies.csv"
resources=$(dirname "$TRP_ANNY_BODY")
archive=$root/2026-12-21_10-43-13Z_V09_6_7_Anny_B_S_T_L_Outfit_Transfer_and_Return
if [[ $# -gt 0 ]]; then
    mkdir "$1"
    out=$(realpath -e "$1")
else
    out=$(realpath "$(trp_result_directory "$root" Anny_MakeHuman104_B_S_T_L_Wardrobe)")
fi
echo "$out"
git rev-parse HEAD >"$out/base"
for profile in B S T; do
    folder="$out/$profile"
    mkdir -p "$folder/fit"
    "$py" "$lab/MakeHuman/outfits.py" "$archive/$profile/fit/package" "$resources" "$folder/fit" >"$folder/rebind.log" 2>&1
    package="$folder/fit/package"
    "$py" "$dressing/tests.py" "$package" >"$folder/tests.log" 2>&1
    "$py" -I -B "$dressing/restore.py" "$package" "$folder/check" >"$folder/prepare.log" 2>&1
    "$py" "$transfer/plan.py" "$package" "$folder/check" "$profile" >>"$folder/prepare.log" 2>&1
done
"$py" "$lab/MakeHuman/check_wardrobe.py" "$out" "$archive" "$resources"
