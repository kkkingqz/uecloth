# Воспроизведение 8.7

[Протокол до запусков](series.md) · [Отчёт и границы выводов](../../Docs/Reports/FitCacheMotion/README.md)

Все команды из корня TRP, Bash, Linux x86-64. Нужны исходная UE 5.9.0 по настройкам Automation, g++, Blender из GarmentOpening, локальная .venv-anny с NumPy и Pillow, Node 24. Набор опирается на сохранённые данные 8.2, 8.3, 8.5 и 8.6, включая пути в их манифестах. Пути к исходным сериям зафиксированы в скриптах. Около 23 ГиБ локальных результатов. Для повторения используйте новые каталоги, не смешивайте разные версии модуля и расчёты.

## Исходные формы и расчёты

Каждый скрипт печатает свой новый абсолютный каталог первой строкой. Ниже функция сохраняет вывод и присваивает этот путь переменной. Для повторной сборки отчёта используем отдельный каталог в Artifacts.

```bash
set -eo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
e=Experiments/FitCacheMotion
py=.venv-anny/bin/python
source Automation/result-directory.sh
work=$(trp_result_directory "$PWD/Artifacts/FitCacheMotion" Fit_cache_Anny_Teagan_Simon_Linux_review)
out="$work/tables"
mkdir -p "$out"/{solo,resume}
capture_run_path() {
    local name=$1
    shift
    "$@" | tee "$work/$name.log"
    printf -v "$name" '%s' "$(head -1 "$work/$name.log")"
}
./Automation/build.sh
./Automation/smoke.sh
capture_run_path free "$e/free.sh"
for ref in "$free" "$free/straight"; do
    mkdir -p "$ref/analysis"
    "$py" - "$ref" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0,'Experiments/TissueKinematics')
import measure
d=Path(sys.argv[1])
measure.ids=(d/'figures.txt').read_text().splitlines()
measure.run(d,d/'analysis')
PY
done
capture_run_path cold "$e/cold.sh"
capture_run_path mapdir "$e/map.sh"
capture_run_path main "$e/run.sh" main "$cold" "$free"
"$py" "$e/seal.py" "$main"
capture_run_path resume "$e/run.sh" resume "$cold" "$free" "$main"
capture_run_path solo "$e/run.sh" solo "$cold" "$free"
```

Сверить сообщение о 27 записях покоя. В каждом расчёте 60 Гц, четыре итерации. Четыре подшага у всех вариантов, кроме low32_L. Проектный режим запуска остаётся прежним. Переключатели относятся к исследовательскому пути TRPRelease.

- savefit записывает на кадре 300 координаты и скорости одежды, поверхность тела, глубины T2 и 28 компонент сигнала. seal.py проверяет размер, состояние покоя и совпадение с записью, связывает файл с формой, модулем и движением через SHA-256.
- resume создаёт новый решатель с исходными лекалами. На 300 только установка состояния, первый шаг на 301. Загрузку произвольной движущейся позы здесь не реализовывали. Контроль same32_A использует первый снимок трижды.
- uncoupled отключает усиление пружин, сохраняя T2. spacer после шага сдвигает перед к опоре, привязанной к spine02, с соответствующей скоростью. twostep меняет подшаги. Варианты прямой руки и расширенных лекал используют прежний moving.
- В runs.csv поле origin равно fresh для новых входов, input для загрузки стартовой формы, имени исходной записи для восстановления покоя. Все повторы ease используют одну изменённую копию свежего старта. Сведения о памяти есть только там, где их вывел UE.

## Геометрия и сводка

```bash
source Experiments/GarmentOpening/paths.sh
for name in main resume solo; do
    d=${!name}
    target="$out/$name"
    workers=3
    if [[ $name == main ]]; then target=$out; workers=5; fi
    sha256sum --quiet -c "$d/inputs.sha256"
    "$e/geo.sh" "$d" "$workers"
    "$py" "$e/analyze.py" "$d" "$target" "$main" "$workers"
    if [[ $name != solo ]]; then
        opening_blender "$e/recheck.py" "$d" "$target/recheck.csv"
    fi
    (cd "$d" && sha256sum *_moving_*.bin *_moving_*.csv observed/*.npy >results.sha256)
done
cp "$cold"/{cache,cold}.csv "$free/trajectory.csv" "$out/"
cp "$free/analysis/motion.csv" "$out/free_motion.csv"
old="$PWD/Artifacts/GarmentMotion/2026-12-16_07-42-09Z_Teagan_32_34_seven_figures_moving_Chaos_T2"
"$py" "$e/matrix.py" "$mapdir" "$out"
"$py" "$e/history.py" "$main" "$old" "$out"
"$py" - "$e" "$resume" "$out/resume" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import history
history.compare(Path(sys.argv[2]),Path(sys.argv[3]))
PY
"$py" "$e/summary.py" "$out"
```

Проверить нули в четырёх счётчиках расхождений Blender и пустой список расхождений классификации поиска. summary выводит минимум, медиану, максимум и число ненулевых значений. В наблюдениях первые 14 столбцов из 8.6, следующие шесть содержат количества пар по участкам тела, последние два — знаковую проекцию расстояния от маркеров груди до ближайшего треугольника одежды на его нормаль. Разметка участка по преобладающей кости каждой вершины и медиане кодов трёх вершин приближённая. Код 1 соответствует upperarm02.L и lowerarm01.L, код 2 включает дистальную часть предплечья и кисть. Самопересечения кожи сравниваются со свободной поверхностью именно этого кадра.

## Локальное сравнение для Linux

```bash
"$py" "$e/pack.py" "$main" "$resume" "$work"
cp "$e"/{index.html,player.js} "$work/review/"
"$py" "$e/panel.py" "$out" "$work/review/panel.html"
node "$e/check.mjs" "$work"
"$py" "$e/archive.py" "$main" "$resume" "$out" "$work"
(cd "$work" && sha256sum -c *.zip.sha256 && cd review && sha256sum --quiet -c SHA256SUMS)
```

Проверка Node имитирует DOM и отрисовывает буферы без браузера. Архиватор повторно сверяет координаты обеих поверхностей и глубины с бинарными записями. Описание ручной проверки в [review.txt](review.txt). Для новой серии обновить ожидаемые числа по первому кадру сравнения перед передачей владельцу. Chaos даёт разброс.
