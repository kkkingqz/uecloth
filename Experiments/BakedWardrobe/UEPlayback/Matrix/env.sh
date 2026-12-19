# Source in a subshell to use an individual SF7 rig.
matrix=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
v=$(cd "$matrix/../../SideFX/PatternShowcase" && pwd)
source "$v/environment.sh"
export AC="$(dirname "$P0")/2026-12-18_21-43-05Z_SF7_Anny_B_T_Regional_Tissue"
export SF70="$AC/${1:?body B or T}" DENSE="$AC/$1"
export S_DATA="$(dirname "$P0")/2026-12-19_09-31-45Z_SF7_Anny_S_Five_Patterns_All_Motions"
export SF7_PRESET="$S_DATA/preset.json"
ulimit -c 0
