# Коррекция длин и контакт у горловины

[Результаты](../../Docs/Reports/NecklineContact/README.md) · [Подготовка входных данных](../SlidingGravity/README.md)

Кофта 80 см, материал length10. Для A и B используются одинаковые лекала и собственное начальное положение. Все варианты содержат контроль без контакта с кофтой. Основная проверка проводится на траектории с контактом. Режимы включаются только ключами командной строки.

- `-TRPStaticFit` завершает запись после шага 90. Входная анимация остаётся полной. До шага 60 восстанавливаются размеры лекал, на шагах 61–90 нарастает вес.
- `-TRPSweepMM` включает поиск разделяющих плоскостей на пути коррекции. Число задаёт целевой зазор в миллиметрах. Если начальный зазор мал, для пары используется до 90 % найденного начального разделения. Вариант Sweep использует 0,5 мм, Thin использует 0,02 мм. Base оставляет исходный ограничитель.
- `-TRPSweepSkin` разрешает коррекции двигать кожу в пределах её хода. Включён у Yield и Refine. Во всех опытах сама кожа подвижна во время шага Chaos.
- `-TRPSweepRefine` при активных контактах уменьшает запас укорочения с 0,8 до 0,01 % на последних 320 из 640 проходов. Включён у Fixed и Refine. Критерий приёмки ребра сохраняется.
- `-TRPTraceMotionLimit` сохраняет состояние после Chaos перед коррекцией. Принятые состояния записаны в belt.raw или partial.raw при остановке. Для незавершённого шага доступен только журнал. В первых сериях до добавления диагностики остатка в журнале нет длины отклонённого ребра.

## Повторение на хосте

```bash
set -euo pipefail
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
grid=$(realpath Artifacts/FittedShirt/2026-12-15_06-38-06Z_*)
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
./Automation/build.sh
./Automation/smoke.sh
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/GarmentIntegration" Anny_A_B_Neckline_Swept_Contact)
echo "$out"
echo "$grid" >"$out/grid.txt"
roots=()
for group in {Base,Sweep,Thin,Yield,Fixed,Refine}{A,B}; do
    code=0
    root=$(TRP_STUDY_NAME="Anny_Neckline_$group" ./Automation/combined-study.sh "$grid" "$base" "$cuff" <"Experiments/NecklineContact/$group.txt") || code=$?
    if ((code)); then
        test -s "$root/failed.txt" || exit "$code"
        grep -q 'TRP_SHIRT_LIMIT unresolved' "$root"/*/run.log || exit "$code"
    fi
    echo "$root" >"$out/$group.path"
    roots+=("$root")
done
.venv-anny/bin/python Automation/slide-load-report.py "$out" "$grid" "${roots[@]}"
```

В loading.csv поле last обозначает последний принятый шаг, stopped — первый отклонённый. Показатель rejected_ratio относится к отвергнутому состоянию. В load-steps.csv хранятся число пересекающихся пар, пиковые отношения длин к пределу и среднее опускание шести точек плеч относительно начальной посадки. В path-check.csv есть ещё семь проверок между входом и выходом каждого принятого шага нагрузки. В middle_hits считается число промежуточных положений с пересечениями, в new_skin_pairs — число новых пар самопересечения кожи с учётом шага по сравнению со входом коррекции.
