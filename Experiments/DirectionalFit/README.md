# Повторение проверки направлений материала и манжеты T1

[Результаты](../../Docs/Reports/DirectionalFit/README.md) · [План](../../Tasks/GarmentArchitecture.md)

Из корня TRP. Нужны исходные артефакты на хосте, .venv-anny с NumPy и Warp 1.20.1, g++ и OpenMP. Команды создают новые каталоги.

```bash
set -euo pipefail
source Automation/result-directory.sh
old=$(realpath Artifacts/FittedShirt/2026-12-14_18-22-30Z_*)
arm=$(realpath Artifacts/GarmentArchitecture/2026-12-15_12-35-51Z_*)
out=$(trp_result_directory "$PWD/Artifacts/GarmentArchitecture" Directional_Fit_Anny_A_to_E_and_T1_Cuff)
./Automation/directional-grid.sh "$old" "$out"
py=.venv-anny/bin/python
export OPENBLAS_NUM_THREADS=1
"$py" Automation/panel-strain.py "$out/grid" "$out"
./Automation/build.sh && ./Automation/smoke.sh
./Automation/directional-series.sh "$out" >"$out/series.log" 2>&1 || echo "Проверить остановки и полноту записей"
./Automation/fit-bending-control.sh "$out" >"$out/bending.log" 2>&1
"$py" Automation/fit-bending-report.py "$out"
"$py" Automation/fit-onset.py "$out"
"$py" Automation/warp-replay.py "$out"
"$py" Automation/t1-response.py "$out"
"$py" Automation/neutral-garments.py "$out" "$arm"
```

Основная серия сохраняет ошибки расчётов. В исходной записи все восемь прогонов кофт остановлены, но первые 240 подшагов и принятые кадры записаны полностью. Проверить run.log в каталогах по указателям *.path. Скрипты локализации ориентированы на наблюдавшиеся проколы в окне посадки. Для новых вариантов без пересечений в этом окне или с более ранней остановкой нужен отдельный разбор. Проверка швов, тел и материалов в исходной серии выполнена по копиям старой сетки. В grid.csv отчёта приведено сопоставление статусов старых и новых fit.json по фигуре, размеру и материалу.

Основная запись в Artifacts/GarmentArchitecture/2026-12-15_12-43-30Z_Directional_Fit_Anny_A_to_E_and_T1_Cuff. Каталог replay содержит локальные пары треугольников с позициями в метрах, скоростями после вызова Chaos в м/с, номерами граней, координатами выкройки и шагом. Индексы начинаются с нуля. В xyz_m первые три точки каждой пары относятся к телу. В neutral хранятся входы для внешних опытов и manifest.json с контрольными суммами. Координаты заданы в локальных осях исходных стендов. В B01 и B03 исходное состояние ткани задаёт rest_m. Для B03 экспортирована траектория руки с частотой 60 Гц. В B04 использовать panel_m с panel_tri и weld. Начальная форма cloth_m уже натянута. Эти данные ещё требуют адаптера и калибровки материала для конкретного внешнего решателя.
