# Повторение R0 и первых проверок R1

[Отчёт](../../Docs/Reports/GarmentArchitecture/README.md) · [План](../../Tasks/GarmentArchitecture.md)

Запуск из корня TRP на хосте с исходными локальными артефактами. Нужны локальная UE 5.9, g++ с OpenMP и NumPy из .venv-anny. Контрольный набор R0 сохранён в Artifacts/GarmentArchitecture/2026-12-15_12-30-28Z_R0_Chaos_Shared_Skin_Reference. Архив содержит исходники и материалы проекта до изменения. Рядом сохранены модуль, состояние Git и указатели на исходные результаты. Ссылки в контрольных суммах рассчитаны на этот хост.

```bash
set -euo pipefail
./Automation/build.sh && ./Automation/smoke.sh
source Automation/result-directory.sh
ref=$(realpath Artifacts/GarmentArchitecture/*_R0_Chaos_Shared_Skin_Reference)
sha256sum --quiet -c "$ref/SHA256SUMS" "$ref/inputs.sha256"
out=$(trp_result_directory "$PWD/Artifacts/GarmentArchitecture" R0_Anny_A_Body_Reference)
src=$(realpath Artifacts/GarmentIntegration/2026-12-15_11-03-05Z_*/Move-A-100-sport)
g++ -std=c++17 -O3 -fopenmp Automation/skin-intersections.cpp -o "$out/inspect"
OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=8 .venv-anny/bin/python Automation/body-reference.py "$src" "$out"
grid=$(realpath Artifacts/FittedShirt/2026-12-14_18-22-30Z_*)
.venv-anny/bin/python Automation/panel-strain.py "$grid" "$out"
```

B01–B01b используют штатный путь кинематической сетки в одном объекте симуляции. Модель Anny требуется только для входа в общий стенд. Позиции и скорости манжеты пишутся в сантиметрах и сантиметрах в секунду. На каждом подшаге последовательно записаны 160 троек float32 координат, 160 троек скоростей и 160 байтов маски кандидатов. Положение оси смещено на (0,23, 0,41, 0,37) см. При разборе смещение вычитается. Снимки contact в NPZ содержат оценку ближайшей точки и внешней нормали на призме. Снимки onset содержат первое нарушение в пределах записи, включая диагностический предел удлинения 10 %.

```bash
cyl=$(./Automation/tissue-bench.sh "$(cat "$ref/reference.txt")/Full4-A-100-sport/Anny.trp" -TRPRigidCylinder)
OPENBLAS_NUM_THREADS=1 .venv-anny/bin/python Automation/rigid-cylinder.py "$cyl"
cat "$cyl/summary.csv"
```

В B02–B05 код возврата всего сценария сохраняет ошибки расчётов. При остановке по ограничителю или выходе из области сохраняется partial.raw и анализируются только полученные состояния. Проверить series.log, файлы failed.txt и run.log. Отсутствующий результат нельзя считать успешным. В первой серии два размера запускались отдельными группами, при повторении они объединены в каждом режиме.

```bash
runs=$(./Automation/rigid-garments.sh) || echo "Есть остановленные расчёты, проверь журналы"
cat "$runs/fixed.csv" "$runs/shirts.csv" "$runs/onsets.csv"
```

Для пересчёта таблиц по исходным записям без запуска UE можно скопировать в новый каталог только указатели на результаты. Скрипт обновляет файлы анализа возле траекторий, исходные траектории остаются неизменными.

```bash
runs=$(realpath Artifacts/GarmentArchitecture/2026-12-15_12-35-51Z_R1_Anny_A_Kinematic_Arm_and_Shirt_Full_Gravity)
OPENBLAS_NUM_THREADS=1 .venv-anny/bin/python Automation/rigid-shirts.py "$runs" "$grid"
```

Серия цилиндра хранится в Artifacts/GarmentArchitecture/2026-12-15_12-34-22Z_R1_Cuff_Kinematic_Cylinder_Contact_and_Radius. Для первого запуска с неактивными кинематическими гранями сохранён указатель default-collider.txt в архивном каталоге R0. Для попытки с несовместимым флагом записи сохранён trace-unsupported.path в каталоге проверок одежды. Сравнение рёбер использует пределы fit.bin, а по направлениям используется отображение плоского треугольника в пространство. В таблицах along и across приведены отношения длин к ненагруженному состоянию. Единица соответствует отсутствию растяжения. Показатель abs_cos отражает отклонение направлений от ортогональности.
