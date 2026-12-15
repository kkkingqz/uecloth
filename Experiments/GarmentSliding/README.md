# Скольжение рукава и низа кофты

[Результаты на Anny A](../../Docs/Reports/GarmentSliding/README.md) · [Интерактивные графики](../../Docs/Reports/GarmentSliding/comparison.html)

## Повторение на исходном хосте

Исходники UE и сохранённые входы [предыдущей серии](../AnnySprings/README.md). Воспроизведение через UnrealEditor с NullRHI. Архив для другого ПК не нужен.

```bash
set -euo pipefail
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
grid=$(cat "$base/grid.txt")
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
./Automation/build.sh
./Automation/smoke.sh
alt=$(./Automation/slide-fabrics.sh "$grid")
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/GarmentIntegration" Anny_A_Sleeve_and_Hem_Sliding)
echo "$out"
echo "$alt" >"$out/grid.txt"
roots=()
for group in sport stretch motion width tension iterations length repeat midlength midsport native repeatmid; do
    use=$grid
    case "$group" in length|repeat|midlength|repeatmid) use=$alt ;; esac
    code=0
    root=$(TRP_STUDY_NAME="Anny_Sliding_$group" ./Automation/combined-study.sh "$use" "$base" "$cuff" <"Experiments/GarmentSliding/$group.txt") || code=$?
    if ((code)); then
        # A limit check can fail on the world-space export after a complete run.
        last=$(tail -1 "$root/inputs.txt" | cut -d' ' -f1)
        grep -q '^limit peak and excess count ' "$root/$last/report.txt" || exit "$code"
        grep -q 'assert cap_ratio.max()' "$root/study.log" || exit "$code"
    fi
    echo "$root" >"$out/$group.path"
    roots+=("$root")
done
.venv-anny/bin/python Automation/garment-sliding.py "$grid" "${roots[@]}" >"$out/verified.csv"
python3 Automation/slide-charts.py "${roots[@]}" >"$out/comparison.html"
```

## Условия

- sport и stretch сравнивают трение 0,05 / 0,50 / 0,85 с пределами растяжения 60/40 % и 30/20 % соответственно. Первое число относится к ширине, второе к продольному направлению. Коэффициент самоконтакта Chaos действует также между участками самой одежды.
- В motion отключается дополнительная передача движения рук. В width изменяется ширина лекал. Код 94 соответствует обхвату изделия 75,2 см, 100 соответствует 80 см, 108 соответствует 86,4 см. В tension проверяются повышенная жёсткость рёбер 0,98 вместо 0,78 и отдельный режим повторной коррекции контактов. В iterations удвоено число итераций при том же шаге и числе подшагов.
- В length меняется только продольный предел материала при поперечном 60 %. Новый файл посадки готовится для каждого материала. Исходная выкройка и анимация остаются общими. repeat повторяет вариант 60/10 %. midlength и midsport добавляют трение 0,25. repeatmid повторяет опыт 60/10 % с трением 0,25.
- В native флаг TRPObserveStretch отключает послешаговую коррекцию длины рёбер только в пакетном опыте. После проверки исходной посадки результат пишется в unconstrained.raw. Траектория с таким флагом не принимается за посадку с соблюдёнными пределами. В NativeFree также выключено дополнительное следование за рукой.
- Входы сверяются по SHA256SUMS. Анализатор проверяет совпадение анимации, значения из журнала UE, исходную позу, координаты и длины рёбер. Значение status в CSV отделяет полные прогоны, диагностические проходы и ошибки проверки. Нулевое число пересечений с телом само по себе не означает успешную симуляцию.
