# Повторение опытов с виртуальными точками и манжетой на предплечье

[Результаты](../../Docs/Reports/VirtualContact/README.md) · [План](../../Tasks/GarmentArchitecture.md)

Запуск из корня TRP. Сохранить предыдущие каталоги. Для части UE нужны исходники движка, g++ с OpenMP и .venv-anny с NumPy. Для отдельного просмотра нужны JavaScriptCore 4.1 через системный python3 с gi, Pillow в .venv-anny и DejaVu Sans. Для Newton использовано отдельное окружение с newton 1.9.0, warp-lang 1.20.1 и NumPy 2.5.5.

Локальный каталог серии — `Artifacts/GarmentArchitecture/2026-12-15_12-55-12Z_Anny_A_Virtual_Contacts_Grain_and_Forearm_T2`. Файлы с расширением path в нём указывают на результаты отдельных запусков. Первый прогон Newton с неверной дистанцией сохранён в newton_margin_3mm. Итоговые таблицы получены из newton и каталога arm.path. В журнале newton/run.log ожидается сообщение о недоступности CUDA в сессии на CPU.

```bash
set -euo pipefail
source Automation/result-directory.sh
grid=$(realpath Artifacts/FittedShirt/2026-12-14_18-22-30Z_*)
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
m=$base/Shirts/A
g=$(realpath Artifacts/GarmentArchitecture/2026-12-15_12-35-51Z_*)
z=$(realpath Artifacts/GarmentArchitecture/2026-12-15_12-43-30Z_*)
b=$(trp_result_directory "$PWD/Artifacts/GarmentArchitecture" Anny_A_Virtual_Contacts_Grain_and_Forearm_T2)
py=.venv-anny/bin/python
./Automation/build.sh >"$b/build.log" 2>&1
./Automation/smoke.sh >"$b/smoke.log" 2>&1
./Automation/virtual-fit.sh "$b" "$z"
./Automation/virtual-motion.sh "$b" "$z"
"$py" Automation/virtual-report.py "$b" "$z" >"$b/report.log" 2>&1
"$py" Automation/virtual-cuts.py "$b" >"$b/cuts.log" 2>&1
g++ -O3 -fopenmp -std=c++17 -shared -fPIC Automation/sample-contact.cpp -o "$b/samples.so"
OMP_NUM_THREADS=10 "$py" Automation/sample-contact.py "$b" "$z" "$g" >"$b/samples.log" 2>&1
"$py" Automation/forearm-input.py "$grid/A/width-100/Anny.zones" "$m" "$b/forearm.bin" >"$b/map.log"
./Automation/tissue-bench.sh "$m/Anny.trp" -TRPForearmLayer "-TRPForearmData=$b/forearm.bin" >"$b/arm.path"
mkdir "$b/newton"
.venv-newton/bin/python -u Automation/newton-cuff.py "$z/neutral" "$b/newton" >"$b/newton/run.log" 2>&1
g++ -std=c++17 -O3 -fopenmp Automation/tube-check.cpp -o "$b/tube-check"
"$py" Automation/forearm-report.py "$b" >"$b/cuff.log" 2>&1
"$py" Automation/forearm-view.py "$b"
python3 Automation/forearm-view-test.py "$b" >"$b/view-test.log" 2>&1
"$py" Automation/forearm-plate.py "$b"
```

Контрольные файлы направлений и архивные пересечения берутся из [прошлой серии](../DirectionalFit/README.md). В журнале TRP_STOP поле step задаёт номер остановки, pose при удержании остаётся равным 90. При остановке проверяется только принятый префикс partial.raw. В этой серии ожидаются один остановленный короткий запуск и четыре длинных. Проверять failed.txt и run.log всех каталогов. Скрипт virtual-cuts.py рассчитан на полученные прерванные длинные записи. Выходные таблицы содержат десятичную точку. В shirt.csv первый подшаг и первый кадр считаются с единицы, peak_along и peak_across нормированы на допустимые коэффициенты, over_0_1pct служит только для диагностики. В cuff.csv смещения для B01 измерены на жёстком цилиндре, для предплечья на сечениях Anny. Объём получен интегрированием по длине. Числа предварительные.
