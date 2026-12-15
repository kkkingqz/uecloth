# 8.1 · Сборка панели Anny

[Протокол](series.md) · [Отчёт](../../Docs/Reports/BodySizePanel/README.md) · [Параметры 20 фигур](profiles.json)

Выполнять из корня проекта. Команды используют локальные входы этапов 1 и 4, стандартный экспортёр и библиотеку отображения Anny. Все расчёты этого подэтапа идут на CPU. Временные файлы и результаты сохраняются в новых UTC-каталогах. Запускать Python без оптимизации, проверки используют assert.

```bash
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 TRP_ARM_ROWS=49
export BLENDER="$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"
node="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node"
py=.venv-anny/bin/python
p=Experiments/BodySizePanel
prev="$PWD/Artifacts/GarmentTransfer/2026-12-15_18-36-14-708847Z_Teagan_A_D_F_frozen_patterns"
function body_panel_step() {
    local log
    log=$(timeout -k 5 900 "$py" "$p/$1.py" "${@:2}") || { echo "$log" >&2;return 1; }
    echo "$log" >&2
    printf '%s\n' "${log%%$'\n'*}"
}
b=$(body_panel_step export)
m=$(body_panel_step measure "$b" "$prev")
catalog=$(body_panel_step catalog "$b" "$m")
v=$(body_panel_step views "$b" "$m")
z=$(body_panel_step review "$v" "$m")
"$node" "$p/check-review.mjs" "$z/Anny-8.1/compare.html" "$v"
(cd "$z" && sha256sum -c archive.sha256 && cd Anny-8.1 && sha256sum -c SHA256SUMS)
```

По умолчанию восстанавливаем зафиксированные фигуры из profiles.json. Для независимого повтора подбора выполнить после определения функции выше следующие команды.

```bash
q=$(body_panel_step panel)
cal=$(body_panel_step calibrate "$q")
cmp "$cal/panel.json" "$p/profiles.json"
```

В panel.py экспортёр читает локальную копию параметров. В calibrate.py отклик измерен в обе стороны от A, компенсация сопутствующих сдвигов решается по восьми меркам. Остановка подбора по погрешности округлённых входов применяется только для генерации. Не использовать её как критерий посадки. В measure.py обхваты пересчитываются по исходным плоскостям и контуру талии, обхват руки извлекается из центрального сечения экспортёра. В surface.py Blender строит дерево пересечений в исходной позе. Распределение по зонам определяется по преобладающей кости треугольника.

Для этапа 8.2 использовать inputs.csv из каталога, который создаёт catalog.py. Путь avatar задан относительно корня TRP. Каждый каталог содержит свою сетку <ID>.npz и совместимые имена base.npz и A.npz. В старом интерфейсе имя A.npz фиксировано. У фигуры T оно указывает на T.npz. Идентификатор берётся из profile.txt. Сверять хеши тела, топологии и выкройки. Купальник и волосы есть только в изображениях.
