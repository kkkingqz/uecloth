"""Входные поля профиля Anny. Проверяются до запуска UE и загрузки Torch."""
import math
import re

CHANNELS = ('weight', 'muscle', 'proportions', 'cupsize', 'firmness', 'gender')
BASE_PHENOTYPES = {'weight', 'muscle', 'proportions', 'gender', 'height', 'age'}
ALL_PHENOTYPES = BASE_PHENOTYPES | {'cupsize', 'firmness', 'asian', 'african', 'caucasian'}
BODY_2403 = dict(rig='makehuman-noexpression', topology='anny', skinning_method='lbs')
DEFAULT_MODEL = dict(**BODY_2403, phenotypes='all', local_changes='all')
POSES = ('world', 'local-bone-world', 'local-bone', 'local-ref', 'world-orient')
WAIST = 'measure-waist-circ-incr'
# Разрешение сборки кожи под голову MetaHuman. Карты для UE всегда 4096: 8192 собирается и уменьшается.
SKIN_RESOLUTION = 8192
# Масштаб головы MetaHuman: по объёму головы выше среза или по высоте от среза до макушки.
HEAD_SCALE = 'volume'
# Множитель масштаба головы MetaHuman. По объёму голова получалась мельче на глаз, по умолчанию +10%.
HEAD_SCALE_FACTOR = 1.1
# Посадка головы: crown — макушка MetaHuman на макушке Anny, neck — прежний шов между neck02 и neck01.
HEAD_SEAT = 'crown'
# Значения по умолчанию, которые записываются в request.json и manifest.json для повторного запуска.
DEFAULTS = dict(skin_resolution=SKIN_RESOLUTION, head_scale=HEAD_SCALE, head_scale_factor=HEAD_SCALE_FACTOR,
                head_seat=HEAD_SEAT, neck_offset_cm=0.)
# Грубые пределы ловят опечатки и единицы измерения. Точный диапазон Anny проверяется при подборе.
LIMITS = dict(height_cm=(50, 250), morphological_age=(0, 120), waist_mm=(200, 2500))


def number(key, value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f'Нужно конечное число для {key}')
    return float(value)


def model_options(options):
    if not isinstance(options, dict):
        raise ValueError('model должен быть объектом настроек anny.Anny')
    unknown = options.keys() - DEFAULT_MODEL.keys() - {
        'facial_actions', 'pose_parameterization', 'phenotype_blendshapes', 'extrapolate_phenotypes'}
    if unknown:
        raise ValueError(f'Неизвестные параметры model {sorted(unknown)}')
    config = {**DEFAULT_MODEL, **options}
    for key, expected in BODY_2403.items():
        if config[key] != expected:
            raise ValueError(f'Для тела 2403 требуется model.{key} = {expected}')
    if config['phenotypes'] not in ('all', 'default'):
        raise ValueError('model.phenotypes должен быть all или default')
    if config.get('pose_parameterization', 'local-ref') not in POSES:
        raise ValueError('Некорректный model.pose_parameterization')
    if type(config.get('extrapolate_phenotypes', False)) is not bool:
        raise ValueError('model.extrapolate_phenotypes должен быть логическим')
    basis = config.get('phenotype_blendshapes', 'compact')
    if basis not in ('compact', 'original') and not (type(basis) is int and basis > 0):
        raise ValueError('Для model.phenotype_blendshapes нужны compact, original или положительный ранг')
    for key, choices in [('local_changes', ('all', 'default', 'none')), ('facial_actions', ('all', 'none'))]:
        value = config.get(key, 'none')
        if isinstance(value, list):
            if all(isinstance(x, str) and x for x in value) and len(set(value)) == len(value):
                continue
        elif value in choices:
            continue
        raise ValueError(f'Некорректный набор каналов model.{key}')
    return config


def validate(data, default_id):
    if not isinstance(data, dict):
        raise ValueError('Ожидается один объект JSON')
    allowed = {*CHANNELS, 'height_cm', 'waist_mm', 'local_changes', 'description', 'id',
               'morphological_age', 'skin_seed', 'skin_resolution', 'head_scale', 'head_scale_factor',
               'head_seat', 'neck_offset_cm', 'model', 'phenotype_kwargs',
               'local_changes_kwargs'}
    unknown = set(data) - allowed
    if unknown:
        raise ValueError(f'Неизвестные параметры {sorted(unknown)}')
    for key in ('local_changes', 'phenotype_kwargs', 'local_changes_kwargs'):
        if key in data and not isinstance(data[key], dict):
            raise ValueError(f'{key} должен быть объектом')
    config = model_options(data.get('model', {}))
    direct = 'phenotype_kwargs' in data
    p = dict(id=default_id, skin_seed=1729) if direct else dict(
        id=default_id, gender=1., morphological_age=25, local_changes={}, skin_seed=1729)
    p.update(data)
    if 'model' in p:
        p['model'] = config
    if not isinstance(p['id'], str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_]*', p['id']):
        raise ValueError('id должен начинаться с латинской буквы и содержать только буквы A–Z, a–z, цифры и _')
    if not isinstance(p.get('description', ''), str):
        raise ValueError('description должна быть строкой')
    if type(p['skin_seed']) is not int or not 0 <= p['skin_seed'] < 2**32:
        raise ValueError('skin_seed должен быть целым от 0 до 4294967295')
    resolution = p.get('skin_resolution', SKIN_RESOLUTION)
    if type(resolution) is not int or resolution not in (4096, 8192):
        raise ValueError('skin_resolution должен быть 4096 или 8192')
    if p.get('head_scale', HEAD_SCALE) not in ('volume', 'height'):
        raise ValueError('head_scale должен быть volume или height')
    if not .5 <= number('head_scale_factor', p.get('head_scale_factor', HEAD_SCALE_FACTOR)) <= 2:
        raise ValueError('head_scale_factor должен быть от 0.5 до 2')
    if p.get('head_seat', HEAD_SEAT) not in ('crown', 'neck'):
        raise ValueError('head_seat должен быть crown или neck')
    if not -10 <= number('neck_offset_cm', p.get('neck_offset_cm', 0.)) <= 10:
        raise ValueError('neck_offset_cm должен быть от −10 до 10')

    # В прямом вызове пропущенные коэффициенты заполняет Anny (0.5).
    # Старый формат с физическими величинами сохраняет прежние обязательные поля.
    params = p.get('phenotype_kwargs', {}).copy()
    if direct and 'height_cm' in p and all(key in p for key in CHANNELS if key != 'gender'):
        # При дополнении полного старого профиля не меняем его пол и возраст.
        if 'gender' not in params:
            p.setdefault('gender', 1.)
        if 'age' not in params:
            p.setdefault('morphological_age', 25)
    for key in CHANNELS:
        if direct and key not in p:
            continue
        if key in params:
            raise ValueError(f'Задайте только одно поле из {key} и phenotype_kwargs.{key}')
        params[key] = p.pop(key) if direct else p.get(key)
    for key, alias in [('height_cm', 'height'), ('morphological_age', 'age'), ('waist_mm', None)]:
        if key not in p and (direct or key == 'waist_mm'):
            continue
        if alias in params:
            raise ValueError(f'Задайте только одно поле из {key} и phenotype_kwargs.{alias}')
        lo, hi = LIMITS[key]
        if not lo < number(key, p.get(key)) <= hi:
            raise ValueError(f'{key} должен быть больше {lo} и не больше {hi}')
    allowed_params = ALL_PHENOTYPES if config['phenotypes'] == 'all' else BASE_PHENOTYPES
    unknown = params.keys() - allowed_params
    if unknown:
        raise ValueError(f'Недоступные каналы phenotype_kwargs {sorted(unknown)}')
    for key, value in params.items():
        value = number(key, value)
        if not config.get('extrapolate_phenotypes') and not 0 <= value <= 1:
            raise ValueError(f'{key} вне диапазона 0…1')
        params[key] = value
    if direct:
        p['phenotype_kwargs'] = params
    else:
        p.update(params)

    local = p.get('local_changes', {}).copy()
    duplicates = local.keys() & p.get('local_changes_kwargs', {}).keys()
    if duplicates:
        raise ValueError(f'Повтор каналов local_changes и local_changes_kwargs {sorted(duplicates)}')
    local.update(p.get('local_changes_kwargs', {}))
    for key, value in local.items():
        value = number(key, value)
        if not -1 <= value <= 1:
            raise ValueError(f'{key} вне диапазона −1…1')
        local[key] = value
    if 'waist_mm' in p and WAIST in local:
        raise ValueError(f'Задайте талию одним способом, через waist_mm или {WAIST}')
    needed = set(local) | ({WAIST} if 'waist_mm' in p else set())
    channels = config['local_changes']
    if channels == 'none' and needed:
        raise ValueError('Включите нужные локальные каналы в model.local_changes')
    if isinstance(channels, list) and needed.difference(channels):
        raise ValueError(f'В model.local_changes отсутствуют {sorted(needed.difference(channels))}')
    if direct or 'local_changes_kwargs' in p:
        p.pop('local_changes', None)
        p['local_changes_kwargs'] = local
    else:
        p['local_changes'] = local
    return p


def with_defaults(p):
    """Профиль с фактическими значениями настроек сборки, включая значения по умолчанию."""
    return {**p, **{k: p.get(k, v) for k, v in DEFAULTS.items()}}


def head_options(profile):
    """Убрать из профиля настройки головы и вернуть аргументы fit_mira.place."""
    profile.pop('skin_resolution', None)
    return dict(mode=profile.pop('head_scale', HEAD_SCALE),
                factor=profile.pop('head_scale_factor', HEAD_SCALE_FACTOR),
                seat=profile.pop('head_seat', HEAD_SEAT),
                neck_offset_cm=profile.pop('neck_offset_cm', 0.))
