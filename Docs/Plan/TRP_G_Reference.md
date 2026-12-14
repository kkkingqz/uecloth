# TRP — Приложение G. Справочные материалы

## G.1. Архитектурные принципы прототипа

- Тестовые описания, исходные ресурсы, единицы и метрики отделены от реализаций кандидатов.
- Исходная анатомия и Rest State одежды отделены от текущего физического состояния.
- Уровни оси S и источники оси C — взаимозаменяемые компоненты с явным переключением; результаты разных уровней не смешиваются.
- Один авторитетный источник состояния на физический объект; несколько решателей не управляют одними степенями свободы. Второй физический мир — только с явной границей ответственности.
- Игровая и визуальная физика разделены (TRP_Plan.md, 4.3).
- Адаптеры отвечают за координаты, единицы, геометрию, позы, скорости, контакты и синхронизацию шага.
- Всё, что агент может сделать кодом или конфигурацией, делается так, а не ручной настройкой ассета.
- Контент как данные; генераторы отделены от runtime (TRP_C_Content.md).
- Система персонажей работает через контракт семейства гуманоидов, без предположения об одинаковом скелете.
- Экспериментальный код допускается изолировать и удалить; универсальный фреймворк не разрабатывается раньше подтверждённой необходимости.

**Предварительные интерфейсы** (исследовательские, не фиксированный API):

```text
IVisualSoftTissue          // S1–S2
ISoftTissueSimulation      // S2+–S4
IGarmentSimulation
IGarmentConstraintProvider // ось C: состояние → сопротивление/обобщённый момент, достижимость, OOD
                           // реализации: runtime (C2), запечённое поле (C1), аналитическая, гибрид
ITrajectoryPlanner         // поиск допустимой траектории (T23, T27)
IArticulatedBodySimulation
IContactForceProvider
IMotionController
IPhysicsBackend
IHumanoidFamily            // контракт семейства гуманоидов

// Конвейер контента (вне runtime)
IContentContract           // схема и проверка входных данных
IAssetGenerator            // входные данные → производные ассеты
IAssetValidator            // валидация сгенерированного ресурса
```

**Проверка интеграции backend'а:** передача трансформаций и деформаций; взаимодействие с миром; контактные силы или согласованная приближённая обратная связь; фиксированный шаг и порядок обновления; недостижимые позы и стабилизация; упаковка Linux и Windows; совместимость с изменяемой анатомией и семействами; управление из CLI и Python; для Chaos Cloth — доступ к данным натяжения и 2D-ненагруженные длины; для Jolt — только контакт с жёсткими элементами; для собственного решателя S3 — стоимость, устойчивость, соответствие эталону; для R17 — время поиска и стоимость запросов коллизий; для гипотезы E — инференс, память, поведение вне области применимости.

## G.2. Шаблон задачи и отчёта

```markdown
# Experiment EX-XXX — Название

## Постановка (утверждает технический лидер)
- Направление (runtime/контент), группа E3.x, требования и сценарии
- Уровень S / источник C / уровень модели E (если применимо)
- Проверяемая гипотеза
- Исполнитель (роль, модель, версия инструкций), верификатор (модель)
- Ресурсы: контрольные / сгенерированные
- Таймбокс, лимит машинного времени, лимит стоимости
- Пороги: Tests/Thresholds/..., thresholds_hash; evaluator_hash; measurement_config_hash
- Разрешённые упрощения
- Ожидаемые операции человека

## Окружение
- Технология и версия (хэш коммита), UE 5.8.x / commit, конфигурация и хэш сборки
- ОС, графический API, CPU, GPU (вендор), RAM, VRAM, драйвер
- Ресурсы и манифест (source_assets_manifest_hash), версия конвейера, хэши наборов данных и моделей
- Конфигурация решателя, материалы, шаг, флаги сборки
- Команда запуска, число прогонов, seed

## Результаты
| Метрика | Ожидание | Измерено | Статус |
|---|---|---|---|
Все прогоны, включая неуспешные; подобранные параметры с проверкой устойчивости.
Класс ошибок: физика / контент / инфраструктура / агент.

## Визуальная оценка (если применимо)

## Наблюдения и артефакты

## Интеграция и ограничения
- Подтверждённые / неподтверждённые функции, блокеры, требуемая разработка
- Статус зрелости зависимостей, условия использования и распространения
- Затраты: часы людей / агентов / машинное время / стоимость / попытки / обращения к человеку
- Неавтоматизированные операции и причины

## Верификация
- Воспроизведено в чистой копии: да/нет
- Результат на отложенном наборе соответствует рабочему: да/нет
- Пороги, оценщик, мета-тесты, конфигурации измерения, эталонные ресурсы не изменялись: да/нет
- Мета-тесты пройдены: да/нет
- Замечания верификатора

## Вывод
PASS / PARTIAL / FAIL / NOT TESTED / BLOCKED; рекомендация; следующий эксперимент
```

## G.3. Структура репозитория

```text
TechnologyResearchPrototype/
├── Config/
├── Content/
│   ├── Common/
│   ├── Generated/            # Сгенерированный контент; вручную не редактируется
│   ├── TestAssets/
│   │   ├── Control/          # Контрольные ресурсы runtime-исследований
│   │   └── Reference/        # Эталонные ресурсы; исполнителям только чтение
│   ├── Laboratories/
│   └── UI/
├── ContentSource/            # Входные данные (владельцы — люди; агентам только чтение)
│   ├── Patterns/             # Выкройки, программы GarmentCode, таблицы размеров
│   ├── Fabrics/
│   ├── Trims/
│   ├── HumanoidFamilies/     # Базовые меши, скелеты, морфы, схемы параметров
│   ├── Armor/                # Раскладки и шаблоны
│   ├── Animations/
│   └── Overrides/
├── Generators/               # GarmentCode-скрипты, Geometry Nodes / HDA, Dataflow-шаблоны
├── ContentPipeline/          # Стадии, валидаторы, манифест зависимостей, кеш
├── Source/
├── Plugins/
├── Experiments/
├── OfflinePipelines/         # Данные и обучение (гипотеза E), валидация эталонов
├── Automation/               # Раннер, конфигурации, запись видео, CI
├── Tests/
│   ├── Thresholds/           # Только чтение для агентов
│   ├── Evaluator/            # Только чтение для исполнителей
│   └── MetaTests/            # Только чтение для исполнителей
├── Benchmarks/
├── Results/
│   └── Schema/
├── Tasks/                    # Карточки задач агентов и операций людей
└── Docs/                     # План, приложения, отчёты, итоговые материалы
```

Отложенный набор — вне репозитория. Крупные ресурсы, модели, наборы, видео и результаты — в неизменяемом хранилище артефактов.

## G.4. Итоговые материалы

| Материал | Содержание | Подготовка |
|---|---|---|
| Technology Evaluation Report | Результаты, подтверждённые функции и ограничения | Агент-аналитик; утверждение — лидер |
| Requirements Traceability Matrix | Требования, тесты, результаты (уровни S и C, направление) | Агент-аналитик (из данных) |
| Compatibility Matrix | Версии, компоненты, платформы (Linux/Windows, Vulkan/DX12, вендоры GPU, Wine) | Агент-исследователь |
| Performance Report | Метрики, методика, допустимое число персонажей по режимам | Агент-аналитик |
| License & Distribution Review | Распространение игры и конвейера | Агент-исследователь; заключение — юрист |
| Selected Technology Stack | Выбор и обоснование отказа от альтернатив | Лидер |
| Custom Development Scope | Недостающие компоненты, оценка (часы людей и агентов) | Агент-архитектор + лидер |
| Production Architecture | Архитектура игры с учётом ограничений, игровой и визуальной физики | Лидер + агент-архитектор |
| Content Production Pipeline | Конвейер «входные данные → ресурс», стоимость ресурса, публикуемость | Агенты пайплайна и генерации + конструктор + лидер |
| Input Contracts Specification | Форматы и правила входных данных | Агент (черновик); лидер и конструктор |
| Agent Operations Report | Итоги G0 и работы агентов: надёжные операции, стоимость, загрузка людей | Агент-аналитик |
| Risk Register | Оставшиеся риски и WatchList | Агент + лидер |

## G.5. Источники

**Unreal Engine**
- Документация: https://dev.epicgames.com/documentation/en-us/unreal-engine/
- UE 5.8 Release Notes: https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-5-8-release-notes
- UE 5.8 — анонс: https://www.unrealengine.com/news/unreal-engine-5-8-is-now-available
- Mutable: https://dev.epicgames.com/documentation/unreal-engine/mutable-overview-in-unreal-engine
- Mutable — Physics and Clothing: https://dev.epicgames.com/documentation/unreal-engine/mutable-physics-and-clothing-in-unreal-engine
- MetaHuman — параметрическая одежда: https://dev.epicgames.com/documentation/unreal-engine/getting-started-with-parametric-clothing
- MetaHuman 5.8 Release Notes: https://dev.epicgames.com/documentation/metahuman/metahuman-5-8-release-notes-in-unreal-engine
- Chaos Flesh: https://dev.epicgames.com/documentation/unreal-engine/chaos-flesh-overview
- Panel Cloth Editor: https://dev.epicgames.com/documentation/unreal-engine/panel-cloth-editor-overview
- Chaos Cloth — Simulation Stretch Config (ненагруженные длины, анизотропия): https://dev.epicgames.com/documentation/unreal-engine/node-reference/Dataflow/SimulationStretchConfig
- Chaos Cloth Asset — Dataflow-узлы: https://dev.epicgames.com/documentation/unreal-engine/API/Plugins/ChaosClothAssetDataflowNodes
- ML Deformer: https://dev.epicgames.com/documentation/en-us/unreal-engine/ml-deformer-framework-in-unreal-engine
- ML Cloth: https://dev.epicgames.com/documentation/unreal-engine/machine-learning-cloth-simulation-overview
- Mover: https://dev.epicgames.com/documentation/unreal-engine/mover-in-unreal-engine
- Game Animation Sample 5.8: https://www.unrealengine.com/tech-blog/download-the-latest-game-animation-sample-project-now-updated-for-ue-5-8
- Форум — статус единого solver'а Flesh/Cloth: https://forums.unrealengine.com/t/how-to-set-up-procedural-interaction-between-chaos-flesh-skin-and-chaos-cloth-layers-in-ue-5-8-without-external-dcc-tools/2737669

**Физика и симуляция**
- Jolt Physics: https://github.com/jrouwe/JoltPhysics
- Jolt — ограничения мягких тел: https://stephengold.github.io/jolt-jni-docs/jolt-jni-en/English/softbody.html
- UnrealJolt: https://github.com/Yadhu-S/UnrealJolt
- Newton: https://github.com/newton-physics/newton
- Newton SolverVBD: https://newton-physics.github.io/newton/1.2.0/api/_generated/newton.solvers.SolverVBD.html
- NVIDIA Warp: https://github.com/NVIDIA/warp
- Libuipc: https://github.com/spiriMirror/libuipc
- PhysX 5: https://github.com/NVIDIA-Omniverse/PhysX
- SOFA: https://www.sofa-framework.org/
- PositionBasedDynamics: https://github.com/InteractiveComputerGraphics/PositionBasedDynamics
- KawaiiPhysics: https://github.com/pafuhana1213/KawaiiPhysics

**Движение и анимация**
- ProtoMotions: https://github.com/NVlabs/ProtoMotions
- MaskedMimic: https://research.nvidia.com/labs/par/maskedmimic/
- Kimodo: https://research.nvidia.com/labs/sil/projects/kimodo
- Cascadeur: https://cascadeur.com/
- Ruckig: https://github.com/pantor/ruckig
- OMPL: https://ompl.kavrakilab.org/

**Контент**
- GarmentCode: https://github.com/maria-korosteleva/GarmentCode
- GarmentCode — статья: https://arxiv.org/abs/2306.03642
- GarmentCodeData: https://arxiv.org/abs/2405.17609
- Valentina: https://gitlab.com/smart-pattern/valentina/
- Seamly2D: https://flathub.org/apps/io.seamly.seamly2d
- ChatGarment: https://chatgarment.github.io/
- AIpparel: https://arxiv.org/abs/2412.03937
- U3M: https://help.browzwear.com/en/articles/13065606-u3m
- Плагин UE для выкроек и сшивания (студенческая работа): https://nccastaff.bournemouth.ac.uk/jmacey/MastersProject/MSc25/08/
- MPFB: https://static.makehumancommunity.org/mpfb/about.html
- Anny: https://github.com/naver/anny
- Blender: https://www.blender.org/
- Houdini: https://www.sidefx.com/products/houdini/
- Marvelous Designer: https://www.marvelousdesigner.com/
- Style3D Simulator: https://simulator.style3d.com/

**Референсы (не кандидаты):** MallangPhysics — https://github.com/wjsekrud/MallangPhysics

## G.6. Глоссарий

| Термин | Определение |
|---|---|
| Rest State | Ненагруженное состояние ткани: исходные длины и площади элементов, параметры материала; задаётся 2D-выкройкой |
| Initial Draped State | Начальная 3D-форма после размещения и сшивания; не является Rest State |
| Долевая нить; основа / уток / диагональ (warp / weft / bias) | Направления ткани, задающие анизотропию жёсткости |
| Припосадка, сборка | Намеренное соединение участков разной длины |
| Градуировка | Построение размерного ряда по таблице измерений; каждый размер — отдельный Rest State |
| Сшивание (draping/sewing) | Размещение деталей вокруг тела и симуляция соединения швов |
| Параметрическое семейство (одежды) | Предметы, порождаемые одной параметрической программой выкройки |
| Семейство гуманоидов (Humanoid Family) | Базовый меш, скелет, морфы, схема параметров, свойства тканей, правила коллайдеров, профиль переноса анимаций |
| Раскладка брони | Контуры пластин на теле с конструктивными параметрами креплений |
| Контрольный ресурс | Зафиксированный и независимо проверенный ресурс для runtime-исследований; не засчитывается гипотезе P |
| Входной контракт | Формат и правила входных данных ресурса |
| Override-данные | Ручные исправления как данные, применяемые при пересборке |
| Контактный лист | Пакет изображений/клипов вариантов для быстрого просмотра |
| Игровая / визуальная физика | Авторитетный контур игровых ограничений и детальная визуальная симуляция с переменным LOD |
| Ось S (S0–S4), S2+ | Уровни мягких тканей; S2+ — приближённая обратная связь без гарантии согласованности усилий |
| Ось C (C0–C3) | Уровни влияния одежды и брони на скелет и перемещение |
| Гипотеза E; уровни E-1…E-5 | Офлайн-физика → запечённые модели; уровни сложности модели (не этапы) |
| Гипотеза P | Производство всех ресурсов конвейером из входных данных |
| Поле ограничений | Запечённая модель сопротивления/обобщённых моментов, достижимости и области применимости |
| OOD (out-of-distribution) | Выход за область применимости обученной модели |
| Ложное разрешение / ложный запрет | Ошибки поля ограничений: допущено недопустимое движение / запрещено допустимое |
| Surrogate-модель | Компактная аппроксимация дорогой симуляции |
| Reduced-order модель | Модель в подпространстве малой размерности |
| Нейронное неявное поле | Непрерывное представление функции нейросетью |
| Constrained motion planning | Поиск траектории, удовлетворяющей ограничениям |
| Sim-to-sim gap | Расхождение поведения контроллера между физическими движками |
| VBD / AVBD | Vertex Block Descent (Chen et al., 2024) / Augmented VBD (Giles et al., 2025) |
| IPC | Incremental Potential Contact — контакт без взаимопроникновений при корректной начальной геометрии |
| XPBD | Extended Position Based Dynamics; используется в Chaos Cloth |
| DXF-AAMA / ASTM | Отраслевые варианты DXF для обмена выкройками |
| U3M | Открытый формат цифровой ткани с визуальными и физическими параметрами |
| GarmentCode | Python-библиотека (pygarment) для программирования параметрических выкроек |
| MCP | Model Context Protocol; в UE 5.8 — экспериментальный плагин редактора |
| Gauntlet | Фреймворк UE для автоматизированных сессий и тестов вне редактора |
| G0 / Agent Capability Test | Ворота проверки возможностей агентов до E2 |
| G2-R / G2-C | Ворота 2 для runtime-направления и для конвейера контента |
| Отложенный набор | Тела, позы и варианты, недоступные исполнителям; для итоговой проверки |
| Мета-тест оценщика | Проверка, что оценщик даёт `FAIL` на заведомо некорректных результатах |
| Агент-верификатор | Агент другой модели, независимо проверяющий методику, неизменность измерений и воспроизводимость |
| Карточка операции | Задача для человека с инструкцией и критерием выполнения |
| Класс ошибки | Физика / контент / инфраструктура / агент |
