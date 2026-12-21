# V06.4 · Общая последовательность движений для V02 и V08

[Результаты](../../../Docs/Reports/VisualWardrobe/V06/V06_4/README.md) · [Перенос](../Retarget/README.md) · [Память](../MotionHistory/README.md) · [Смешивание V03.5](../ContactMotion/README.md)

## Чтение в V08

Из корня TRP на исследовательском хосте. Для получения поз, скоростей и опор нужны исходники, numpy, scipy и каталог parts. Для сверки с контрольным расчётом мягких тканей дополнительно нужен parts-run. Скрипт запускается в отдельном процессе во избежание конфликта имён старых модулей.

```bash
export PYTHONPATH="$PWD/Experiments/VisualWardrobe/MotionStream:$PWD/Artifacts/BakedWardrobe/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
.venv-anny/bin/python -B - <<'PY'
from pathlib import Path
from feed import motion, Layers
out = Path('Artifacts/VisualWardrobe/2026-12-20_17-34-24Z_V06_4_Anny_Gait_Transitions_and_Shared_Motion')
pack = out/'parts'
reader = Layers(pack, 'S', out/'parts-run')
for pose in motion(pack, 'S'):
    if pose.step in (0, 584, 585, 587, 717, 993):
        target, inertia, strong = reader.at(pose)
        print(pose.step, pose.reset, pose.support_lr, pose.velocity_mm_s[0], target.shape)
PY
```

- [feed.py](feed.py) выдаёт на шаге 1/60 с номер отсчёта, reset, признак опоры левой и правой стоп, 104 матрицы 3×4 из rest в позу в см, позиции центров суставов в мм, скорости в мм/с, угловые скорости в рад/с, ускорения в мм/с². Оси Anny, Z вверх. Производные в общих осях по прошлым отсчётам, угловая скорость через вектор вращения. На разрыве предыдущая скорость нулевая. Не дифференцировать скачок. Ключи нужны только для поиска данных.
- [MotionSequence.h](../../../Source/TRP/Private/TissueLab/MotionSequence.h) использует те же команды route.txt и пакеты формата 2401. Вызывать FSequence::Step один раз на логический шаг. reset запускает FModel::Start, continue меняет источник поз без обнуления FDrive. На первом кадре новой части нет лишнего шага. Граница задаётся до шага. Изменение направления, обычная остановка и перенос веса не разрывают историю. Начало маршрута обязательно с reset. Длинные записи режутся на части до 5 000 кадров. В маршруте можно повторно сослаться на уже загруженную часть.
- [MotionSequence.cpp](../../../Source/TRP/Private/TissueLab/MotionSequence.cpp) измеряет FModel и при -TRPStreamLayers пишет диагностический файл на фигуру в формате V03.5. Для обычного расчёта UE этот файл не нужен. Layers.at проверяет матрицы. Возвращает три массива [68558,3] в мм. target уже содержит прямую коррекцию и осадку. inertia и strong — альтернативные добавки относительно target. Свободная поверхность равна target + inertia. В V08 подавление, ограничение и увлечение применять к добавке, давление объединять по всем вещам. Не добавлять осадку второй раз. Историю контакта и реакцию ткани при разрыве ещё нужно проверить.
- Файлы *.rig.npz содержат labels, parents, heads_cm и rate. support.npz адресуется ключом части и хранит две булевы колонки L/R. При перестановке частей менять только маршрут. Для нового ресурса нужны его движения, отметки опоры и команды перехода. При смене тела нужны собственные скелет, карты и веса. Для нового изделия этот пакет не меняется.

## Повторение

Команды рассчитаны на UE 5.9 Linux, .venv-anny, локальные архивы из списка входов, g++ и OpenMP. Требуется около 8 ГиБ диагностического места. [run.sh](run.sh) печатает путь к новой серии. В конце run.log должно быть complete.

```bash
set -euo pipefail
lab=Experiments/VisualWardrobe/MotionStream
report=Docs/Reports/VisualWardrobe/V06/V06_4
sha256sum --quiet -c "$report/inputs.sha256"
"$lab/run.sh"
```

Для проверки ранее сохранённых результатов без редактора из корня TRP.

```bash
set -euo pipefail
report="$PWD/Docs/Reports/VisualWardrobe/V06/V06_4"
out="$PWD/Artifacts/VisualWardrobe/2026-12-20_17-34-24Z_V06_4_Anny_Gait_Transitions_and_Shared_Motion"
(cd "$out" && sha256sum --quiet -c "$report/outputs.sha256")
for pass in check repeat; do
    (cd "$out/$pass" && sha256sum --quiet -c "$report/results.sha256")
done
```

## Изменение набора

1. [author.py](author.py) задаёт движения на S. Для совместимого источника предоставить локальные повороты в общих осях привязки, перемещение корня в см и опору по обеим ногам. В этой серии обе лодыжки имеют пространственную цель на земле и в полёте. В motion.bin задан вес позиционного управления 1. Опора описывает другую величину. При произвольном наклоне стопы проверить веса по [V06.1](../Retarget/README.md).
2. Смежные отрезки здесь образуют заранее согласованное движение. segments.csv задаёт диапазоны и reset. Обновить опорные участки анализа [gait.py](gait.py) при изменении постановки ходьбы. Тестовая выборка native задана посередине каждого отрезка. Параметры скелета и матрицы одинаковы для всех вещей.
3. [stream.py](stream.py) берёт guided из UE, статический префикс V02.5 и записывает parts, whole, alias. Только parts снабжён метаданными для Python. Два остальных каталога нужны для проверки независимости от разбиения и идентификаторов. [evaluate.sh](evaluate.sh) дополнительно инвертирует правила на стыках в control. [jump.py](jump.py) и [jump.sh](jump.sh) проверяют локальный скачок и отказ при отсутствии начального reset.
4. [review.py](review.py) сверяет CRC32 каждого слоя, отдельные матрицы и результаты сложения на всех шагах. [surfaces.py](surfaces.py) проверяет контакты с собственной Reserve и самопересечения в середине и конце каждого отрезка. Файлы результатов и сырые слои остаются вне Git.
