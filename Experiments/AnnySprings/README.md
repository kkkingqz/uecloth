# Пружины кожи и нагрузка на плечи Anny A

[Результаты и ограничения](../../Docs/Reports/AnnySprings/README.md). Стенд использует подготовленные данные [совместной серии А и Б](../CombinedFit/README.md) и локальный UnrealEditor с NullRHI.

## Повторение на исходном хосте

```bash
set -euo pipefail
base=$(realpath Artifacts/FittedShirt/2026-12-14_19-36-05Z_*)
grid=$(cat "$base/grid.txt")
cuff=$(cat Artifacts/SkinVolume/2026-12-14_19-51-59Z_*/base.txt)
demo=$(realpath Artifacts/GarmentIntegration/2026-12-14_20-28-27Z_*)
./Automation/build.sh
./Automation/smoke.sh
./Automation/tissue-preview.sh "$demo"
source Automation/result-directory.sh
out=$(trp_result_directory "$PWD/Artifacts/TissuePhysics" Anny_Skin_Springs_and_Shoulder_Load)
echo "$out"
roots=()
for group in bands shirt direction repeat weight support combined cadence margin trace coupled coupledlate; do
    code=0
    root=$(TRP_STUDY_NAME="Anny_Springs_$group" ./Automation/combined-study.sh "$grid" "$base" "$cuff" <"Experiments/AnnySprings/$group.txt") || code=$?
    if ((code)); then
        test -s "$root/failed.txt" || exit "$code"
        cat "$root/failed.txt"
    fi
    echo "$root" > "$out/$group.path"
    roots+=("$root")
done
.venv-anny/bin/python Automation/tissue-report.py "${roots[@]}" > "$out/results.csv"
.venv-anny/bin/python Automation/spring-report.py "${roots[@]}" > "$out/displacement.csv"
```

Серия с гравитацией допускает досрочную остановку. Файл failed.txt перечисляет её случаи. Для анализа требуются сохранённые состояния до остановки и запись TRP_SHIRT_LIMIT unresolved. При иной ошибке разбор прерывается. Для полного прохода проверяются контрольные суммы файлов, завершение редактора и 720 строк датчиков обоих расчётов.

## Что меняется

- В bands, shirt и direction сравниваются одиночная пружина по нормали, тройка с двумя наклонными связями и контроль без пружин. В repeat повторён режим AngledStop. K обозначает значение параметра жёсткости Chaos. Единицы и соответствие реальным тканям тела не калибровались.
- В weight меняется момент включения силы тяжести. В support шесть вершин из support_ids связаны с кинематическими точками у плеч. Временные связи ослабевают с 61-го шага и отключаются на 90-м. В combined вес включён при трёх пружинах кожи и Backstop. В cadence четыре отдельных шага решателя заменяют четыре внутренних подшага за то же время. В margin толщина контакта каждого слоя увеличена с 2 до 3,5 мм.
- В trace, coupled и coupledlate сохраняются первые 91 состояние до применения ограничителя растяжения. Шаг 0 общий для обоих файлов. Для остальных берётся вход ограничителя из последнего обновления Chaos. В этих режимах за шаг выполняется один вызов обновления. В coupled и coupledlate при ограничении растяжения включена повторная коррекция по найденным Chaos парам контакта.
- В локальной сцене кнопка «Пружины» перебирает четыре комбинации направления и K и отключает пружины на пятом нажатии. Backstop, плотность и порядок слоёв задаются отдельно. Выбор ручной внутренней сетки отключает пружины. При переключении на пружины сетка выключается. Временные и постоянные связи на плечах остаются только в исследовательском запуске.
