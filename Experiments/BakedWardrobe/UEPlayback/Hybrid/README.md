# UE1.1 · Свободная часть W49 в Chaos Cloth

[Задача](../../../../Tasks/UE1.md) · [Отчёт](../../../../Docs/Reports/BakedWardrobe/UE1_1/README.md) · [Базовая сцена UE1.0 и материал](../README.md)

## Открыть локальную сцену

Из корня проекта в Bash при наличии сгенерированного материала UE1.0 и локальных данных.

```bash
mod="$PWD/Experiments/BakedWardrobe/UEPlayback"
out="$PWD/Artifacts/BakedWardrobe/2026-12-19_15-39-04Z_UE1_1_S_W49_Houdini_Chaos"
"$mod/editor.sh" "$out/Room" play -TRPSkirt=blend
```

Кнопка режима ставит просмотр на паузу и сохраняет текущий кадр. «Houdini целиком» показывает исходную пару. «Chaos · граница» сразу показывает результат решателя ниже линии опоры. «Chaos · переход 4 см» смешивает отображаемые положения на первых четырёх сантиметрах по выкройке. Без флага открывается полный Houdini. Варианты запуска — `-TRPSkirt=sharp`, `-TRPSkirt=blend`, диагностический `-TRPSkirt=freeze`. Выбор движения на старте, например `-TRPAnimation=squat`, включает проигрывание.

При переходе вперёд движок рассчитывает пропущенные шаги. Первый переход в конец может занять несколько секунд. Перемотка назад и цикл используют результаты текущего клипа. При расчёте другого клипа кэш предыдущего вытесняется. Начальное состояние каждого клипа задаёт один кадр Houdini без переноса скоростей. Время интегрируется по 1/60 с, при медленном расчёте плеер может отставать от реального времени.

## Подготовить контроль заново

Нужны сохранённые SF7, P0, окружение .venv-anny с NumPy, SciPy из libs и материал из UE1.0. В локальной папке Room три файла ссылаются на UE1.0. Следующий пример заново генерирует их без ссылок. Сохраните ссылки rig.npz на каталог с surface.npz.

```bash
set -euo pipefail
source Automation/result-directory.sh
base="$PWD/Artifacts/BakedWardrobe"
mod="$PWD/Experiments/BakedWardrobe/UEPlayback"
m="$mod/Hybrid"
src="$base/2026-12-19_09-31-45Z_SF7_Anny_S_Five_Patterns_All_Motions"
p0="$base/2026-12-17_09-43-46Z_P0_Anny_B_S_T_60Hz"
out=$(trp_result_directory "$base" UE1_1_S_W49_Houdini_Chaos)
py="$PWD/.venv-anny/bin/python"
export PYTHONPATH="$src/libs:$mod" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
"$py" "$mod/prepare.py" "$src" "$out/Room" >"$out/prepare.log"
"$py" "$m/setup.py" "$src" "$p0" "$out/Room" >"$out/setup.log"
"$mod/editor.sh" "$out/Room" check >"$out/switch.log" 2>&1
grep TRP_SKIRT_SWITCH_OK "$out/switch.log"
grep 'TRP_SURFACE_VERIFIED 2247' "$out/switch.log"
```

## Повторить проверки

Геометрические тесты читают полную кожу и уже смешанную видимую сетку. Библиотека pairs.so входит в локальный набор SF7. При её отсутствии собрать из SideFX/PatternShowcase/pairs.cpp теми же ключами, что gaps.so. Имена каталогов соответствуют строкам отчёта. Сначала выполните предыдущий блок в том же терминале.

```bash
g++ -shared -std=c++17 -fPIC -O3 -fopenmp -IAutomation -IExperiments/GarmentRelease "$m/gaps.cpp" -o "$out/gaps.so"
test -s "$src/pairs.so"
"$m/run.sh" "$out/Room" "$out/Frozen" freeze
for trial in Sharp Blend Firm FirmBlend Repeat Eight Dense; do
    room="$out/Room"
    mode=blend
    args=()
    case "$trial" in
        Sharp|Firm) mode=sharp ;;
    esac
    case "$trial" in
        Sharp|Blend) args+=(-TRPSkirtSoft) ;;
        Eight|Repeat|Dense) args+=(-TRPAnimation=rapid_squats) ;;
    esac
    if [[ $trial = Eight ]]; then args+=(-TRPSkirtEight); fi
    if [[ $trial = Dense ]]; then
        room="$out/DenseRoom"
        mkdir "$room"
        ln -s "$out"/Room/{sf7.bin,clips.txt,frames.json} "$room"
        "$py" "$m/setup.py" "$src" "$p0" "$room" --dense >"$out/setupDense.log"
    fi
    "$m/run.sh" "$room" "$out/$trial" "$mode" "${args[@]}"
    "$py" "$m/inspect_frames.py" "$src" "$out/$trial" >"$out/measure$trial.log"
done
"$py" "$m/gaps.py" "$src" "$out" Sharp Blend Firm FirmBlend
"$py" "$m/region.py" "$src" "$out" FirmBlend Eight Repeat Dense >"$out/regions_all.csv"
"$py" "$m/summarize.py" "$out"
```

Для Vulkan нужны доступная видеокарта и графическое окружение. Каждый снимок в HTML взят из UE. Графические запуски и выгрузка геометрии независимы.

```bash
for trial in Reference Sharp Blend Firm FirmBlend; do
    args=()
    case "$trial" in
        Sharp|Firm) args+=(-TRPSkirt=sharp) ;;
        Blend|FirmBlend) args+=(-TRPSkirt=blend) ;;
    esac
    case "$trial" in
        Sharp|Blend) args+=(-TRPSkirtSoft) ;;
    esac
    "$mod/editor.sh" "$out/Room" capture "$out/Screen$trial" "${args[@]}" >"$out/screen$trial.log" 2>&1
    grep TRP_SURFACE_CAPTURED "$out/screen$trial.log"
done
"$py" "$m/compare.py" "$out" "$out/UE1_1_Anny_S_W49.html"
```

## Интерфейс данных

`setup.py` формирует support.bin рядом с sf7.bin. Заголовок little-endian int32 содержит сигнатуру 0x314B5357, число точек одежды N, число точек коллайдера K и число индексов I. Затем идут N байтов закрепления, N весов Chaos float32, K индексов исходной кожи int32 и I локальных индексов треугольников int32. Веса влияют только на вывод. Без файла сохраняется режим UE1.0.

Генератор привязан к S и W49. Расстояние от пояса берётся из плоского лекала. При подготовке коллайдера оставляем треугольники с вершиной ближе 115 мм к области ниже 140 мм по лекалу хотя бы в одной из 117 поз. В обычном режиме берём топологию P0 и позиции соответствующих вершин сглаженного SF7. Флаг `--dense` берёт полное разрешение в той же области. Другие вещи требуют собственной разметки и проверки охвата.

Код UE находится в Source/TRP/Private/FittingRoom/SurfaceChaos.cpp. Используются существующие PatternCloth.h и кинематические треугольники в том же наборе частиц. Доступ к длинам ограничений для диагностики включён только в редакторе. Во время первичных прогонов параметр `-TRPSkirtFirm` включал 0,95. Теперь 0,95 принят по умолчанию, для 0,35 нужен `-TRPSkirtSoft`.
