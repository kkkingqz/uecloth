# Скольжение и включение веса на Anny A–E

[Отчёт](../../Docs/Reports/SlidingGravity/README.md). Сценарии работают на хосте через локальный UnrealEditor без графики. Входные данные те же, что в [опытах со скольжением](../GarmentSliding/README.md). Сборка для второго ПК не нужна.

```bash
set -euo pipefail
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
grid=$(cat "$base/grid.txt")
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
./Automation/build.sh
./Automation/smoke.sh
cuts=$(./Automation/sliding-gravity-grid.sh "$grid")
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/GarmentIntegration" Anny_A_to_E_Gravity_and_Sliding)
echo "$out"
echo "$cuts" >"$out/all.txt"
roots=()
for group in Ramp Repeat Settled Other Unloaded SizeA108 SizeA116 SizeB94 SizeC116 SizeD116 ZeroA100 ZeroA108 ZeroA116 ZeroB94 ZeroC116 ZeroD116 Native; do
    code=0
    root=$(TRP_STUDY_NAME="Anny_Standard_Shirt_Load_$group" ./Automation/combined-study.sh "$cuts" "$base" "$cuff" <"Experiments/SlidingGravity/$group.txt") || code=$?
    if ((code)); then
        test -s "$root/failed.txt" || exit "$code"
        grep -q 'TRP_SHIRT_LIMIT unresolved' "$root"/*/run.log || exit "$code"
    fi
    echo "$root" >"$out/$group.path"
    roots+=("$root")
done
.venv-anny/bin/python Automation/slide-load-report.py "$out" "$cuts" "${roots[@]}"
```

Для каждого размера проверяется идентичность плоских лекал, исходной формы для расчёта жёсткости, швов и топологии кофты на пяти фигурах. Начальное положение на теле готовится отдельно. В расчёт движения включены сочетания со статусом ready.

- Ramp и Repeat используют кофту 80 см на A, Other ту же кофту на B. В этих опытах и в Size вес нарастает с шага 61 до 90. В Settled начало смещено на 30 шагов. Анимация тела во всех вариантах одна, поэтому в Settled начало нагрузки совпадает с началом движения.
- Zero и Unloaded обозначают отдельные опыты с надетой кофтой без гравитации. Дополнительно у каждого запуска есть собственная контрольная траектория кожи без контакта с одеждой.
- TRPTraceMotionLimit записывает вход ограничителя на каждом завершённом шаге. Это расширенная версия TRPTraceLimit, который по-прежнему пишет только посадку. Обе записи включают исходное положение. При остановке сравниваются before-limit.raw и partial.raw до последнего удачного шага. Для полного цикла используются before-limit.raw и belt.raw.
- Native отключает коррекцию предельных длин только в диагностическом прогоне. Его результат unconstrained.raw не имеет отдельного состояния до проекции. Максимальное отношение длины к пределу измеряется для всех вариантов.
- Анализатор формирует placements.csv, loading.csv и покадровый load-steps.csv в каждом каталоге опыта. Значения first_pre и first_post дают первые шаги пересечения в двух последовательностях. Числа pre_pairs и post_pairs относятся к одному и тому же шагу первого прокола после коррекции. Отрицательный dz_mm означает движение вниз. В поле corner_pairs посчитаны пары, у которых треугольник кофты содержит хотя бы один конец плечевого шва у горловины. Координаты site относятся к центру первой затронутой грани кожи в исходной позе.
