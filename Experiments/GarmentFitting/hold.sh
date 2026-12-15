#!/usr/bin/env bash
set -euo pipefail
{
cd "$(dirname "$0")/../.."
: "${ANNY_ROOT:?provide Anny A}"
base=$1
out=Artifacts/GarmentFitting/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_static_cache_hold
echo "$out"
mkdir -p "$out"/{scripts,drafts,cache}
cp Experiments/GarmentFitting/{hold.sh,fit.py,panels.py,fit_cache.py} "$out/scripts/"
cp "$base/drafts"/teagan*.json "$out/drafts/"
sha256sum "$ANNY_ROOT"/{A,topology}.npz "$out"/drafts/* >"$out/inputs.sha256"
cat >"$out/test.txt" <<'PLAN'
Проверить сохранение формы и деформации после статической загрузки на кадре 120.
Сравнить кадры 120–420 со стартом из кэша 1–301 в другом процессе.
Отдельно изменить только шаг до 14 мм против 18 мм. Профили 32,34,30.
Три повтора на режим. 27 попыток, максимум 900 с на попытку, 6 процессов по 3 потока.
Сохранить проколы, складки, швы, расхождение при загрузке, смещение на выдержке.
Несовпадение исходных длин, повреждение кэша, численный сбой завершают попытку.
По результатам выделить воспроизводимые стартовые формы или описать причину отказа.
PLAN
.venv-anny/bin/python "$out/scripts/fit_cache.py" "$ANNY_ROOT" "$out/drafts" "$2" "$3" "$out/cache"
trial() {
    local size=$1 mode=$2 n=$3 step=18 frames=420 d="$out/${1}_${2}_${3}"
    local extra=()
    if [[ $mode == reload ]]; then frames=301; extra=(default "$out/cache/$size"); fi
    if [[ $mode == fine ]]; then step=14; fi
    timeout -k 4 900 "${BLENDER:-blender}" -b --factory-startup -t 3 -noaudio --python-exit-code 1 \
        -P "$out/scripts/fit.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
        -- "$ANNY_ROOT" "$out/drafts" "$d" "$size" "$step" "$frames" self_contact 0 reference 1000 ANGULAR "${extra[@]}" >"$d.log" 2>&1
}
fail=0
pids=()
for n in 1 2 3; do
    for mode in continuous reload fine; do
        for size in 32 34 30; do
            trial "$size" "$mode" "$n" &
            pids+=($!)
            if (( ${#pids[@]}>=6 )); then
                wait "${pids[0]}" || fail=1
                pids=("${pids[@]:1}")
            fi
        done
    done
done
for pid in "${pids[@]}"; do wait "$pid" || fail=1; done
(cd "$out" && find . -type f ! -name SHA256SUMS -print0 |sort -z |xargs -0 sha256sum >SHA256SUMS)
exit "$fail"
}
