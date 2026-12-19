"""Fabric catalogue: physical characteristics and starting values for Chaos.

Physical values are typical ranges for each kind of fabric, not lab tests of
a particular cloth. stretch_pct is the usable elongation under light hand
load (about what a garment uses on the body), warp = along the grain line,
weft = across it, bias = at 45 degrees. bending is KES-F B per unit width,
gf*cm2/cm; shear is KES-F G, gf/(cm*deg); friction is the kinetic
coefficient against dry skin; drape is the drape coefficient, %.

The Chaos block uses the keys of the project's fitting room
(Source/TRP/Private/FittingRoom/Catalog.cpp) and of
Source/TRP/Public/Garment/PatternCloth.h. It is derived by fixed rules from
the physical values (see chaos()) and is NOT calibrated: the project treats
warp=weft=100, bias=40, bend=0.25 as its reference knit of 170 g/m2, and the
rules keep that reference.
"""
import math

F = {}


def fab(id, name, composition, construction, weight, thickness, warp, weft, bias, recovery,
        bending, shear, friction, drape, damping=0.10, note=''):
    F[id] = dict(id=id, name=name, composition=composition, construction=construction,
                 weight_g_m2=weight, thickness_mm=thickness,
                 stretch_pct=dict(warp=warp, weft=weft, bias=bias), recovery_pct=recovery,
                 bending_B=bending, shear_G=shear, friction_skin=friction, drape_pct=drape,
                 damping=damping, note=note)


# knits ------------------------------------------------------------------
fab('jersey_cotton', 'Кулирная гладь', 'хлопок 100%', 'трикотаж, кулирная гладь', 150, 0.50,
    10, 30, 30, 80, (0.02, 0.04), (0.3, 0.6), 0.40, (35, 45))
fab('jersey_ce', 'Кулирка с эластаном', 'хлопок 95%, эластан 5%', 'трикотаж, кулирная гладь', 200, 0.55,
    25, 60, 45, 95, (0.02, 0.04), (0.3, 0.5), 0.42, (35, 45))
fab('jersey_viscose', 'Вискозный трикотаж', 'вискоза 95%, эластан 5%', 'трикотаж, кулирная гладь', 190, 0.50,
    30, 70, 50, 92, (0.010, 0.020), (0.2, 0.4), 0.38, (25, 35), damping=0.08)
fab('rib', 'Рибана 1×1', 'хлопок 95%, эластан 5%', 'трикотаж, ластик 1×1', 220, 0.80,
    20, 100, 50, 95, (0.03, 0.05), (0.3, 0.5), 0.42, (40, 50),
    note='Основная растяжимость поперёк петельных столбиков, в бейках и манжетах столбики идут поперёк полосы.')
fab('french_terry', 'Футер двухнитка', 'хлопок 100%', 'трикотаж, футер петля', 260, 1.00,
    10, 35, 30, 80, (0.06, 0.10), (0.6, 1.0), 0.45, (50, 60), damping=0.12)
fab('fleece', 'Футер трёхнитка с начёсом', 'хлопок 80%, полиэстер 20%', 'трикотаж, футер с начёсом', 320, 1.60,
    8, 25, 25, 75, (0.08, 0.14), (0.8, 1.2), 0.48, (55, 65), damping=0.15)
fab('sweater_knit', 'Вязаное полушерстяное полотно', 'шерсть 30%, акрил 70%', 'вязаный трикотаж, гладь', 300, 2.00,
    30, 60, 50, 80, (0.04, 0.08), (0.4, 0.8), 0.50, (40, 50), damping=0.14)
fab('cotton_modal', 'Бельевой хлопок-модал', 'хлопок 45%, модал 50%, эластан 5%', 'трикотаж, кулирная гладь', 170, 0.45,
    40, 80, 60, 95, (0.010, 0.025), (0.2, 0.4), 0.40, (25, 35))
fab('microfiber', 'Бельевая микрофибра', 'полиамид 80%, эластан 20%', 'трикотаж, основовязаное трико', 180, 0.40,
    80, 120, 100, 97, (0.008, 0.015), (0.2, 0.3), 0.35, (25, 35), damping=0.08)
fab('power_mesh', 'Сетка высокой упругости', 'полиамид 75%, эластан 25%', 'основовязаная сетка', 150, 0.40,
    90, 120, 100, 98, (0.010, 0.020), (0.2, 0.3), 0.40, (30, 40),
    note='Даёт заметное давление на тело при растяжении 10–30%.')
fab('lace', 'Эластичное кружево', 'полиамид 85%, эластан 15%', 'кружевное полотно', 110, 0.50,
    40, 100, 70, 92, (0.006, 0.015), (0.2, 0.4), 0.42, (25, 35), damping=0.08,
    note='Края изделий обычно по фестону кружева без резинки.')
fab('swim', 'Бифлекс', 'полиамид 80%, эластан 20%', 'трикотаж, основовязаное трико', 200, 0.50,
    100, 150, 120, 97, (0.010, 0.020), (0.2, 0.3), 0.33, (25, 35), damping=0.08)
fab('swim_lining', 'Подкладочное трико для купальников', 'полиамид 85%, эластан 15%', 'трикотаж, трико', 120, 0.30,
    80, 120, 100, 95, (0.005, 0.010), (0.1, 0.2), 0.35, (20, 30), damping=0.08)
fab('sport', 'Спортивный интерлок', 'полиэстер 78%, эластан 22%', 'трикотаж, интерлок', 240, 0.60,
    80, 110, 90, 97, (0.020, 0.035), (0.3, 0.5), 0.42, (35, 45))
fab('duoplex', 'Бельевой дуплекс для центра бюстгальтера', 'полиамид 90%, эластан 10%', 'трикотаж, плотное трико', 160, 0.35,
    10, 30, 20, 95, (0.02, 0.04), (0.4, 0.6), 0.35, (40, 50))
fab('elastic', 'Бельевая резинка', 'полиамид 70%, эластан 30%', 'тканая или вязаная лента', 400, 1.00,
    120, 5, 20, 97, (0.05, 0.10), (0.5, 1.0), 0.45, (60, 80),
    note='Лента: растяжимость вдоль полосы. В деталях долевая нить идёт вдоль ленты.')
fab('foam', 'Поролон для чашек', 'полиуретан, дублированный трико', 'формованный спейсер 3,5 мм', 190, 3.50,
    5, 5, 8, 90, (1.0, 2.5), (2.0, 4.0), 0.40, (85, 95), damping=0.20,
    note='В изделии чашка формуется заранее. Плоская выкройка даёт только развёртку.')
fab('faux_leather', 'Экокожа на трикотажной основе', 'полиуретан 60%, полиэстер 40% (основа)',
    'плёнка ПУ на трикотажной основе', 300, 0.80, 3, 15, 10, 85, (0.3, 0.6), (2.0, 4.0), 0.45, (70, 85),
    damping=0.14, note='Трение указано для изнаночной трикотажной стороны, которая касается кожи.')
# wovens ------------------------------------------------------------------
fab('poplin', 'Поплин стрейч', 'хлопок 97%, эластан 3%', 'ткань, полотняное переплетение', 120, 0.22,
    1, 8, 12, 90, (0.05, 0.09), (0.6, 1.2), 0.38, (55, 65))
fab('challis', 'Штапель', 'вискоза 100%', 'ткань, полотняное переплетение', 125, 0.25,
    1, 3, 12, 60, (0.02, 0.04), (0.4, 0.8), 0.36, (30, 40), damping=0.08)
fab('satin', 'Атлас (шармёз)', 'полиэстер 100%', 'ткань, атласное переплетение', 95, 0.20,
    1, 3, 25, 60, (0.010, 0.020), (0.3, 0.6), 0.25, (25, 35), damping=0.07,
    note='Комбинация кроится по косой: растяжимость вдоль тела около 25%.')
fab('chiffon', 'Шифон', 'полиэстер 100%', 'ткань, креповое полотняное', 55, 0.12,
    1, 2, 15, 60, (0.003, 0.008), (0.2, 0.4), 0.30, (15, 25), damping=0.06)
fab('linen', 'Лён', 'лён 100%', 'ткань, полотняное переплетение', 180, 0.35,
    1, 3, 10, 50, (0.15, 0.35), (1.5, 3.0), 0.42, (65, 75), damping=0.12)
fab('denim_stretch', 'Деним стрейч 9,5 oz', 'хлопок 98%, эластан 2%', 'ткань, саржа 3/1', 330, 0.75,
    2, 25, 15, 88, (0.4, 0.8), (2.0, 4.0), 0.40, (70, 85), damping=0.12)
fab('denim', 'Деним 12 oz', 'хлопок 100%', 'ткань, саржа 3/1', 400, 0.90,
    1, 3, 8, 60, (0.8, 1.5), (3.0, 5.0), 0.40, (80, 90), damping=0.14)
fab('suiting', 'Костюмная стрейч', 'полиэстер 63%, вискоза 33%, эластан 4%', 'ткань, саржа', 250, 0.45,
    2, 15, 12, 90, (0.10, 0.20), (1.0, 2.0), 0.36, (55, 65))

SOURCES = {
    'friction': 'Gerhardt L.-C. и др., Skin-textile friction and skin elasticity in young and aged persons, '
                'Skin Res Technol 2009, PMID 19624425: средние коэффициенты трения кожа–ткань 0,30–0,43.',
    'project': 'Базовая ткань проекта: 170 г/м², основа и уток 100, косая 40, изгиб 0,25 '
               '(Source/TRP/Public/Garment/PatternCloth.h, FittingRoom/Catalog.cpp).',
    'typical': 'Поверхностная плотность, толщина, растяжимость, изгиб и сдвиг: типовые справочные '
               'диапазоны для этих видов полотна, без измерений конкретных тканей.',
}


def chaos(f):
    """Starting values in the units of the fitting room fields."""
    def k(s, ref):
        return max(5.0, min(4000.0, ref*30.0/max(s, 0.5)))
    B = math.sqrt(f['bending_B'][0]*f['bending_B'][1])
    s = f['stretch_pct']
    return dict(
        warp=round(k(s['warp'], 100), 1), weft=round(k(s['weft'], 100), 1),
        bias=round(max(1.0, min(1600.0, 40*30.0/max(s['bias'], 0.5))), 1),
        bend=round(max(0.01, min(1.0, 0.25*(B/0.03)**0.4)), 3),
        density_g_m2=f['weight_g_m2'], damping=f['damping'], spring_damping=0.1,
        friction=f['friction_skin'],
        thickness_mm=round(max(1.0, min(4.0, 1.0+1.2*f['thickness_mm'])), 2),
        stretch_profile=dict(across=round(min(1.0, s['weft']/100), 2), along=round(min(1.0, s['warp']/100), 2)))


PRESET_KEYS = ['warp', 'weft', 'bias', 'bend', 'density_g_m2', 'damping', 'spring_damping', 'friction',
               'thickness_mm', 'pressure', 'depth_scale', 'volume', 'attack', 'recovery', 'gain',
               'frequency', 'drag', 'travel']
TISSUE_DEFAULTS = dict(pressure=0.86, depth_scale=1, volume=0.55, attack=0.32, recovery=0.16, gain=1,
                       frequency=1, drag=1, travel=1)


def preset(f):
    """TRP_PRESET_1 text for the fitting room; tissue fields keep the defaults."""
    c = chaos(f)
    v = {**TISSUE_DEFAULTS, **{k: c[k] for k in PRESET_KEYS[:9]}}
    lines = ['TRP_PRESET_1', f"fabric {f['id']}"]+[f'{k}={v[k]:.9g}' for k in PRESET_KEYS]
    return '\n'.join(lines)+'\n'
