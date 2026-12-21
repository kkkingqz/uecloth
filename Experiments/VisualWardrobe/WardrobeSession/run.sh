#!/usr/bin/env bash
# Sessions in the same workspace share named state and immutable display clips.
set -euo pipefail
source "$(dirname "$0")/env.sh"
source Automation/ue-env.sh
ulimit -c 0
work=$(realpath -m "${1:?workspace}")
mode=${2:-play}
case "$mode" in play|mira|matrix|save|reenter|recover) ;; *) exit 2;; esac
mkdir -p "$work/runs"
exec 9>"$work/active.lock"
flock -n 9 || { echo "Workspace already open: $work" >&2; exit 1; }
dir=$(realpath "$(trp_result_directory "$work/runs" "Wardrobe_$mode")")
echo "$dir"
# trp_result_directory owns the launch directory, the worker creates its session inside.
if [[ ! -s $work/catalog/catalog.json ]]; then
    "$py" "$session_lab/assets.py" "$work/catalog" >"$dir/assets.log" 2>&1
fi
socket_dir=$(mktemp -d "$HOME/.trp-wardrobe-XXXXXXXX")
export TRP_FRAME_SOCKET=$socket_dir/ue
"$py" -u "$session_lab/wardrobe.py" "$work" "$dir/session" "$mode" 9>&- >"$dir/worker.log" 2>&1 &
worker=$!
cleanup() {
    if kill -0 "$worker" 2>/dev/null; then kill "$worker" || true; fi
    rm -f "$TRP_FRAME_SOCKET"
    rmdir "$socket_dir"
}
trap cleanup EXIT
until [[ -S $TRP_FRAME_SOCKET ]]; do kill -0 "$worker"; sleep .2; done
extra=()
api=-vulkan
mira="$PWD/Content/TRPGenerated/MetaHuman/Anny"
bst=${TRP_ANNY_BST-Artifacts/VisualWardrobe/Anny_BST_035}
if [[ -n $bst && ( -e $bst || -L $bst || -v TRP_ANNY_BST ) ]]; then
    mira=$(realpath -e "$bst")
    test -s "$mira/bst-report.json"
    for profile in B S T; do
        test -s "$mira/Anny_$profile.bin" && test -s "$mira/Idle_$profile.bin" || exit 1
    done
fi
if [[ $mode == mira || ( $mode == play && -f $mira/Anny_B.bin ) ]]; then
    extra+=("-TRPMiraData=$mira")
fi
if [[ $mode == mira ]]; then
    api=-nullrhi
    extra+=(-unattended)
elif [[ $mode != play ]]; then
    extra+=(-RenderOffscreen -unattended)
fi
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game -TRPBareTracks "-TRPFittingRoom=$work/catalog/W21_B_base/room/W21_B_base" "-TRPFabricLab=$dir/session" "-TRPWardrobe=$work" \
    "$api" -windowed -ForceRes -NoVSync -nosound -nosplash -nop4 -stdout -FullStdOutLogOutput -NoLogTimes \
    '-ini:EditorPerProjectUserSettings:[/Script/ModelContextProtocol.ModelContextProtocolSettings]:bAutoStartServer=False' \
    -NoZenAutoLaunch "-ddc=(Local)" -LocalDataCachePath="$PWD/DerivedDataCache" \
    "-ExecCmds=DisableAllScreenMessages,r.AntiAliasingMethod 1,r.MotionBlurQuality 0,r.ScreenPercentage 100,r.BloomQuality 0,t.MaxFPS 90" \
    -NoCrashDialog -ResX=1440 -ResY=960 "${extra[@]}" 9>&- >"$dir/run.log" 2>&1
if [[ $mode == mira ]]; then
    [[ $(grep -c 'TRP_IDLE_VIEW ' "$dir/run.log") == 24 ]]
    grep -q 'TRP_MIRA_READY .*idle=off' "$dir/run.log"
    [[ $(grep -c 'TRP_MIRA_MOVE .*shared=180' "$dir/run.log") == 6 ]]
    grep -q 'V94_COMPLETE' "$dir/run.log"
    ! grep -Eq '(: Error:|Fatal error:|Critical error:|Ensure condition failed:)' "$dir/run.log" || exit 1
    grep 'TRP_MIRA_CHECK' "$dir/run.log"
    [[ $(grep -c 'TRP_MIRA_CHECK .*neutral=1' "$dir/run.log") == 6 ]]
elif [[ $mode != play ]]; then
    grep -q 'TRP_RENDER api=Vulkan .*hardware=1 timestamps=1' "$dir/run.log"
    grep 'V94_COMPLETE' "$dir/run.log"
fi
