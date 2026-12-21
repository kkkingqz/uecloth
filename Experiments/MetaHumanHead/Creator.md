# Тело Anny с головой MetaHuman · шаги в Creator, DCC Export и сборка

Принятый путь: тело Anny подаётся в From Custom Mesh в режиме Body Only, голова MetaHuman своя, не на основе Anny. Голова остаётся отдельной сеткой со своим DNA. Тело Anny главное, голова дочерняя и копирует позу шеи и головы.

Шаги 2–5 и 8–9 делаются в Unreal Engine 5.9 на стенде владельца. Названия кнопок взяты из документации Epic по MetaHuman 5.8–5.9. В этом контейнере нет ни Unreal, ни MetaHuman Creator, поэтому шаги не проверялись. Если кнопка называется иначе, ориентируйтесь на смысл шага.

## 1. Выгрузить фигуры Anny

```bash
./Automation/anny-metahuman.sh          # все фигуры A–E
./Automation/anny-metahuman.sh A        # одна фигура
```

Скрипт печатает каталог `Artifacts/MetaHumanHead/<дата>_Anny_Age25_Body_Only_…`. Для каждой фигуры там лежат:

- `Anny_<P>_Body.glb` — основной файл для Unreal. Метры, ось Y вверх, лицо в сторону +Z (соглашение glTF).
- `Anny_<P>_Body.obj` — та же поверхность в сантиметрах, если glTF не импортируется.
- `Anny_<P>_rig.npz` — скелет, веса и UV той же фигуры. Понадобится в шаге 6.

Это одна замкнутая поверхность кожи без глаз и полости рта, ноги стоят на высоте 0. Поза — собственная поза покоя Anny. Это уже A-поза, плечи опущены примерно на 47° ниже горизонтали. Рост: A 168, B 160, C 175, D 166, E 170 см.

## 2. Импортировать фигуру в Unreal

1. Content Browser → Import → `Anny_A_Body.glb`. Подходит статическая сетка.
2. Проверьте в окне сетки: рост 168 см, стопы на уровне пола, фигура смотрит туда же, куда шаблон MetaHuman. Если фигура лежит или смотрит назад, поверните её в параметрах импорта и импортируйте заново. From Custom Mesh решает задачу в исходном положении сетки, а смещение Mesh Offset влияет только на показ.

## 3. Тело MetaHuman по фигуре Anny, режим Body Only

1. Content Browser → **+Add** → MetaHuman → MetaHuman Character. Откройте его в MetaHuman Creator.
2. Инструмент **From Custom Mesh**. Тип импорта **Full Character**, в слот положите `Anny_A_Body`.
3. Режим решения **Body Only**: подгоняется только тело, голова остаётся шаблонной. Лицо Anny не участвует.
4. **Auto Solve** или вручную **Solve Body**. Если пальцы или стопы легли плохо, добавьте ключевые точки (Keypoints) и решите ещё раз.
5. Сохраните персонажа. Тело Creator теперь повторяет пропорции Anny A.

## 4. Своя голова

1. Выберите или вылепите голову в инструментах головы Creator, независимо от Anny.
2. Creator сам подгоняет шею головы под тело из шага 3. Лицо остаётся вашим.
3. Голову можно оставить общей для фигур B–E, но шаги 3–9 повторяются для каждой фигуры: шея подгоняется под своё тело.

## 5. Риг и выгрузка из Creator

По документации Epic персонаж должен быть зариган до сборки (Rig, например Create Full Rig). Возможно, для этого шага Creator попросит войти в учётную запись Epic.

1. **Export → Geometry Export**, Project Path, например `/Game/MetaHumans/Anny_A/Geometry`. В проекте появятся Head Skeletal Mesh, Body Skeletal Mesh и Full Body Skeletal Mesh.
2. **Export → DCC Export**: External Path, **Compress in Zip File** выключить, чтобы файлы лежали папкой. Получится DNA головы, DNA тела и текстуры (.dna, .png, .json). Это архив головы с DNA для Maya или Houdini. Геометрию головы после этого не менять: DNA описывает именно эти вершины.
3. **Assembly → UE Cine** или **UE Optimized** → **Assemble**. Получится Blueprint персонажа с сеткой лица, её DNA и AnimBP лица. Эта сетка лица пойдёт в игру.

Для следующего шага нужна сетка головы из той же сборки, которая пойдёт в игру. Content Browser → правой кнопкой по сетке лица (Face) → Asset Actions → Export → FBX. Достаточно LOD0, морфы не нужны.

## 6. Стык шеи и кости в Blender

Blender 4.2 или новее, проверено на модуле Blender 5.0.1 (`bpy`):

```bash
blender -b -P Experiments/MetaHumanHead/blender_assemble.py -- \
    --rig Artifacts/MetaHumanHead/<дата>_…/Anny_A_rig.npz \
    --head Face_A_LOD0.fbx \
    --out Artifacts/MetaHumanHead/<дата>_…/A_assembled
```

Скрипт:

- находит голову на шее Anny сам: перебирает 24 поворота осей и масштабы 1, 0,01 и 100, проверяет, что граница шеи головы попала на шею Anny, голова выше шеи и смотрит вперёд;
- отрезает голову Anny на 4 мм ниже нижней границы головы MetaHuman, подводит срез к продолжению поверхности головы и сшивает полосой с точными копиями граничных вершин головы;
- берёт кости `neck_01`, `neck_02` и `head` (и другие кости головы, к которым привязана граница, например `spine_05`) из скелета головы. Кости шеи Anny `neck01`, `neck02`, `neck03`, `head` и глаза удаляются, веса шеи переносятся на кости MetaHuman. Граница тела получает веса самой головы, поэтому при любом повороте шеи граница тела и головы совпадает;
- саму голову не меняет.

Результат в `--out`:

| Файл | Что это |
|---|---|
| `Anny_Body_MHNeck.fbx` | тело Anny без головы со скелетом Anny и костями шеи MetaHuman, для Unreal |
| `Anny_Body_MHNeck.blend` | та же сцена вместе с головой для просмотра |
| `preview_body.obj`, `preview_head.obj` | тело и голова в системе Anny, сантиметры, для проверки горловины |
| `assembly.json` | отчёт: положение головы, стык, скелет, сверка костей |

В `assembly.json` смотрите:

- `seam.flipped_triangles` должно быть 0, `seam.border_position_error_mm` должно быть 0;
- `neck_joint_check`: расхождение костей шеи тела и головы до 0,001 мм и 0,01°;
- `alignment.neck_centre_miss_mm` порядка 30 мм — это расстояние до середины шеи Anny, не ошибка;
- `head_border_facial_joints`: если граница головы привязана к лицевым костям, эти веса переходят на `head`.

Если голова встала неверно, передайте матрицу 4×4 вручную через `--head-matrix`.

## 7. Импорт тела в Unreal

Import → `Anny_Body_MHNeck.fbx` как Skeletal Mesh с новым скелетом, Import Uniform Scale 1. Материал кожи Anny назначается отдельно. UV тела сохранены, на полоске стыка шириной 4 мм UV интерполированы.

## 8. Персонаж в Unreal

Actor или Blueprint:

1. Корневой Skeletal Mesh Component с именем **Body**, сетка `Anny_Body_MHNeck`.
2. Skeletal Mesh Component **Face**, дочерний к Body, сетка лица из сборки шага 5.3.
3. Компонент **TRP Head Assembly** (`UTRPHeadAssemblyComponent`). Поле Face Anim Class — AnimBP лица из собранного Blueprint MetaHuman. Внутри должен быть узел Copy Pose From Mesh с Use Attached Parent. Если у Face уже есть AnimBP, поле можно оставить пустым.

При запуске компонент прикрепляет Face к Body, ставит тик Face после Body, проверяет DNA у сетки лица, сравнивает кости обоих скелетов в позе покоя и настраивает LODSync. Лицо задаёт LOD, тело следует за ним, а для LOD, которых у тела нет, берёт последний свой. В журнале появятся строки `TRP_HEAD bone … offset … angle … ok|MISMATCH`. При расхождении голова будет видимо смещена относительно шеи.

Проверка без графики:

```bash
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/TRP.uproject" -game -nullrhi -nosound -unattended -stdout \
    "-TRPHeadCheck=/Game/Anny/Anny_Body_MHNeck.Anny_Body_MHNeck;/Game/MetaHumans/Anny_A/Face/Face.Face;$PWD/Artifacts/MetaHumanHead/head-check.json"
```

Пути к ассетам подставьте свои. Успех — строка `TRP_HEAD_CHECK_COMPLETE` и `assembled: true` в JSON.

## 9. Проверка горловины

`neckline_check.py` берёт готовый прогон кофты на чистой Anny A, например контроль Fixed из [опыта с горловиной](../NecklineContact/README.md), и сравнивает положение воротника с собранным телом и головой MetaHuman:

```bash
.venv-anny/bin/python Experiments/MetaHumanHead/neckline_check.py \
    <каталог случая Fixed A> belt.raw <…>/Anny_A_rig.npz <…>/A_assembled <…>/neckline-A.json
```

Для незавершённого прогона вместо `belt.raw` укажите `partial.raw`. В отчёте:

- `assembled_body_and_head` и `anny_in_run`: сколько вершин воротника лежит ближе 1, 3 и 5 мм к поверхности и сколько внутри. Первое — для собранного персонажа, второе — для Anny, с которой считал Chaos;
- `neck_surface_change_mm`: насколько шея MetaHuman отличается от шеи Anny, которую чувствовала ткань.

Голова не входит в расчёт Chaos. Поэтому вершины воротника, оказавшиеся внутри головы MetaHuman, в игре дадут видимый прокол.
