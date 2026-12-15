# Раскрытие Teagan и Simon перед отпусканием ткани

[План серии и дополнения](series.md) · [Отчёт](../../Docs/Reports/GarmentOpening/README.md) · [Входы 8.1](../BodySizePanel/README.md)

Запускать в Bash из корня TRP на исходном хосте. Нужны локальные артефакты этапов 1, 7 и 8.1 и файл профилей FittedShirt. Точные пути указаны в [paths.sh](paths.sh). Для других хостов потребуются эти же файлы и соответствующие пути в inputs.csv. Ниже воспроизведение итоговых веток, без предварительных технических проб. Вывод каждого запуска хранится отдельно.

```bash
set -euo pipefail
source Experiments/GarmentOpening/paths.sh
out="$PWD/Artifacts/GarmentOpening"
mkdir -p "$out"
driver=$(trp_result_directory "$out" Teagan_Simon_reproduction_logs)
fix=$(trp_result_directory "$out" Anny_Teagan_Simon_fixed_seams)
cp "$exp"/{series.md,inputs.py,paths.sh} "$inputs" "$mats" "$fix"
opening_blender "$exp/inputs.py" "$inputs" "$stage1" "$simon" "$mats" "$fix" >"$fix/inputs.log" 2>&1

timeout 2400 "$py" "$exp/run.py" "$fix" paired >"$driver/run.log" 2>&1
run=$(head -1 "$driver/run.log")
obs=$(trp_result_directory "$out" Teagan_Simon_bounded_opening_three_checks)
cp "$exp"/{observe.py,series.md} "$obs"
function check_opening_repeats() {
    local i pid
    local -a jobs=()
    for i in 1 2 3; do
        opening_blender "$exp/observe.py" "$fix" "$1" "$2/repeat_$i" >"$2/$i.log" 2>&1 &
        jobs+=("$!")
    done
    for pid in "${jobs[@]}"; do wait "$pid"; done
}
check_opening_repeats "$run" "$obs"
timeout 2400 "$py" "$exp/run.py" "$fix" fallback "$obs/repeat_1" >"$driver/fallback.log" 2>&1
fall=$(head -1 "$driver/fallback.log")
for mode in held30 held55 free44 free30 free55; do
    check_opening_repeats "$fall/$mode" "$fall/$mode"
done

valid=$(trp_result_directory "$out" Teagan_Simon_validated_starts_and_views)
g++ -std=c++17 -O3 -shared -fPIC -IAutomation "$exp/check.cpp" -o "$valid/check.so" >"$valid/gcc.log" 2>&1
"$py" "$exp/summary.py" "$fix" "$run" "$obs" "$fall" "$valid" >"$valid/check.log" 2>&1
pics=$(trp_result_directory "$out" Teagan_Simon_80_size_comparisons_Linux)
g++ -std=c++17 -O3 -shared -fPIC Experiments/StockCloth/raster.cpp -o "$pics/raster.so" >"$pics/gcc.log" 2>&1
timeout 600 "$py" "$exp/views.py" "$fix" "$run" "$fall" "$valid" "$pics" >"$pics/views.log" 2>&1
"$py" "$exp/review.py" "$valid" Docs/Reports/BodySizePanel/measures_cm.csv "$pics" >"$pics/review.log" 2>&1
(cd "$pics/review" && sha256sum -c SHA256SUMS)
```

## Устройство опыта

- inputs.py сверяет входы. По связям швов объединяет совпадающие точки, для Simon включая восемь пар застёжки. Для переноса использует смещение ближайшего треугольника A в барицентрических координатах. Базовая 3D-форма уже найдена в прошлых опытах. Плоская метрика остаётся исходной.
- run.py компилирует штатный поисковый код Automation/shirt-placement.cpp и его локальную копию со вставкой expand.inl. На итерациях 160–1199 действует распределённое смещение по нормалям и вдоль изделия у манжет и низа. Нарастание и спад плавные, последние 360 итераций работают только ограничения поиска. Это геометрический приём. Действия внешней силы в ньютонах он не моделирует.
- observe.py решает для каждого вектора материала и ребра неравенство `||a + f (b − a)||² ≤ 1` при `0 ≤ f ≤ 1`. Здесь a и b нормированы на свои пределы в исходном и полностью раскрываемом вариантах. Проверка пересечений идёт на пробах внутри общего интервала. В limits.csv при пустом пересечении нижняя граница выше верхней. Все пробы записаны в trace.csv, у каждой принятой сетки сохранён хеш.
- В результатах held означает временную привязку, free означает её отсутствие во время поиска. Число в конце обозначает зазор в десятых долях мм. Для отказов основной серии повторяются пять резервных режимов. Воспроизведение проверяет число отказов и расчётов именно этого набора.
- summary.py сверяет повторяемость, повторно читает сохранённые данные и вызывает check.cpp. Внутри используется Automation/triangle-pairs.h. views.py рисует геометрию поверх нейтрального манекена, review.py собирает статическую таблицу ссылок на все изображения. probe.py использовался только для первых двух технических проб с `run.py ... pilot`. Первая версия алгоритма сохранена в каталоге первой законченной пробы.

## Данные для 8.3

В starts.csv взять строки bounded и соответствующие search, проверить file_sha256 и fixed_sha256. В position_file массив positions_m содержит координаты точек исходных деталей в метрах, welded_m содержит общие вершины в метрах. В fixed_file лежат panels и tri для двух представлений, idx переводит индексы исходных деталей в объединённые. Плоские координаты uv и пределы cap даны в сантиметрах. Длины покоя получают из uv. Связи швов с именами доступны в исходном placement.npz. Опорные цели и положения старта поиска лежат отдельно в start.npz. Восстанавливать внешнее удержание при отпускании нужно явно, текущий опыт не сохраняет напряжения и скорости. Положения с отказом в starts.csv отсутствуют.
