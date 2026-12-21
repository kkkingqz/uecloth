"""Формат пакетов тела и движений. У разных ригов бывает одинаковое число костей."""

# Версия -> число костей, число весов на вершину в буфере UE.
LAYOUTS = {2401: (104, 8), 2402: (163, 12), 2403: (104, 12)}


def layout(labels):
    names = set(labels)
    if len(names) != len(labels):
        raise ValueError('Повторяющиеся имена костей')
    has_breasts = {'breast.L', 'breast.R'} <= names
    has_eyes = {'eye.L', 'eye.R'} <= names
    version = {(104, False, True): 2401, (163, True, True): 2402,
               (104, True, False): 2403}[len(labels), has_breasts, has_eyes]
    return version, LAYOUTS[version][1]
