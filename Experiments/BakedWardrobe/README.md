# P0 · Входы гардероба

[План](../../Tasks/BakedWardrobe.md) · [Результат и ограничения](../../Docs/Reports/BakedWardrobe/P0.md) · [Журнал примерок](../../Tasks/BakedWardrobe.csv)

Из корня TRP на хосте с `.venv-anny` и Blender 5.3. Путь к исполняемому файлу Blender можно указать через `BLENDER`. Нужен исходный экспорт Simon 34 из локального архива. Путь и проверка SHA-256 есть в [patterns.py](patterns.py). Зависимости Anny те же, что у [панели](../BodySizePanel/README.md). Запуск без оптимизации Python, проверки используют assert.

```bash
set -e
out=$(Experiments/BakedWardrobe/run.sh)
tail "$out/run.log"
(cd "$out" && sha256sum --quiet -c inputs.sha256)
```

Новая папка в `Artifacts/BakedWardrobe` печатается сразу. Сценарий заканчивает журнал строкой OK только после проверки входов. Для повторного сравнения сверить `measures_cm.csv`, `upper_cm.csv`, `motion.csv`, `surfaces.csv`, `contacts.csv`, `patterns/inventory.csv` и массивы клипов. Внутреннее содержимое файлов Blender может меняться при повторной записи. Положение камер хранится также в JSON. Контрольные суммы исходных данных взяты из панели, её пар граней, файлов basic_*_A.bin примерочной и каталогов Simon и юбки. Ссылки на серии есть в отчёте. Перезапись эталонов при повторе исключена.

## Как использовать в P1

Папки B, S, T самостоятельны. В export есть также A, технологическая форма для восстановления старого кроя. Выборку всегда задавать явно как BST. Не использовать автоматически созданный экспортёром base.npz вместо нужной фигуры.

- `neutral.npz` хранит неизменённые `vertices_cm`, `bone_heads_cm`, `rest_bone_poses_m`. Последние в метрах. `topology.npz` содержит faces, uv, uv_faces, labels, parents, indices, weights. Индексы с нуля. Оси +X влево для человека, −Y вперёд, +Z вверх. Ноль высоты находится вблизи таза. Сохранять исходные индексы при импорте, не сваривать вершины.
- В каждом клипе есть секунды, огибающая, контрольный кадр peak и transform_cm формы [кадр, кость, 3, 4]. Это переход из исходных мировых координат в мировые координаты позы. Умножать на столбец [x, y, z, 1] в см, затем смешивать по нормированным весам. Обратная матрица покоя уже учтена. Стойка, первый и последний кадр совпадают. Названия клипов приведены в [motions.py](motions.py).
- `cameras.blend` содержит только камеры в метрах для нейтральной позы. При добавлении тела использовать вершины в метрах без сдвига. Для крупных планов применять `camera_track` каждый кадр, в файле Blender ключи не записаны. `seat.json` задаёт верхнюю плоскость сиденья в см, `strap_paths_cm.npz` хранит контуры L и R от переда до спинки.
- `pairs.csv` для neutral содержит все пары несоседних граней, затем добавленные пары по кадрам. В этой серии исходные пары сохранились на всех кадрах. Если в будущем lost станет положительным, полный состав пар надо восстановить повторной проверкой BVH. `surfaces.csv` содержит и нулевые отсчёты.
- Для G1 взять единый `patterns/G1.npz` на три тела. form_cm задаёт стартовую форму на манекене A, faces задаёт индексы, rest_uv_cm задаёт локальную метрику каждого треугольника. Это отдельные системы координат, для рисунка нужна собственная согласованная развёртка. support хранит старые опорные вершины. Подготовку в Blender и изменение поз проверять отдельно от P0. В частности, при создании ткани прямо из form_cm учесть разницу между этой геометрией и заданными длинами покоя.

Пример для контрольного кадра без рендера. Использовать предыдущую переменную out.

```bash
.venv-anny/bin/python - "$out" <<'PY'
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, "Experiments/BakedWardrobe")
from motions import read_body, skinner, camera_track
folder = Path(sys.argv[1]) / "S"
top, body = read_body(folder)
clip = np.load(folder / "bend_arms.npz")
frames, i = clip["transform_cm"], int(clip["peak"])
skin = skinner(top, body["vertices_cm"])
xyz_m = skin(frames[i]) / 100
view = json.loads((folder / "views.json").read_text())["axilla"]
camera_world_m = camera_track(view, top, body, frames)[i]
print(xyz_m.shape, camera_world_m.shape)
PY
```
