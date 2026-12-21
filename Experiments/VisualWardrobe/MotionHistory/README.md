# V06.3 · История при одинаковой позе

[Отчёт и таблицы](../../../Docs/Reports/VisualWardrobe/V06/V06_3/README.md) · [базовая пружина UE](../../../Source/TRP/Private/TissueLab/TissueModel.cpp) · [съём показаний](../../../Source/TRP/Private/TissueLab/TissueHistory.cpp)

## Повторение

На Linux-хосте из корня TRP. Требуются локальные архивы из списка inputs.sha256, .venv-anny с окружением UE1.3, собранный UE 5.9 и около 4 ГиБ для результатов. Нужные каталоги перечислены в [run.sh](run.sh). Для точного повторения исходников использовать ревизию закрытия V06.3.

```bash
report=Docs/Reports/VisualWardrobe/V06/V06_3
sha256sum --quiet -c "$report/inputs.sha256"
Experiments/VisualWardrobe/MotionHistory/run.sh
```

Скрипт печатает новый путь в Artifacts/VisualWardrobe. В run.log последней строкой должно быть complete. Скрипт запускает сборку редакторного модуля, smoke и два чтения в UnrealEditor с NullRHI. Из V02.5 берутся готовая фигура, карты и старый скелетный клип motion. Из V06.1 берутся только матрицы guided. Данные P1.6 и тела Vellum в UE не подаются. Никакой новой симуляции Houdini.

Для проверки уже выполненных опытов и повторного анализа из корня проекта можно выполнить следующие команды.

```bash
set -euo pipefail
lab=Experiments/VisualWardrobe
vw="$PWD/Artifacts/VisualWardrobe"
bw="$PWD/Artifacts/BakedWardrobe"
o="$vw/2026-12-20_17-22-43Z_V06_3_Anny_SBT_Pose_Speed_and_Motion_History"
ref="$vw/2026-12-20_11-14-09Z_V02_1_Bare_B_S_T_Gravity_and_Inertia"
p16="$bw/2026-12-19_14-52-05Z_P1_6_Tee_A01_External_Caches_UE"
report="$PWD/Docs/Reports/VisualWardrobe/V06/V06_3"
(cd "$o" && sha256sum --quiet -c "$report/results.sha256")
(cd "$o/repeat" && sha256sum --quiet -c ../checks.sha256)
export PYTHONPATH="$bw/2026-12-19_16-11-55Z_UE1_3_Anny_B_S_T_Five_Garments/S/libs"
temp=$(mktemp -d "$o/review.XXXXXXXX")
.venv-anny/bin/python -B "$lab/MotionHistory/review.py" "$o" "$ref" "$p16" "$temp/tables"
diff -r "$o/final" "$temp/tables"
```

Для отдельной проверки обычной перемотки V02.5 использовать новый каталог результатов внутри temp.

```bash
v="$vw/2026-12-20_13-03-24Z_V02_5_Frame_Pacing_and_New_Motion"
"$lab/TissueLab/editor.sh" "$v/pack" timing "$temp/timing" >"$temp/timing.log" 2>&1
(cd "$temp/timing" && sha256sum -c "$v/full.sha256")
```

## Что записано

- [prepare.py](prepare.py) копирует статический префикс пакета 2401 и заменяет список клипов. Оси и единицы совпадают с V06.2. Для каждого тела список .txt задаёт имя клипа, кадр от нуля и признак проверки перемотки. Пары .csv связывают кадры независимо от их порядка при чтении. Регуляторы и драйверы не получают эти метки.
- [evaluate.sh](evaluate.sh) включает -TRPTissueHistory в отдельном режиме проверки TissueLab. В check и repeat один файл .bin на тело и режим. Little-endian float32 в см, форма [отсчёты из .txt, 2, 26767, 3]. Слой 0 содержит полную поправку к исправленному скелетному телу, слой 1 сохраняет только осадку при нулевой амплитуде. Оба получены при одном состоянии пружины. Файл .csv содержит ошибки перезапуска и CRC32 скелетной поверхности. При полном повторе максимальная разность поправок проверяется до округления. Возврат к обычной истории выполняется после каждого блока проверок.
- [review.py](review.py) пересчитывает совпадающий отрезок по всем 104 костям. matched включает сам кадр, steps обозначает число переходов. В pairs.csv столбцы a,i и b,j задают клипы и кадры, body задаёт фигуру. Скорости и ускорения относятся к вертикальному переносу корня. У поворота торса корень неподвижен. Для классификации движения сравниваются матрицы целиком. chest_z_mm — среднее по Z второй поверхности минус первая. Остальные региональные столбцы — RMS длины разности, peak_mm — максимум по вершинам. В summary.csv индексы соответствуют максимуму общего RMS, региональные максимумы могут приходиться на другие кадры.
- В archive.csv drive_suffix ограничен числом matched. Для каждого шага дополнительно сравниваются индекс цели, все значения acc и флаг tail из V02.1. Это проверка входов, внутренние состояния решателей не читаются. В restarts.csv steps = −1 означает весь клип с начала. В windows.csv common оставляет одну и ту же выборку для всех длин истории.
