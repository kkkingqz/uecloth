#!/usr/bin/env bash
set -euo pipefail
{
cd "$(dirname "$0")/../.."
: "${ANNY_ROOT:?provide Anny A}"
w=$1
out=Artifacts/GarmentFitting/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_paired_restart
echo "$out"
mkdir -p "$out/cache"
cp -r "$w/scripts" "$w/drafts" "$out/"
cp Experiments/GarmentFitting/{paired.sh,fit_cache.py,fit.py} "$out/scripts/"
echo 'Проверить перезапуск с тем же исходным кадром и 3 потоками. Три повтора по 301 кадру для размеров 32, 34, 30. Контроль первых трёх кадров на исходных 4 или 5 потоках. Лимит 900 с на попытку. Сравнить начальные данные и расхождение с непрерывной выдержкой, отделить эффект числа потоков.' >"$out/test.txt"
.venv-anny/bin/python - "$w" "$out" "$ANNY_ROOT" <<'PY'
from pathlib import Path
import sys
w,out,avatar=map(Path,sys.argv[1:])
sys.path.insert(0,str(out/'scripts'))
import fit_cache
for s in (32,34,30):
    fit_cache.save(out/'cache'/str(s),avatar,out/'drafts'/f'teagan{s}.json',w/f'{s}_continuous_1',s)
PY
trial() {
    local d="$out/${1}_${2}" threads=3 frames=301
    local extra=(default "$out/cache/$1")
    if [[ $2 == threads ]];then
        threads=4
        if [[ $1 == 32 ]];then threads=5; fi
        frames=3
        extra=()
    fi
    timeout -k 4 900 "${BLENDER:-blender}" -b --factory-startup -t "$threads" -noaudio --python-exit-code 1 \
        -P "$out/scripts/fit.py" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
        -- "$ANNY_ROOT" "$out/drafts" "$d" "$1" 18 "$frames" self_contact 0 reference 1000 ANGULAR "${extra[@]}" >"$d.log" 2>&1
}
fail=0
for n in threads 1 2 3; do
    pids=()
    for s in 32 34 30; do
        trial "$s" "$n" &
        pids+=($!)
    done
    for pid in "${pids[@]}";do wait "$pid" || fail=1;done
done
(cd "$out" && find . -type f ! -name SHA256SUMS -print0 |sort -z |xargs -0 sha256sum >SHA256SUMS)
exit "$fail"
}
