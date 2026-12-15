# Воспроизведение опытов на рукаве и горловине

[Результаты](../../Docs/Reports/ElbowMotion/README.md) · [Инструкция к просмотру](REPLAY.txt)

Каталог серии на хосте — `Artifacts/GarmentArchitecture/2026-12-15_13-11-40Z_Anny_A_Elbow_T2_Smoothing_Neckline_Newton_B03`. Каталоги расчёта кофты указаны в All.path и Mid.path. Для повторения нужны прежние артефакты, UE 5.9.0, g++ с OpenMP, окружения .venv-anny и .venv-newton из [предыдущей серии](../VirtualContact/README.md). Запускать из корня проекта.

```bash
set -euo pipefail
source Automation/result-directory.sh
o=$(trp_result_directory "$PWD/Artifacts/GarmentArchitecture" Anny_A_Elbow_T2_Smoothing_Neckline_Newton_B03)
grid=$(realpath Artifacts/FittedShirt/2026-12-14_18-22-30Z_*)
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
g=$(realpath Artifacts/GarmentArchitecture/2026-12-15_12-35-51Z_*)
z=$(realpath Artifacts/GarmentArchitecture/2026-12-15_12-43-30Z_*)
b=$(realpath Artifacts/GarmentArchitecture/2026-12-15_12-55-12Z_*)
py=.venv-anny/bin/python
nt=.venv-newton/bin/python
export OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1
./Automation/build.sh >"$o/build.log" 2>&1
./Automation/smoke.sh >"$o/smoke.log" 2>&1
"$py" Automation/elbow-input.py "$o" "$grid/A/width-100" "$base/Shirts/A" "$g" >"$o/input.log" 2>&1
"$nt" -u Automation/newton-cuff.py "$z/neutral" "$o/newton" B03_close >"$o/newton/run.log" 2>&1
"$nt" -u Automation/newton-cuff.py "$o/newton" "$o/newton" B03_A_sport >"$o/newton/anny.log" 2>&1
./Automation/elbow-tissue.sh "$o"
./Automation/elbow-tissue.sh "$o" display
./Automation/elbow-tissue.sh "$o" repeats
g++ -std=c++17 -O3 -fopenmp Automation/tube-check.cpp -o "$o/tube-check"
g++ -std=c++17 -O3 -fopenmp -fPIC -shared Automation/elbow-gap.cpp -o "$o/gaps.so"
g++ -std=c++17 -O3 -fopenmp -fPIC -shared Automation/neckline-display.cpp -o "$o/neck-display.so"
"$py" Automation/elbow-report.py "$o" "$g" "$(cat "$b/arm.path")" >"$o/metrics.log" 2>&1
"$py" Automation/elbow-display.py "$o" >"$o/elbow-display.log" 2>&1
"$py" Automation/elbow-gap.py "$o" >"$o/gaps.log" 2>&1
./Automation/neckline.sh "$o" "$z" || echo "Проверить failed.txt, полноту записей и TRP_STOP"
"$py" Automation/neckline-report.py "$o" >"$o/neck.log" 2>&1
"$py" Automation/neckline-display.py "$o" >"$o/display.log" 2>&1
"$py" Automation/elbow-view.py "$o" >"$o/preview.log" 2>&1
python3 Automation/elbow-view-test.py "$o" >"$o/js.log" 2>&1
"$py" Automation/elbow-plate.py "$o"
cp Experiments/ElbowMotion/REPLAY.txt "$o/README.txt"
(cd "$o"; sha256sum README.txt Anny-A-Elbow.{html,png} >SHA256SUMS; tar -czf "TRP-Elbow-$(basename "$o").tar.gz" README.txt SHA256SUMS Anny-A-Elbow.{html,png})
```

В серии был один ожидаемый ненулевой выход редактора у Mid, 92,8 см. Для статистики исключается последний непринятый подшаг. Проверить наличие TRP_STOP до интерпретации обрезанной записи. Таблица neck.csv включает только принятые подшаги, display.csv использует две полные записи All. Входы не изменять. При отличающемся моменте остановки сверить объём данных перед сравнением.

Для воспроизведения разброса repeats запускает жёсткий контроль под именами двух режимов без обратной связи. Для фактической серии взяты координаты ткани двух ранних повторов с жёстким коллайдером, до перевода display на чтение T0. skin_self и cloth_self считаются в кадрах, peak_pairs в парах. Интервалы slow_cross и fast_cross включают оба конца (кадры 60–210 и 240–295). Смещение края вычисляется вдоль оси предплечья между кадрами 60 и 140, 240 и 266. Значение return_mm сравнивает 600 и 60. Для D1 и D2 в csv времени нет подшагов Chaos, это воспроизведение. В gap.csv repeat_max_mm относится к наибольшему отличию координат отдельной вершины ткани от T0. В серии не настраивались подшаги на основе результатов.
