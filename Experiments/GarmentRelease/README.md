# 8.3 · Отпускание и сдавливание в Chaos Cloth

[Результаты](../../Docs/Reports/GarmentRelease/README.md) · [Протокол](series.md) · [Подготовка исходных форм](../GarmentOpening/README.md)

Локальный стенд UnrealEditor Linux. Входные файлы остались на хосте вместе с данными 8.1 и 8.2. Нужны проект, локальный UE, Blender и окружение .venv-anny. Входы и выходы исследовательские. Запускать в Bash из корня TRP. Для менее мощного хоста можно уменьшить число одновременных запусков. Для воспроизведения всей выборки оставить 16 задач и 330 шагов.

## Получение записей

```bash
set -eo pipefail
source Experiments/GarmentOpening/paths.sh
e=Experiments/GarmentRelease
out="$PWD/Artifacts/GarmentRelease"
log=$(trp_result_directory "$out" Chaos_release_driver)
./Automation/build.sh
./Automation/smoke.sh
"$e/run.sh" pilot >"$log/pilot.log" 2>&1
pilot=$(head -1 "$log/pilot.log")
"$py" "$e/validate.py" "$pilot" >"$log/verify.log"
"$e/run.sh" pairs >"$log/pairs.log" 2>&1
main=$(head -1 "$log/pairs.log")
"$e/run.sh" depth8 >"$log/depth.log" 2>&1
depth=$(head -1 "$log/depth.log")
```

run.sh сохраняет имена входов, протокол, исходники расчёта, аргументы, хеш модуля, логи и записи. Вариант depth8 повторяет фактически сделанную выборку. Вариант depth рассчитан на более широкий опыт, его не запускали. Диагностика ниже рассчитана на фактическую выборку. Для запуска подтверждения на уже готовых записях достаточно задать main и depth по отчёту.

## Измерение

```bash
old="$PWD/Artifacts/GarmentOpening"
fix="$old/2026-12-15_21-04-23Z_Anny_Teagan_Simon_fixed_seams"
fallback="$old/2026-12-15_21-10-30-140627Z_Teagan_Simon_fallback"
pre=$(trp_result_directory "$out" Teagan_Simon_eight_unresolved_static_compression)
opening_blender "$e/precompress.py" "$fix" "$fallback/held30" Docs/Reports/GarmentOpening/comparison.csv "$pre" >"$pre/check.log" 2>&1
diag=$(trp_result_directory "$out" Chaos_contact_diagnostics)
g++ -O3 -std=c++17 -fPIC -shared -IAutomation "$e/contacts.cpp" -o "$diag/contacts.so" >"$diag/gcc.log" 2>&1
timeout 2300 "$py" "$e/analyze.py" "$main" "$diag/pairs" "$diag/contacts.so" 5 >"$diag/pairs.log" 2>&1
opening_blender "$e/ends.py" "$main" "$diag/ends" >"$diag/ends.log" 2>&1
timeout 2300 "$py" "$e/analyze.py" "$depth" "$diag/depth" "$diag/contacts.so" 10 >"$diag/depth.log" 2>&1
opening_blender "$e/ends.py" "$depth" "$diag/ends_depth" >"$diag/ends-depth.log" 2>&1
result=$(trp_result_directory "$out" Teagan_Simon_release_tables)
"$py" "$e/tables.py" "$main" "$depth" "$diag" "$pre" "$result" >"$result/tables.log" 2>&1
"$py" "$e/volume.py" "$main" "$depth" "$result" >"$result/volume.log" 2>&1
"$py" "$e/check.py" "$result" "$diag" "$pre" >"$result/check.log" 2>&1
"$py" "$e/compare_depth.py" "$result"
```

В сессии обработка начиналась до конца расчётов, по готовности каждой записи. Скрипты анализируют завершённые записи по наличию их временных рядов CSV. Можно продолжить прерванную обработку с тем же каталогом назначения. Для пересчёта после изменений в диагностике нужен новый каталог.

## Листы просмотра

```bash
pics=$(trp_result_directory "$out" Anny_release_static_views_and_details)
g++ -O3 -std=c++17 -fPIC -shared Experiments/StockCloth/raster.cpp -o "$pics/raster.so" >"$pics/gcc.log" 2>&1
"$py" "$e/views.py" "$main" "$depth" "$diag" "$pics" >"$pics/views.log" 2>&1
"$py" "$e/sections.py" "$main" "$depth" "$pics/review" >"$pics/sections.log" 2>&1
"$py" "$e/review.py" "$pics" "$result" >"$pics/review.log" 2>&1
(cd "$pics/review" && sha256sum -c SHA256SUMS)
```

## Форматы

- `cases.txt` перечисляет ключ исходной геометрии, режим и имя записи. Входной .bin содержит четыре int32 с числами вершин ткани и тела, числом граней тела и ткани. Далее координаты ткани и тела float32 в см, индексы треугольников тела и ткани, пары координат лекала на углах граней в сантиметрах. Для Chaos у треугольников меняется порядок углов 1 и 2. Объединение швов в 3D сохраняется. Данные T1 и диагностики остаются в порядке Anny.
- Входной .skin содержит числа вершин и активных граней тела, связей и граней одежды. Далее два поля предельных глубин в см, активные грани, ориентированные рёбра, грани ткани и обратные матрицы лекала. Вершины кожи с нулевой глубиной не двигаются.
- Выходной .bin состоит из 331 кадров float32 без заголовка. Сначала позиции ткани в см. Для режимов 1–3 следуют глубины вдавливания в см на всех вершинах тела. Проверяем совпадение заданной поверхности с кинематическими частицами решателя. Начальная форма и признак mode определяют размеры в validate.py.
- В диагностических .npz поле frames содержит по кадрам число пар с телом, площадь задетых граней по лекалу в см², выборочную глубину прокола в мм, пары ткани, новые пары кожи, развороты кожи более 90°, исходные пары кожи, индекс самой глубоко задетой грани ткани и на последнем кадре число пар с подставленной жёсткой кожей. Значение −1 в последних двух полях означает отсутствие данных. При повторной проверке в Blender берутся сохранённые конечные координаты каждого повтора.
- В итоговых таблицах расстояния в мм, углы в градусах, отношения длин безразмерные. peak нормирован на предел 8.2, warp и weft на покой. Число at_cap считает вершины на положительном пределе сжатия. above_3mm_cm2 использует исходную площадь граней со средней глубиной более 3 мм. Это описание распределения, не порог приёмки. Оценка потерянного объёма берёт разность ориентированных объёмов тела по затронутым треугольникам. Остальные грани сократились бы при вычитании.
