#!/usr/bin/env bash
# Run a frozen copy of the cloth experiment. Only the named factors change.
set -euo pipefail
# Parse the complete batch before starting long-running Blender processes.
{
cd "$(dirname "$0")/../.."
: "${ANNY_ROOT:?provide Anny A}"
series=${1:?provide the base directory containing drafts}
variant=${2:?choose placement, mass, transfer or damping}
case "$variant" in
    placement) question='Перед дальше на 25 мм. В каждом положении контроль, нулевое трение и половинные зазоры.' ;;
    mass) question='Сравнить масштаб массы ×1000 и отдельную замену углового изгиба линейным.' ;;
    transfer) question='Повторить масштаб массы ×1000 на профилях 30 и 34 без изменения других параметров.' ;;
    damping) question='Проверить отключение демпфирования углового изгиба при исходной массе.' ;;
    *) echo "Unknown series $variant" >&2; exit 1 ;;
esac
out=Artifacts/GarmentFitting/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_"$variant"
echo "$out"
mkdir -p "$out/scripts"
cp Experiments/GarmentFitting/{fit.py,panels.py,response.sh} "$out/scripts/"
cp "$series/drafts"/teagan{30,32,34}.json "$out/"
sha256sum "$ANNY_ROOT"/{A,topology}.npz "$out"/teagan*.json >"$out/inputs.sha256"
cat > "$out/test.txt" <<PLAN
$question
Контроль — Teagan 32 с самоконтактом. Сопоставить растяжение, сжатие, пересечения,
движение в покое и зазоры швов на одной сетке каждого размера.
Три повтора по 120 кадров. Сохранить ошибки и остановить серию при сбое или
по тайм-ауту 240 с на попытку. Решить, какие факторы объясняют локальные пики.
PLAN
launch_trial() {
    local d="$out/${1}_$n" size=$2
    shift 2
    timeout -k 5 240 "${BLENDER:-blender}" -b --factory-startup -t 5 -noaudio \
        --python-exit-code 1 -P "$out/scripts/fit.py" \
        --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
        -- "$ANNY_ROOT" "$out" "$d" "$size" 18 120 self_contact "$@" >"$d.log" 2>&1 &
    pids+=($!)
}
finish_group() {
    local failed=0 pid
    for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
    pids=()
    return "$failed"
}
for n in 1 2 3; do
    pids=()
    case "$variant" in
        placement)
            for offset in 0 25; do
                for contact in reference frictionless thin; do
                    launch_trial "shift_${offset}_$contact" 32 "$offset" "$contact"
                done
                finish_group
            done ;;
        mass)
            launch_trial mass_1000_ANGULAR 32 0 reference 1000 ANGULAR
            launch_trial mass_1_LINEAR 32 0 reference 1 LINEAR ;;
        transfer)
            for size in 30 34; do
                launch_trial "Teagan_$size" "$size" 0 reference 1000 ANGULAR
            done ;;
        damping) launch_trial damping_off 32 0 reference 1 ANGULAR 0 ;;
    esac
    finish_group
done
(cd "$out" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
}
