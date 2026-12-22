#!/usr/bin/env bash
set -euo pipefail
if [[ $# -lt 1 || $1 == --help ]]; then
    echo "Запуск: $0 профиль.json [--editor] [--natasha каталог]"
    if [[ $# -lt 1 ]]; then exit 2; fi
    exit 0
fi
profile=$(realpath -e "$1")
shift
cd "$(dirname "$0")/../../.."
source Automation/result-directory.sh
source Automation/ue-env.sh
umask 077
out=$(realpath "$(trp_result_directory Artifacts/VisualWardrobe Anny_CharacterGenerator)")
echo "$out"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2
export NUMBA_NUM_THREADS=${NUMBA_NUM_THREADS:-2} NUMBA_CACHE_DIR="$PWD/Artifacts/numba-cache"
export UE_ROOT
unset PYTHONPATH
exec "${TRP_SKIN_PYTHON:-Artifacts/skin-env/bin/python}" -u \
    Experiments/VisualWardrobe/CharacterGenerator/pipeline.py "$profile" "$out" "$@" \
    > >(tee "$out/run.log") 2>&1
