# Повторение перехода B/S/T

[Что подготовлено](README.md) · [Параметры](profiles.json). Для активной примерочной см. [вариант на 104 костях](Body104/README.md). Команды ниже готовят рабочий скелет на 104 костях. Для точного повторения прежнего комплекта на 163 костях использовать код и инструкцию коммита `5087a75` в отдельной копии с теми же локальными входами. Это порядок одного опыта на исходной геометрии. Универсальный генератор для произвольной фигуры остаётся отдельной задачей. На данном хосте использовать локальные входы основного архива только на чтение. Не направлять вывод в них. Ниже блоки одной сессии Bash в worktree Миры.

## Исходные модели

```bash
cd /home/king/.codex/worktrees/c7f9/TRP
set -euo pipefail
source Automation/result-directory.sh
out=$(realpath "$(trp_result_directory Artifacts/VisualWardrobe Anny_MakeHuman_B_S_T_Body104)")
echo "$out"
exec >"$out/replay.log" 2>&1
base=/home/king/Projects/TRP/Artifacts
vw=$base/VisualWardrobe
old=$vw/2026-12-20_09-03-23Z_V01_1_Anny_B_S_T_Rest_Skeleton
res=$vw/2026-12-20_10-03-26Z_V01_3_Anny_B_S_T_Adaptive_Reserve
cal=$base/BakedWardrobe/2026-12-17_16-43-38Z_SF7_0_Anny_S_Full_Body_Inner_Surface
motion=$vw/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia
roll=$vw/2026-12-20_11-41-00Z_V02_2_B_S_T_Local_Gravity
basis=$vw/2026-12-20_11-44-14Z_V02_2_Orientation_Response_Analysis
catalog=$vw/2026-12-21_07-57-04Z_V09_5_Anny_Wardrobe_Session_Recovery/catalog
cache0=$vw/2026-12-21_08-33-50Z_V09_6_1_Anny_B_L_Reusable_Dressing/checked/package
v=$PWD/Experiments/VisualWardrobe
g=$v/MakeHuman
sf=$PWD/Experiments/BakedWardrobe/SideFX
ap=$PWD/.venv-anny/bin/python
export PYTHONPATH=$base/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 TRP_ARM_ROWS=49
export P0=$out/body SF70=$out/coarse AC=$out/reserve
"$ap" "$g/rebuild.py" "$old" "$P0" --rig makehuman-noexpression
(cd "$P0" && sha256sum --quiet -c "$OLDPWD/Docs/Reports/VisualWardrobe/MakeHuman/Body104/body.sha256")
```

`rebuild.py` сохраняет точные введённые значения, проверяет неизменность поверхности, переносит веса по общей схеме разбиения S и строит мировые, локальные и обратные матрицы. Все нижележащие шаги используют одну и ту же таблицу имён в порядке родителей.

## Импорт и движения

```bash
TRP_JOBS=2 ./Automation/build.sh -WaitMutex
./Automation/smoke.sh
mkdir "$out"/{variants,retarget,gait,poses}
"$ap" "$v/ProfileTransfer/editor_input.py" "$P0" "$out/Editor" S B T
"$ap" "$v/BodyVariants/export_variants.py" "$P0" "$out/variants"
cp -r "$out/Editor" "$out/retarget/input"
PYTHONPATH="$v/Retarget:$PYTHONPATH" "$ap" -c 'from prepare_tracks import write_tracks,Path;import sys;r=Path(sys.argv[1]);write_tracks(r/"body",r/"retarget",r/"retarget/input")' "$out"
"$ap" "$v/MotionStream/author.py" "$P0" "$out/retarget" "$out/gait"
cp "$out/retarget/input/motion.bin" "$out/Editor/"
cp -r "$out/gait/input" "$out/gait/check"
export TRP_PROFILE_WEIGHT_BITS=16
for f in Editor gait/check; do
    TRP_RETARGET=1 "$v/BodyVariants/editor.sh" "$out/$f"
done
"$v/BodyVariants/editor.sh" "$out/variants"
ln -s ../Editor "$out/retarget/check"
"$ap" "$v/Retarget/measure.py" "$P0" "$P0" "$out/retarget" "$out/rt_results"
"$ap" "$v/PoseCorrections/poses.py" "$out/retarget" "$out/poses/check"
"$ap" "$v/PoseCorrections/poses.py" "$out/retarget" "$out/poses/wide" --twist
"$v/PoseCorrections/editor.sh" "$out/poses/check"
"$v/PoseCorrections/editor.sh" "$out/poses/wide" -TRPPoseTwist
```

## Внутренние опоры и мягкие ткани

```bash
mkdir "$AC" "$out/spheres"
flags=(-O3 -std=c++17 -shared -fPIC -IAutomation -IExperiments/GarmentRelease)
g++ "${flags[@]}" -fopenmp -I"$sf/AdaptiveCore" "$sf/AdaptiveCore/audit.cpp" -o "$AC/audit.so"
g++ "${flags[@]}" "$sf/BodyRig/clearance.cpp" -o "$out/spheres/clearance.so"
(
    cd "$AC"
    "$ap" "$g/reserve.py" "$res" "$cal"
    for b in S B T; do "$ap" "$sf/AdaptiveCore/fit.py" "$b"; done
    SF70="$cal" PYTHONPATH="$v/Reserve:$PYTHONPATH" "$ap" - "$res" <<'PY'
from prepare_maps import build, Path, np, os, sys
prior=np.load(Path(sys.argv[1])/'S/controls.npz')
build(Path(os.environ['P0']),Path.cwd(),'SBT',dict(gap_mm=prior['gap_mm'],height_cm=155))
PY
    "$ap" "$v/Reserve/package.py" "$P0" "$out/Editor" S B T
)
for b in S B T; do
    mkdir "$out/spheres/$b"
    (cd "$out/spheres/$b"; ln -s ../clearance.so .
     PYTHONPATH="$sf/..:$PYTHONPATH" "$ap" "$sf/BodyRig/rig.py" "$P0/$b")
    "$ap" "$g/physics.py" "$out" "$motion" "$roll" "$basis" "$b"
done
"$ap" "$v/TissueLab/export.py" "$out/tissue" "$P0" "$out/Editor" "$out/rigs" "$out/roll" "$out/rigs"
"$ap" "$v/TissueLab/reach.py" "$out/tissue" "$out/pack" "$out/Editor" "$out/rigs"
"$ap" "$v/MotionHistory/prepare.py" "$out/retarget" "$out/pack" "$out/history"
"$ap" "$v/MotionStream/stream.py" "$out/gait" "$out/pack"
"$ap" "$v/MotionStream/gait.py" "$P0" "$out/gait" "$out/gait/metrics"
"$v/TissueLab/editor.sh" "$out/pack" check "$out/check"
"$v/TissueLab/editor.sh" "$out/gait/parts" check "$out/gait/parts-run" -TRPMotionStream -TRPStreamLayers
```

## Примерка и Idle

Для B/L повторно используем положения материальных точек в стойке и строим новые матрицы привязки. Для головы нужны локальные исходники Миры Full Rig и экспорт парного клипа Creator из [предыдущего опыта](../MetaHumanHead/README.md). На этом хосте они уже лежат в каталогах, указанных ниже.

```bash
"$ap" "$g/outfits.py" "$cache0" "$out"
"$ap" "$v/DressingCache/tests.py" "$out/package"
"$ap" -I -B "$v/DressingCache/restore.py" "$out/package" "$out/dressed"
(
    source Experiments/VisualWardrobe/DressedMotion/env.sh
    "$py" "$cross/prepare_motion.py" "$out/package" "$out/dressed" --resources "$out"
)
mkdir "$out"/{head,idle}
cp Artifacts/current/head.bin "$out/head/"
cp "$(head -1 Artifacts/body-idle/final.log)"/body.bin{,.txt} "$out/idle/"
(
    unset PYTHONPATH
    skin=$PWD/Artifacts/skin-env/bin/python
    "$skin" "$v/MetaHumanHead/fit_mira.py" "$out/head" "$P0"
    "$skin" "$v/MetaHumanHead/body_idle.py" "$out/idle" "$P0" "$catalog"
)
"$ap" "$g/check.py" "$old" "$out"
(cd "$out" && sha256sum -c "$OLDPWD/Docs/Reports/VisualWardrobe/MakeHuman/Body104/resources.sha256")
```

Сверить `readback.csv` и контрольные суммы до замены локальных данных. Ключ пакета включает хеш скрипта привязки. При изменении скрипта проверять содержимое и зависимости заново. Следующий блок обновляет только файлы стыка и Idle в рабочей копии с уже установленной Мирой и запускает проверку без графики.

```bash
cp "$out"/head/Anny_?.bin "$out"/idle/Idle_*.bin Content/TRPGenerated/MetaHuman/Anny/
mkdir "$out/test"
ln -s "$catalog" "$out/test/catalog"
"$v/WardrobeSession/run.sh" "$out/test" mira
```

## Два движения B/L с Chaos

В отдельной копии оставить два сочетания из восьми. Для запуска на этом хосте используем локальную обёртку UnrealEditor с NullRHI из опыта Миры. Сохранить покадровые данные для сравнения с `bend.npy` и `squat.npy`. В журнале ожидается `V07_COMPLETE` для двух сочетаний. Визуальная проверка и измерение времени Vulkan проводятся отдельно.

```bash
(
    source Experiments/VisualWardrobe/DressedMotion/env.sh
    run=$out/cross2
    cp -r "$out/dressed" "$run"
    grep -E '^W09_W(21_bend|44_squat) ' "$out/dressed/main/plan.txt" >"$run/main/plan.txt"
    socket_dir=$(mktemp -d "$HOME/.trp-fit-XXXXXXXX")
    export TRP_FRAME_SOCKET=$socket_dir/ue
    "$py" -u "$cross/live.py" "$out/package" "$run" "$TRP_FRAME_SOCKET" >"$run/worker.log" 2>&1 &
    worker=$!
    cleanup_dressed() {
        if kill -0 "$worker" 2>/dev/null; then kill "$worker" || true; fi
        rm -f "$TRP_FRAME_SOCKET"
        rmdir "$socket_dir"
    }
    trap cleanup_dressed EXIT
    until [[ -S $TRP_FRAME_SOCKET ]]; do kill -0 "$worker"; sleep .2; done
    timeout 480 bash Artifacts/current/editor -game "-TRPFittingRoom=$run/room" \
        -TRPCheckDressedRig -TRPDressedMotion -TRPFreeStudy "-TRPStudioProfile=$run/main" \
        >"$run/main/run.log" 2>&1
    wait "$worker"
    grep 'V07_COMPLETE' "$run/main/run.log"
)
"$ap" "$g/check_playback.py" "$out"
```

Сверка читает матрицы каждого кадра из файлов UE и сравнивает их с входными дорожками. Для двух комплектов B/L она дополнительно сверяет записанную редактором поверхность с результатом коррекции одежды и пишет `dressed.csv`. Номер шага начинается с нуля и включает 36 подготовительных кадров.

При подготовке в другом каталоге передавать его явно как `TRP_ANNY_BODY="$P0"` в скрипты MetaHumanHead. Ссылка `Artifacts/makehuman104` в этой копии указывает на проверенный комплект. Во время повторения она остаётся на месте.
