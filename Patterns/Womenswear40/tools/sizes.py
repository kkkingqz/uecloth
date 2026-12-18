"""Body measurements of the three sizes, mm.

Height, bust and hips follow the typical female figures of GOST 31396-2009
(height 164, bust 88/92/96 = Russian sizes 44/46/48, hips of the third
fullness group = bust + 10). The remaining girths and lengths are not in that
standard: they are derived for this set from ordinary proportions and graded
with a constant step. They are working values, not survey data.
"""

SIZES = ('S', 'M', 'L')

BODY = {
    'S': dict(ru_size=44, height=1640, bust=880, underbust=720, waist=700, hips=980,
              neck=340, head=560, shoulder_span=370, shoulder_slope=45, back_waist=400,
              bust_span=180, hps_to_bust=255, waist_to_hip=200, biceps=265, wrist=150,
              arm_length=585, crotch_depth=260, thigh=560, knee=350, calf=330, ankle=220,
              waist_to_knee=580, waist_to_floor=1030),
    'M': dict(ru_size=46, height=1640, bust=920, underbust=760, waist=740, hips=1020,
              neck=350, head=565, shoulder_span=380, shoulder_slope=45, back_waist=405,
              bust_span=188, hps_to_bust=262, waist_to_hip=200, biceps=280, wrist=155,
              arm_length=590, crotch_depth=265, thigh=590, knee=365, calf=345, ankle=225,
              waist_to_knee=585, waist_to_floor=1035),
    'L': dict(ru_size=48, height=1640, bust=960, underbust=800, waist=780, hips=1060,
              neck=360, head=570, shoulder_span=390, shoulder_slope=45, back_waist=410,
              bust_span=196, hps_to_bust=269, waist_to_hip=205, biceps=295, wrist=160,
              arm_length=595, crotch_depth=270, thigh=620, knee=380, calf=360, ankle=230,
              waist_to_knee=590, waist_to_floor=1040),
}

LABELS = dict(
    ru_size='Российский размер', height='Рост', bust='Обхват груди', underbust='Обхват под грудью',
    waist='Обхват талии', hips='Обхват бёдер', neck='Обхват шеи', head='Обхват головы',
    shoulder_span='Ширина плеч между плечевыми точками', shoulder_slope='Скос плеча',
    back_waist='Длина спины до талии от основания шеи', bust_span='Расстояние между центрами груди',
    hps_to_bust='От основания шеи до центра груди', waist_to_hip='От талии до линии бёдер',
    biceps='Обхват плеча', wrist='Обхват запястья', arm_length='Длина руки от плечевой точки до запястья',
    crotch_depth='Высота сидения', thigh='Обхват бедра', knee='Обхват колена', calf='Обхват икры',
    ankle='Обхват щиколотки', waist_to_knee='От талии до колена', waist_to_floor='От талии до пола',
)

SOURCE = {
    'height,bust,hips': 'ГОСТ 31396-2009, типовые фигуры женщин: рост 164, обхват груди 88/92/96, '
                        'обхват бёдер третьей полнотной группы. Веб-копия таблицы 3 разобрана неполно, '
                        'значения бёдер стоит сверить с оригиналом стандарта.',
    'other': 'Производные значения этого набора: обычные пропорции типовой фигуры роста 164 '
             'с постоянным шагом градации. Не данные антропометрического обследования.',
}
