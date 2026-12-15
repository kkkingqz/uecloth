# Движение Teagan на Anny A · Этап 3

[Протокол и дополнения](series.md) · [Результаты](../../Docs/Reports/HybridCloth/README.md) · [Контроль этапа 2](../StockCloth/README.md)

Локальный исследовательский режим `-TRPHybrid` модуля TRPCylinder, UE 5.9.0 на Linux x86-64, Blender 5.3.0, NumPy и Pillow из .venv-anny, g++ и DejaVu Sans. Перенос, интерполяция и локальные пружины работают в C++ в игровом мире редактора без графики. Шаг фиксирован на 60 Гц. Входы бинарные, только для локальных опытов. Кэш содержит исходную посадку, веса, соседей, привязку видимых вершин, области действия, зазоры и поправки. Сценарии с матрицами и углами хранятся отдельно. Параметры зависят от системы координат Anny. За пределы положительных углов тестового диапазона интерполяция не продолжается.

## Воспроизведение из корня проекта

Для повторного запуска можно использовать приведённые пути. При создании новых кэшей подставить напечатанные имена. Контроль общей траектории взят из serial/sources.csv этапа 2. Повторная подготовка старых входов описана в инструкциях этапов 1 и 2.

```bash
export BLENDER="$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"
p=Experiments/HybridCloth
a=Artifacts/HybridCloth
base=Artifacts/GarmentFitting/2026-12-15_17-28-32-660187248Z_Stage1_Anny_A_Teagan_Simon
sc=Artifacts/StockCloth/2026-12-15_17-36-30-064308051Z_Anny_A_Teagan_32_34_scenario
bd=Artifacts/StockCloth/2026-12-15_17-43-04-030323493Z_Anny_A_full_body_check
./Automation/build.sh
./Automation/smoke.sh
"$p/bake.sh" "$sc" "$base/avatar" raw
"$p/bake.sh" "$sc" "$base/avatar" pose
raw="$a/2026-12-15_18-15-08-795823883Z_Anny_A_Teagan_pose_cache"
pose="$a/2026-12-15_18-17-34-696333524Z_Anny_A_Teagan_pose_cache"
"$p/series.sh" "$raw" "$sc" "$bd" skin raw
"$p/series.sh" "$pose" "$sc" "$bd" pose
"$p/series.sh" "$raw" "$sc" "$bd" slide fixed smooth
"$p/series.sh" "$pose" "$sc" "$bd" glide
"$p/control.sh" "$raw" "$sc"
for size in 32 34;do
    for rate in 0.15 1;do
        "$p/independent.sh" "$base" "$sc" "$bd" "$size" "$rate"
    done
done
"$p/report.sh" "$raw" "$sc" "$bd"
```

Каждый вызов series.sh запускает размеры последовательно, выполняет измерения неизменённой программой StockCloth/measure.py и сохраняет самостоятельные папки UE и диагностики. Профили не включают проверку, запись и CRC видимых вершин. Движение воспроизводится из матриц скелета. Геометрия тела вычисляется отдельно программой StockCloth/body.py. Для Chaos передаётся та же последовательность матриц. Базовые настройки и сборка временного ассета остаются от этапа 2.

Сводка выбирает последние законченные записи каждой комбинации в Artifacts/HybridCloth, исключает предварительные запуски B2 с шагом на кадре 0. Для независимого воспроизведения выбирается последняя полная запись на размер и масштаб времени. Исходная серия перечислена в sources.csv и independent.csv. Контрольные суммы логов консоли UE могут меняться из-за завершения службы трассировки. check.py допускает расхождение исключительно у console.log и пишет фактическую сумму в verified.sha256. Проверка повторяется из корня проекта командой sha256sum -c для этого файла.

Отдельные пробы зазора и запись для просмотра выполняются следующими командами. Для контакта в коротком цикле указать последние каталоги fixed_100steps, для общего движения — каталоги первого повтора по таблице источников, включая все режимы от соответствующего кэша. В contact.csv объединены строки диагностик без повторных заголовков. Изменения состояния на коротком цикле измерены каждый кадр, на общем сценарии только между перечисленными кадрами.

```bash
"$p/probe.sh" "$raw" "$raw" cycles "$a"/2026-12-15_18-24-*Z_paths_*_fixed_100steps
"$p/probe.sh" "$raw" "$bd" primary "$a"/*Z_common_*_{raw,slide,smooth}_720steps "$a"/2026-12-15_18-24-*Z_common_*_fixed_720steps
"$p/probe.sh" "$pose" "$bd" alternative "$a"/*Z_common_*_{pose,glide}_720steps
out="$a/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_32_34_review"
"$p/review.sh" "$out" "$sc" "$bd" "$a" pre
"$p/review.sh" "$out" "$sc" "$bd" "$a" finish
"$p/review.sh" "$out" "$raw" "$raw" "$a" paths
.venv-anny/bin/python "$p/pack_review.py" "$out"
```

Локальная сводка с полными путями и контрольными суммами находится в `Artifacts/HybridCloth/2026-12-15_18-28-58-148382987Z_Anny_A_Teagan_stage_three`. Для сохранённых в Git таблиц входы не менялись. При подготовке архива обзорные листы локтя отдельно пересчитаны с задним ракурсом 146°, чтобы корпус не заслонял рукав. Текущий review.py уже использует его.
