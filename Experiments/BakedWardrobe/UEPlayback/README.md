# UE1.0 · Воспроизведение парных поверхностей SF7

[План UE1](../../../Tasks/UE1.md) · [Источник W49](../SideFX/PatternShowcase/README.md) · [Результат](../../../Docs/Reports/BakedWardrobe/UE1_0/README.md)

## Запуск на этом хосте

Из корня проекта в Bash после подготовки данных. При первом запуске на новом рабочем месте понадобится собрать модуль и сгенерировать материал по инструкции ниже.

```bash
Experiments/BakedWardrobe/UEPlayback/editor.sh \
  "$PWD/Artifacts/BakedWardrobe/2026-12-19_15-25-32Z_UE1_0_Anny_S_W49_Vulkan_Blender/Room" play
```

В редакторе открывается существующая примерочная с источником sf7.bin. Выбор анимации запускает её с первого кадра. По умолчанию показывается неподвижная стойка. Есть повтор, пауза, ползунок, шаг в обе стороны, диагностический рисунок UV и возврат камеры. ЛКМ вращает вид, средняя кнопка перемещает его, колесо меняет масштаб. Для запуска конкретного движения добавить, например, `-TRPAnimation=squat`. Воспроизведение использует время мира. На медленном кадре возможен пропуск отсчёта. Кнопки шага всегда меняют индекс на единицу.

## Как воспроизвести проверку

Нужны .venv-anny с NumPy и Pillow, проект UE 5.9, аппаратный Vulkan и для сравнительных кадров Blender с OptiX. На этом хосте первая подготовка шейдеров может занять несколько минут. Houdini для чтения готовых данных не нужен.

```bash
set -euo pipefail
source Automation/result-directory.sh
mod="$PWD/Experiments/BakedWardrobe/UEPlayback"
base="$PWD/Artifacts/BakedWardrobe"
src="$base/2026-12-19_09-31-45Z_SF7_Anny_S_Five_Patterns_All_Motions"
out=$(trp_result_directory "$base" UE1_0_Anny_S_W49_Vulkan_Blender)
py="$PWD/.venv-anny/bin/python"
blender="$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"
./Automation/build.sh >"$out/build.log" 2>&1
./Automation/smoke.sh >"$out/smoke.log" 2>&1
"$mod/material.sh" >"$out/material.log" 2>&1
grep TRP_SF7_MATERIAL_SAVED "$out/material.log"
"$py" "$mod/prepare.py" "$src" "$out/Room" >"$out/prepare.log" 2>&1
"$mod/editor.sh" "$out/Room" check >"$out/check.log" 2>&1
grep TRP_SURFACE_CONTROLS_OK "$out/check.log"
grep 'TRP_SURFACE_VERIFIED 2247' "$out/check.log"
"$blender" -b -t 4 --factory-startup --python-exit-code 1 -P "$mod/reference.py" -- "$src" "$out/Blender" >"$out/optix.log" 2>&1
"$mod/editor.sh" "$out/Room" capture "$out/UE" >"$out/vulkan.log" 2>&1
grep -E 'TRP_RENDER|TRP_SURFACE_CAPTURED' "$out/vulkan.log"
"$py" "$mod/verify.py" "$src" "$out/Room" "$out/Blender" "$out/UE" | tee "$out/verify.log"
```

Для исходной серии используется каталог с rig.npz, W49.npz и тремя blockN. Нужны clips.json в каждом блоке и W49/body.npy, W49/cloth.npy. Сохранять цели ссылок, в частности rig.npz. Для повторного просмотра достаточно Room и сгенерированного материала. Крупные файлы находятся вне Git. material.sh использует редакторский Python и создаёт Content/TRPGenerated/M_SF7.uasset. Генератор не заменяет чужой ресурс без метки SF7.

## Геометрия и время

- Вход — те же обработанные для экспорта массивы, что в PatternShowcase/record.py. В body.npy уже учтено ограничение остаточного смещения предплечий из SF7. Повторного наложения скиннинга, сжатия или коррекции нет. Усадки до первого видимого кадра в сцене нет. Переходы между блоками независимы.
- sf7.bin хранит little endian int32 с кодом 0x31504653, версией 1, частотой 60 и числом клипов. Далее по очереди идут топологии тела и одежды. Три int32 задают число исходных точек, число вершин отрисовки и число индексов. За ними массив номеров исходных точек, индексы треугольников, UV0 и координаты рисунка UV1. Индексы int32 от нуля, обе пары координат float32. Затем без промежутков в каждом кадре XYZ float32 в метрах, сначала тело, затем одежда.
- В clips.txt хранятся подписи и число кадров. frames.json нужен для проверки смещений, номера исходного блока и кадров. Номера на экране начинаются с 1, в массивах с 0. Сшитые точки не дублируются в покадровых данных. На рендере разделяются пары индексов «точка, UV», нормали вычисляются до разделения. У юбки порядок углов UV обратный порядку исходных плоских треугольников, как в patterns.py. Для диагностики UV0 юбки сохраняет масштаб лекал в метрах, координаты тела взяты из rig. Рисунок эталонного видео использует координаты исходной формы, независимо от UV0.
- В [SurfacePlayback.cpp](../../../Source/TRP/Private/FittingRoom/SurfacePlayback.cpp) используется одно время и одно смещение на пару. X и Y меняются местами, метры переводятся в сантиметры. Проверка check читает каждую секцию после обновления, проверяет координаты при обратном преобразовании, индексы, UV и единичные нормали, затем переходы проигрывателя. Это численная проверка до растеризации. Графический запуск capture отдельно проверяет изображение. При отсутствии sf7.bin действует обычный каталог примерочной.

Для автономного сравнения кадров после verify.py выполнить в том же Bash

```bash
"$py" "$mod/compare_html.py" "$out/Blender" "$out/UE" "$out/UE1_0_Anny_S_W49.html"
```

Для запуска, зафиксированного в отчёте, использовать Rendered вместо UE. Папка UE содержит первую пробу до исправления ожидания шейдеров.
