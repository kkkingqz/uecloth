# Первая примерка на Anny A

[Итоги и границы проверки](../../Docs/Reports/GarmentFitting/README.md) · [План](../../Tasks/GarmentRuntimePlan.md)

## Локальный повтор

Команды из корня TRP. Каталог входов хранится отдельно от Git. Потребуются Blender с NumPy, Node.js с поддержкой импорта JSON и NumPy в окружении Python. Ни npm, ни GPU при повторном запуске не нужны.

```bash
export FREESEWING_ROOT="$PWD/Artifacts/GarmentFitting/2026-12-15_16-39-41Z_FreeSewing_sources"
export ANNY_ROOT="$PWD/Artifacts/AnnyWomen/2026-12-14_16-38-10Z_Anny_Age25_Female_Profile_A"
export NODE="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node"
export BLENDER="$HOME/.local/share/flatpak/app/org.blender.Blender/current/active/files/blender/blender"
p=Experiments/GarmentFitting
g=Artifacts/GarmentFitting
"$p/run.sh"
```

Первая строка вывода содержит путь к новой серии. Для анализа уже выполненной серии можно использовать готовые пути ниже. Для повторного опыта замените пути на новые, второй путь печатает contact.sh.

```bash
base="$g/2026-12-15_16-49-39-016609777Z_Anny_A_Teagan_30_32_34"
(cd "$base" && sha256sum --quiet -c SHA256SUMS)
"$p/contact.sh" "$base"
control="$g/2026-12-15_16-51-51-759265026Z_Teagan_32_contact"
out="$g/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_summary"
.venv-anny/bin/python "$p/summary.py" "$ANNY_ROOT" "$base" "$out" "$control"
.venv-anny/bin/python "$p/strain_plot.py" "$base" "$out/strain.svg"
"$BLENDER" -b --factory-startup -t 4 --python-exit-code 1 -P "$p/swatches.py" \
  --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
  -- "$g/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Cloth_swatches"
```

На этом хосте Blender 5.3.0 из Flatpak зависал при остановке звуковой подсистемы даже с отключённым звуком. После возврата из скрипта запускаем выход процесса с предварительной очисткой буферов. Исключение Python завершает запуск с кодом 1. Обычные тайм-ауты и незавершённые серии не считаются успехом.

## Происхождение данных

- Профиль A из [генератора TRP](../../Automation/anny-women.py). Вершины в сантиметрах, импорт в метрах. Запуск с другой фигурой потребует проверки начального размещения. Для первого опыта оно задано в координатах Anny A.
- Node.js 24.24.0, [исходники FreeSewing](https://github.com/freesewing/freesewing/tree/8a8de5a271d9823bb393735a41dd3993cf5bcf4b), версия пакетов 4.0.0. Использованы исходные ES-модули из GitHub. Доступа к npm с хоста не было. В node_modules/@freesewing взяты designs/{brian,simon,teagan}, packages/{core,models,config} и plugins/{core-plugins,plugin-annotations,plugin-bin-pack,plugin-bust,plugin-flip,plugin-measurements,plugin-mirror,plugin-round,plugin-sprinkle} с сохранением имён и внутренних путей. В корневом node_modules использованы [bezier-js 6.1.4](https://github.com/Pomax/bezierjs/tree/v6.1.4) и [lodash 4.17.21](https://github.com/lodash/lodash/tree/4.17.21). Маленькие CommonJS-обёртки передают get, set, unset и cloneDeep из общей библиотеки соответствующим импортам lodash.get, lodash.set, lodash.unset и lodash.clonedeep. Состав локального каталога фиксирует modules.sha256. В нём также учтены неиспользуемые файлы подготовительной загрузки.
- Автор Teagan и Simon — Joost De Cock. В манифестах пакетов указана MIT. [Позиция проекта по использованию выкроек](https://freesewing.eu/docs/about/faq/commercial-use/). Исходники библиотек, лекала, модель и численные траектории остаются локально в Artifacts. В Git хранятся код, таблицы и иллюстрация исследования.
- Подготовительные пробы и отбракованные конфигурации находятся в 2026-12-15_16-42-47Z_Anny_A_Teagan_Simon. У основной серии inputs.sha256 отражает состояние при запуске, код совпадает с e16ccad. В ходе серии добавлены флаги сравнения контакта. В последних четырёх расчётах явно записан mode=baseline с включённым контактом тела и выключенным самоконтактом. Режим сохранился, повтор 30 совпал побитово. Новые запуски сохраняют копию скриптов в каталоге серии и исполняют её. Для сверки исходного fit.py доступна также копия base-version.py в каталоге проб.
- Образцы материала находятся в 2026-12-15_16-50-36Z_Cloth_swatches. В основной серии drafts содержит модели, SVG и JSON. SVG отражает исходный вариант Teagan. Длинный рукав находится в поле long.sleeve JSON. В cut.npz записаны координаты покоя и старта в мм, треугольники и пары швов. В motion_m.npy записаны 120 состояний в метрах. Файлы pairs содержат индексы пар треугольников, measurements.jsonl содержит покадровые показатели. Массивы квантилей идут в порядке P05, медиана, P95, максимум. speed_mm_s пересчитана по частоте сцены 60 кадров/с при замедленной симуляции.

## Размещение, контакт и нагрузка

[Вторая серия и карта растяжения](../../Docs/Reports/GarmentResponse/README.md). Переменные окружения, p, g и base заданы выше. Исходные лекала остаются неизменными. Запуски создают отдельные каталоги, каждый скрипт печатает созданный путь. В таблице перечислены выполненные серии под Artifacts/GarmentFitting. Для повторного анализа подставьте их пути в указанном порядке.

| Переменная | Команда | Каталог |
|---|---|---|
| X | `"$p/response.sh" "$base" placement` | 2026-12-15_17-00-32-271879334Z_Teagan_32_placement_contact |
| Y | `"$p/response.sh" "$base" mass` | 2026-12-15_17-02-39-410204948Z_Teagan_32_mass_and_bending |
| Z | `"$p/response.sh" "$base" transfer` | 2026-12-15_17-03-35-240379495Z_Teagan_30_34_response |
| H | `"$p/response.sh" "$base" damping` | 2026-12-15_17-06-06-791879011Z_Teagan_32_damping_and_bending |
| L | `"$p/load_tests.sh"` | 2026-12-15_17-02-05-407959735Z_Blender_Cloth_load_controls |
| I | `"$p/load_tests.sh" isolate` | 2026-12-15_17-05-46-940861396Z_Blender_Cloth_load_controls |

```bash
X="$g/2026-12-15_17-00-32-271879334Z_Teagan_32_placement_contact"
Y="$g/2026-12-15_17-02-39-410204948Z_Teagan_32_mass_and_bending"
Z="$g/2026-12-15_17-03-35-240379495Z_Teagan_30_34_response"
H="$g/2026-12-15_17-06-06-791879011Z_Teagan_32_damping_and_bending"
L="$g/2026-12-15_17-02-05-407959735Z_Blender_Cloth_load_controls"
I="$g/2026-12-15_17-05-46-940861396Z_Blender_Cloth_load_controls"
for r in "$X" "$Y" "$Z" "$H" "$L" "$I"; do (cd "$r" && sha256sum --quiet -c SHA256SUMS); done
out="$g/$(date -u +%Y-%m-%d_%H-%M-%S-%NZ)_Teagan_comparison"
timeout -k 5 90 "$BLENDER" -b --factory-startup -t 4 --python-exit-code 1 -P "$p/response_summary.py" \
  --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)' \
  -- "$ANNY_ROOT" "$base" "$X" "$Y" "$Z" "$H" "$L" "$I" "$out"
.venv-anny/bin/python "$p/strain_plot.py" "$X" "$out/comparison.svg" "$Y" compare
.venv-anny/bin/python "$p/strain_plot.py" "$Y" "$out/sizes.svg" "$Z"
```

Связанные версии скриптов сохранены внутри каталогов запусков. После основной серии единый response.sh заменил отдельные команды запуска. Повторно проверены первые два кадра каждого режима. Скрипт сводки требует совпадения контрольных сумм трёх траекторий в каждой группе. Если они расходятся, следует анализировать все повторы отдельно. Фото и геометрия тела в отчёт не включены.

В итоговых NPZ файлах vertices_m и tri задают пробную поверхность после сведения швов. Для кроя использовать corner_rest_mm с отдельной парой координат на каждый угол треугольника. Внутренние индексы швов и связь с панелями находятся в cut.npz соответствующего опыта. Контакты пересчитываются на сведённой геометрии только для последнего кадра. Модель не получает эти поправки обратно.

Итоговые таблицы и три формы для следующей пробы находятся в `Artifacts/GarmentFitting/2026-12-15_17-07-47-012887956Z_Teagan_response_comparison/data`. Файлы `Teagan_30.npz`, `mass_1000_ANGULAR.npz` и `Teagan_34.npz` относятся к 30, 32 и 34 при одной настройке. В ходе серии H выполнявшийся shell-скрипт изменился до записи SHA256SUMS. Все три расчёта закончились. Их длина и побитовое совпадение проверены, этап контрольных сумм выполнен отдельно. Итоговый скрипт читает блок запуска целиком до начала расчётов. Проверен укороченный запуск с тремя повторами и проверкой SHA256SUMS.
