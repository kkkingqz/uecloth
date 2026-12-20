# V04.3 · Критические мерки и опорные состояния размера L

[Выводы и таблицы](../../../Docs/Reports/VisualWardrobe/V04/V04_3/README.md) · [перенос V04.2](../GarmentTransfer/README.md) · [ресурс V04.1](../PatternResource/README.md)

## Повторение из корня проекта

Нужны локальные данные UE1.3, V01.4 и V04.1 с датами из скриптов, библиотеки из UE1.3/S/libs, .venv-anny, g++ с OpenMP. Для повторения измерений используем готовые семь запусков. Для новой физической записи вместо присваивания direct выполнить `direct=$("$d/direct.sh")` в среде [SF7](../../BakedWardrobe/SideFX/PatternShowcase/environment.sh). Все команды печатают пути или пишут в локальные логи, большие массивы в Git не добавлять.

```bash
set -e
d=Experiments/VisualWardrobe/FitMeasures
direct=$PWD/Artifacts/VisualWardrobe/2026-12-20_15-38-51Z_V04_3_Anny_Mid_Wide_Deep_L_Vellum_Stand
out=$("$d/run.sh" "$direct")
"$d/review.sh" "$out" "$direct"
"$d/fabrics.sh" "$out" "$direct"
for sub in . review fabrics
do
    grep -x complete "$out/$sub/run.log"
    (cd "$out/$sub/primary" && sha256sum --quiet -c ../results.sha256)
done
```

Для сверки исходной серии присвоить out путь из отчёта. Суммы captures.sha256 в Git даны относительно direct, states.sha256 относительно out, results.sha256 относительно out/primary, review.sha256 и fabrics.sha256 относительно соответствующих подкаталогов primary. Первичные inputs.sha256 локальны и содержат абсолютные пути. При новом расчёте Vellum времена, контрольные суммы и положения могут отличаться. Проверка primary и repeat повторяет обработку одних и тех же физических данных.

## Ход обработки

* [prepare.py](prepare.py) адаптирует Mid, Wide, Deep. Служебный slot/B указывает на собственные данные профиля V01.4 для совместимости со старым SF7. Реальное имя берём из profile. Используется общая топология S, свои нейтраль, Reserve, stand, веса, глубины и подвижность. Масштаб массы получен взвешиванием региональных scale. По 256 ближайшим точкам S и регулятору 15 мм меняется только стартовая оболочка одежды. Проверяются пары треугольников на старте, затем [direct.sh](direct.sh) последовательно считает семь стоек. Разрешён перезапуск в том же локальном каталоге с неизменными входами, готовые trajectory.npz пропускаются. При сбое проверить exit.json и логи.
* [series.py](series.py) вызывает [snapshot.py](snapshot.py). На кадре 121 совмещены ткань и тело того же запуска с принятой в SF7 обработкой рук до 6 мм. Для архивных записей сверяются оба хеша с V04.1. Для новых проверяются конечность координат, размер, настройки давления, самоконтакт, коды завершения и неизменность всех полей ресурса кроме start. Вариант run.sh с аргументом --follow после direct допускает ожидание активных расчётов после подготовки трёх профилей.
* [measures.py](measures.py) снимает размеры в мм, включая два разных способа измерить обхват. Суффикс path означает длину контура, без него берётся периметр выпуклой оболочки. diag на теле и front_diagonal на выкройке имеют разные ориентиры. Сравнивать длину одной линии изделия до и после переноса, не вычитать из неё длину диагонали тела.
* [compare.py](compare.py) выбирает доноров по нейтрали, строит перенос V04.2 и только после выбора открывает одежду цели для измерений. В comparison.csv raw как колонка означает вес второго донора до ограничения, weight и third применяются к b и c, для a остаётся 1 − weight − third. miss — среднее по группам квадратическое отклонение в логарифмах длин с извлечением корня. stage=raw означает форму до геометрической правки. Сводки строятся [review.py](review.py), [sections_cost.py](sections_cost.py) и [fabrics.py](fabrics.py).
* При добавлении фасона проверить разметку V04.1, имена деталей и направления обхода кромок в sew_paths, опоры и группы в groups, списки CODES, jobspec, проверочные количества и пути в скриптах. Для рукавов, отдельных бретелей и сложных поясов нужны свои пути. Сценарий исследования жёстко задаёт серию, производственного импортёра здесь нет.

## Чтение для V04.4

В out/states лежат пары skin и cloth в мм. В out/review/primary компактные записи содержат все позиции одежды и только изменённые позиции тела в метрах float32. Нужен исходный rig.npz того же профиля. В out/primary сохранены кандидаты shape2, all, triangle и with_mid, когда они применимы. Порядок направлений в ratios и work_ratio — основа, уток, две косые. Коэффициент 1.02 соответствует удлинению на 2%. Знаковое расстояние gap_mm рассчитано до нейтральной поверхности. У кандидата нет собственного нового расчёта давления.

```python
from pathlib import Path
import numpy as np
root = Path('Artifacts/VisualWardrobe')
direct = root / '2026-12-20_15-38-51Z_V04_3_Anny_Mid_Wide_Deep_L_Vellum_Stand'
out = root / '2026-12-20_15-44-47Z_V04_3_L_Critical_Measures_and_Sparse_States'
with np.load(direct / 'Mid/rig.npz') as rig, np.load(out / 'review/primary/W30_Mid.npz') as state:
    skin_m = (rig['vertices_cm'] / 100).astype('f')
    skin_m[state['ids']] = state['skin_m']
    cloth_m = state['cloth_m']
with np.load(out / 'fabrics/primary/W30_Mid_catalog.npz') as fit:
    over = (fit['ratios'] > fit['work_ratio']).any(axis=1)
    candidate_m = fit['xyz_mm'] * .001
```
