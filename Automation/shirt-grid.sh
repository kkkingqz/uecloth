#!/usr/bin/env bash
# Preflight all fixed cuts on the archived figures without launching UE.
set -euo pipefail
cd "$(dirname "$0")/.."
source Automation/result-directory.sh
src=$(realpath "${1:?Specify the Anny Women export directory}")
out=$(trp_result_directory "$PWD/Artifacts/FittedShirt" Anny_A_to_E_Four_Cuts_and_Four_Fabrics)
echo "$out"
exec >"$out/preflight.log" 2>&1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
g++ -std=c++17 -O3 -shared -fPIC Automation/shirt-placement.cpp -o "$out/place.so"
g++ -std=c++17 -O3 -fopenmp Automation/shirt-intersections.cpp -o "$out/inspect"
prepare_body() {
    local id=$1 body width cut file fabric trial
    ./Automation/shirt-body.sh "$src" "$id" >"$out/body-$id.log"
    body=$(head -1 "$out/body-$id.log")
    for width in 94 100 108 116; do
        cut="$out/$id/width-$width"
        mkdir -p "$cut"
        cp "$body"/{Anny.zones,input.txt} Experiments/FittedShirt/{pattern,fabrics}.json "$cut/"
        .venv-anny/bin/python Automation/skin-motion.py "$body" "$cut" 65
        .venv-anny/bin/python Automation/arm-fit.py "$cut" shirt
        .venv-anny/bin/python Automation/shirt.py "$cut" "$width"
        for fabric in woven cotton stretch sport; do
            trial="$cut/$fabric"
            mkdir "$trial"
            cp "$cut"/{input.txt,pattern.json,fabrics.json,whole.bin,shirt.bin,shirt.npz} "$trial/"
            .venv-anny/bin/python Automation/shirt-fit.py "$trial" "$fabric" "$out"
        done
    done
}
jobs=()
for id in A B C D E; do
    prepare_body "$id" >"$out/prepare-$id.log" 2>&1 &
    jobs+=("$!")
done
failed=0
for job in "${jobs[@]}"; do wait "$job" || failed=1; done
((failed==0))
for id in B C D E; do
    for width in 94 100 108 116; do
        cut="$out/$id/width-$width"
        for file in shirt.bin former.bin rest2d.bin seams.json; do
            cmp "$cut/$file" "$out/A/width-$width/$file"
        done
    done
done
.venv-anny/bin/python - "$out" <<'PY'
import csv,json,sys
from pathlib import Path
root=Path(sys.argv[1])
files=sorted(root.glob('?/width-*/*/fit.json'))
assert len(files)==80
with (root/'preflight.csv').open('w') as stream:
    writer=csv.writer(stream)
    writer.writerow(['body','cut','fabric','status','chest_cm','waist_cm','max_chest_cm','max_waist_cm','attempts'])
    for path in files:
        body,cut,fabric,_=path.relative_to(root).parts
        data=json.loads(path.read_text())
        assert (path.parent/'fit.bin').exists()==(data['status']=='ready')
        tape=data['tapes']
        writer.writerow([body,cut,fabric,data['status'],
                         *(tape[k][col] for col in ['body_cm','max_cm'] for k in ['chest','waist']),
                         len(data.get('attempts',[]))])
PY
(cd "$out"; sha256sum preflight.csv ?/width-*/{rest2d.bin,shirt.bin,former.bin,pattern.json} ?/width-*/*/fit.* >SHA256SUMS)
