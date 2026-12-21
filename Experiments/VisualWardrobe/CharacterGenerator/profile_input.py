"""Входные поля одного профиля. ID используется в путях Anny и Unreal."""
import math
import re

CHANNELS = ('weight', 'muscle', 'proportions', 'cupsize', 'firmness', 'gender')


def validate(data, default_id):
    if not isinstance(data, dict):
        raise ValueError('Ожидается один объект JSON')
    allowed = {*CHANNELS, 'height_cm', 'waist_mm', 'local_changes', 'description', 'id',
               'morphological_age', 'skin_seed'}
    unknown = set(data) - allowed
    if unknown:
        raise ValueError(f'Неизвестные параметры {sorted(unknown)}')
    p = dict(id=default_id, gender=1., morphological_age=25, local_changes={}, skin_seed=1729)
    p.update(data)
    if not isinstance(p['id'], str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_]*', p['id']):
        raise ValueError('id должен начинаться с латинской буквы и содержать только буквы A–Z, a–z, цифры и _')
    if not isinstance(p.get('description', ''), str) or not isinstance(p['local_changes'], dict):
        raise ValueError('description — строка, local_changes — объект')
    if type(p['skin_seed']) is not int or not 0 <= p['skin_seed'] < 2**32:
        raise ValueError('skin_seed должен быть целым от 0 до 4294967295')

    def number(key, value):
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f'Нужно конечное число для {key}')
        return value

    for key in CHANNELS:
        if not 0 <= number(key, p.get(key)) <= 1:
            raise ValueError(f'{key} вне диапазона 0…1')
        p[key] = float(p[key])
    for key in ('height_cm', 'morphological_age', 'waist_mm'):
        if key == 'waist_mm' and key not in p:
            continue
        if number(key, p.get(key)) <= 0:
            raise ValueError(f'{key} должен быть положительным')
    p['local_changes'] = p['local_changes'].copy()
    for key, value in p['local_changes'].items():
        if not -1 <= number(key, value) <= 1:
            raise ValueError(f'{key} вне диапазона −1…1')
        p['local_changes'][key] = float(value)
    if 'waist_mm' in p and 'measure-waist-circ-incr' in p['local_changes']:
        raise ValueError('Задайте талию одним способом, через waist_mm или measure-waist-circ-incr')
    return p
