# В12 · Автономная примерочная

[Управление](controls.md) · [состав и ограничения](../../../Docs/Reports/VisualWardrobe/V12/README.md) · [подготовка входов В11](../MotionExpansion/README.md)

## Воспроизведение сборки

Выполнять из корня TRP на Linux с собранным из исходников UE 5.9, локальным каталогом сгенерированного контента, архивами исследований и окружением Anny. Требуется доступ к исходным записям по прежним путям, в том числе через символьные ссылки после переноса в ProjectsArchive. Нужны материалы M_AnnyMira, M_TRPFabric и их текстуры под Content/TRPGenerated. В публичном Git этих сгенерированных ресурсов может не быть. Для упаковки потребуется tar и zstd.

```bash
studio=Experiments/VisualWardrobe/Studio
out="$PWD/Artifacts/VisualWardrobe/$(date -u +%Y-%m-%d_%H-%M-%SZ)_V12_Anny_Wardrobe_Linux"
mkdir -p "$out"
.venv-anny/bin/python "$studio/export.py" "$out/Room" >"$out/export.log" 2>&1
./Automation/build.sh >"$out/editor.log" 2>&1
"$studio/package.sh" "$out" >"$out/package.log" 2>&1
"$studio/archive.sh" "$out" "$HOME/Downloads" >"$out/archive.log" 2>&1
```

Точка входа через `-TRPFittingRoom` и файл `Room/V12.txt`. Для работы в редакторе с уже выгруженными ресурсами достаточно указать тот же каталог Room. В автономной версии используйте Anny.sh. После изменения кода пересоберите модуль редактора и пакет, экспорт ресурсов повторять не требуется.

## Контракты данных

- [Экспорт](export.py) только переупаковывает уже подготовленные данные. Профиль задаёт набор из `profiles.txt`, `clips.txt`, бинарного тела TissueLab версии 2403, метаданных плеча и стыка Миры. Уровни вложенности и имена ресурсов соответствуют `FStudio::Figures` и `Items`.
- Для нового профиля сначала подготовить тело, карту тяжести, скелетные дорожки и привязки по В11.1. Для увязки головы нужна соответствующая поверхность, сопоставимая с LOD0 Миры. Добавить идентификатор в экспорт и панель. Профили и костные матрицы 2401 несовместимы.
- Для нового изделия сначала получить посадку и опоры по В11.2. На каждую комбинацию тела и состава хранится один `fit.bin` версии 1201. В нём индексы и смещения кожи, лекало с UV, флаги детали пояса, привязки CSR, смещения в метрах и восемь свойств ткани. Внешний слой идёт первым. Для Chaos дополнительно нужны `support.bin` и `fabric.txt`. При расширении фиксированного набора изделий обновить индексы, число материалов и формат сохранения.
- Новую скелетную дорожку можно добавить к данным тела без расчёта траектории одежды. Матрицы 3×4 в см, 104 кости, 60 Гц, формат TissueLab. Обновить список и подписи кнопок, границы загрузки пресетов. Для дополнительных клипов доступен расчёт UE. Привязка выбранной одежды общая для всех дорожек.
- Для сравнения с результатами исследований экспортёр отдельно берёт `live/<комплект>_fast0/{skin,shown}.npy`. Файл `.ref` содержит четыре int32 (1201, кадры, точки тела, точки одежды), затем подряд XYZ int16 с шагом 0,05 мм. Первая часть кадра — тело, затем слои снаружи внутрь. У `whole` 390 шагов, у `trial` 247 с учётом 36 шагов установки. Отсутствие файла означает доступность только расчёта UE. Эти данные не управляют свободной тканью в живом режиме.
- Входы текущей серии находятся в Artifacts/VisualWardrobe. Контроль B/S/T берётся из MakeHuman104_Pre_V11_Rig_Comparison, New1/New2 из V11_1, шорты из V11_2 (raised для S, oriented для B и T) и V11_3_5 (oriented для обеих новых фигур). Вторая дорожка берётся из motion и combined последней серии. Не использовать повторные запуски с другими путями вместо закреплённых входов.
- [Код сцены](../../../Source/TRP/Private/FittingRoom/WardrobeStudio.cpp) читает посадку, вызывает TissueLab и SurfaceChaos или отображает запись. [Панель](../../../Source/TRP/Private/FittingRoom/WardrobeStudioPanel.cpp) управляет состоянием. Слоты в Saved/V12 состоят из JSON настроек тканей и BIN состояния интерфейса. Версии формата для переноса на следующие выпуски пока нет.

### Повторить кадр с техническим покрытием

Для версии после первой поставки В12 можно передать ключи фигуры, экипировки и движения. Ключи фигур и вещей перечислены в `WardrobeStudio.h`, движения — в `Room/<фигура>/clips.txt`. Для воспроизведения случая с B и получения двух кадров в редакторе использовать уже выгруженный Room.

```bash
source Automation/ue-env.sh
room="$PWD/Artifacts/VisualWardrobe/2026-12-21_15-13-35Z_V12_Anny_Wardrobe_Linux/Room"
preview="$PWD/Artifacts/VisualWardrobe/$(date -u +%Y-%m-%d_%H-%M-%SZ)_V12_B_Cover"
mkdir -p "$preview"
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game \
  "-TRPFittingRoom=$room" -TRPBody=B -TRPGarment=body -TRPAnimation=stand \
  -RenderOffscreen -unattended "-TRPRoomPreview=$preview" -vulkan -windowed \
  -ResX=1600 -ResY=1000 -ForceRes -NoVSync -nosound -nosplash -nop4 -NoCrashDialog \
  '-ExecCmds=DisableAllScreenMessages,r.AntiAliasingMethod 1,r.MotionBlurQuality 0,r.ScreenPercentage 100,r.BloomQuality 0' \
  -NoZenAutoLaunch '-ddc=(Local)' -LocalDataCachePath="$PWD/DerivedDataCache" -stdout >"$preview/editor.log" 2>&1
```

Только редактор обрабатывает `-TRPRoomPreview` и закрывается после записи `full.png` и `detail.png`. [Техническое покрытие](../../../Source/TRP/Private/FittingRoom/TechnicalCover.cpp) использует индексы исходной поверхности Anny и веса рук рига 2403. При смене топологии или порядка костей эти ориентиры требуют обновления. Границы строятся один раз при экипировке. Движение, UV и нормали на границах берутся с исходных рёбер.

### Патч Linux для исправления технического покрытия

Базовая поставка — Linux x86-64 `16c9c23`. Обновление `57d45d0` меняет исполняемый файл, `build-info.txt` и `SHA256SUMS`. Содержимое Room, пакеты UE и Saved остаются на месте. Применять при закрытой игре из папки с Anny.sh. Нужны Bash, GNU coreutils, sed, flock и zstd с поддержкой `--patch-from`.

```bash
bash ~/Downloads/TRP_V12_patch_57d45d0.sh
./Anny.sh
```

Установщик сверяет три файла с исходными SHA-256, сохраняет их в `.trp-16c9c23-before-57d45d0`, восстанавливает новый бинарный файл из разницы и проверяет контрольные суммы перед заменой. Сохранить скрытую папку для отката. Повторный запуск завершает прерванную замену. Для возврата использовать `bash ~/Downloads/TRP_V12_patch_57d45d0.sh --rollback`. Последним аргументом можно указать путь к Linux.

Для повторной упаковки взять код игры ревизии 57d45d0, скрипты [создания патча](make-patch.py) и [установки](patch-template.sh) из этой документации и неизменённую распакованную поставку. В каталоге проекта выполнить следующие команды. Генератору нужен Python 3.11 или новее. Игровой ПК обходится без Python.

```bash
source Automation/ue-env.sh
base="$PWD/Artifacts/VisualWardrobe/2026-12-21_15-13-35Z_V12_Anny_Wardrobe_Linux/Linux"
out="$PWD/Artifacts/VisualWardrobe/$(date -u +%Y-%m-%d_%H-%M-%SZ)_V12_Cover_Patch_Linux"
mkdir -p "$out"
"$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh" TRP Linux Development \
  -Project="$PWD/TRP.uproject" -NoUBA -MaxParallelActions=6 >"$out/runtime.log" 2>&1
python3 Experiments/VisualWardrobe/Studio/make-patch.py "$base" Binaries/Linux/TRP 57d45d0 "$out"
```

Метод подходит для изменений исполняемого файла при прежних ресурсах и совместимых библиотеках. Изменения материалов, шейдеров и формата файлов требуют отдельного обновления содержимого. Перед передачей применять патч к копии базовой сборки, сверять `./Anny.sh --check` и восстановление трёх исходных файлов.
