"""The 55 garments. Each function drafts one size from body measurements m.

Fabric roles: every piece names a fabric id from fabrics.py directly.
"""
from blocks import (Garment, Piece, torso, torso_measures, sleeve, band, rect, trousers,
                    skirt_half, add_dart, briefs, triangle_cups, underwire_cups, straps, hood)
from geom import Pen, Edge, mirror_full, orient
import math

CATALOG = []


def garment(code, name, category, fit, main, desc):
    def deco(fn):
        CATALOG.append(dict(id=code, name=name, category=category, fit=fit, main_fabric=main,
                            description=desc, fn=fn))
        return fn
    return deco


def free_edges(G):
    used = set()
    for s in G.seams:
        used.update(s['a']+s['b'])
    out = []
    for p in G.pieces.values():
        for e in p.edges:
            r = f'{p.name}.{e.name}'
            if r not in used:
                out.append(r)
    return out


def finish_rest(G, kind, **kw):
    for r in free_edges(G):
        if r not in G.finish:
            G.fin(r, kind, **kw)


def elastic(G, refs, ratio=0.9, width=10, **kw):
    G.fin(refs, 'elastic', ratio=ratio, width_mm=width, **kw)


def neckband(G, t, ratio=0.85, height=18, fabric='rib'):
    band(G, 'neckband', [('neck', t['neck'], None)], height, attach='bottom', ratio=ratio, fabric=fabric)


def hem_band(G, t, ratio=0.85, height=60, fabric='rib'):
    band(G, 'hem_band', [('hem', t['hem_front']+t['hem_back'], None)], height, attach='top',
         ratio=ratio, fabric=fabric)


def cuffs(G, ratio=0.75, height=60, fabric='rib', ring=True, closure=None, layers=2, grain=(0, 1), kind=None):
    for s in 'LR':
        band(G, f'cuff_{s}', [('sleeve', [f'sleeve_{s}.hem'], None)], height, attach='top', ratio=ratio,
             fabric=fabric, ring=ring, closure=closure, layers=layers, grain=grain, kind=kind)


def waistband(G, segs, height, ratio=1.0, fabric='main', ring=True, closure=None, kind=None,
              grain=(1, 0), layers=2):
    band(G, 'waistband', segs, height, attach='bottom', ratio=ratio, fabric=fabric, ring=ring,
         closure=closure, kind=kind, grain=grain, layers=layers)


def waist_segs_trousers(t, start='CB'):
    w = t['waist']
    if len(w) == 4:
        segs = [('back_R', [w[0]], None), ('front_R', [w[1]], None), ('front_L', [w[2]], None), ('back_L', [w[3]], None)]
    else:
        segs = [('back_R', w[0:2], None), ('front_R', w[2:4], None), ('front_L', w[4:6], None), ('back_L', w[6:8], None)]
    if start == 'CF':
        segs = segs[2:]+segs[:2]
    return segs


def g_m(m, k):
    """grade: offset from size S for measurement k."""
    from sizes import BODY
    return m[k]-BODY['S'][k]


# =============================================================== underwear

@garment('W01', 'Трусы-слипы средней посадки', 'бельё', 'облегающая', 'cotton_modal',
         'Перед, спинка и двойная ластовица. Пояс и вырезы для ног на бельевой резинке.')
def w01(m):
    G = Garment()
    d = g_m(m, 'crotch_depth')
    r = briefs(G, m, top_f=0.45, e=-0.12, side_h=85, front_len=160+0.5*d, back_len=212+0.7*d,
               gusset=(60, 75, 130), fabric='cotton_modal', gusset_fabric='jersey_cotton')
    elastic(G, r['top'], 0.88, 10)
    elastic(G, r['leg_L']+r['leg_R'], 0.9, 8)
    return G


@garment('W02', 'Трусы-бикини низкой посадки', 'бельё', 'облегающая', 'microfiber',
         'Низкий пояс на линии бёдер, узкие боковые части.')
def w02(m):
    G = Garment()
    d = g_m(m, 'crotch_depth')
    r = briefs(G, m, top_f=0.85, e=-0.12, side_h=45, front_len=118+0.5*d, back_len=172+0.7*d,
               gusset=(55, 70, 125), fabric='microfiber', gusset_fabric='jersey_cotton')
    elastic(G, r['top'], 0.9, 8)
    elastic(G, r['leg_L']+r['leg_R'], 0.92, 8)
    return G


@garment('W03', 'Стринги', 'бельё', 'облегающая', 'microfiber',
         'Перед бикини, узкая задняя часть-треугольник, ластовица сужается к спинке.')
def w03(m):
    G = Garment()
    d = g_m(m, 'crotch_depth')
    r = briefs(G, m, top_f=0.8, e=-0.12, side_h=40, front_len=125+0.5*d, back_len=200+0.7*d,
               gusset=(55, 22, 115), back_width_k=1.0, thong=True, fabric='microfiber',
               gusset_fabric='jersey_cotton')
    elastic(G, r['top'], 0.9, 8)
    elastic(G, r['leg_L']+r['leg_R'], 0.9, 6)
    return G


@garment('W04', 'Трусы-шорты', 'бельё', 'облегающая', 'cotton_modal',
         'Короткие штанины на 5 см ниже промежности, шов по середине переда и спинки.')
def w04(m):
    G = Garment()
    t = trousers(G, m, inseam_to=m['crotch_depth']+55, eh=-0.12, ew=-0.12, rise=-50, k_crotch=0.55,
                 back_rise=15, fabric='cotton_modal',
                 waist_girth=m['waist']+0.4*(m['hips']-m['waist']))
    elastic(G, t['waist'], 0.9, 25, note='мягкая широкая резинка по поясу')
    G.fin(t['hem_L']+t['hem_R'], 'coverstitch', width_mm=15)
    return G


@garment('W05', 'Утягивающие трусы высокой посадки', 'бельё', 'облегающая', 'power_mesh',
         'Верх по талии, сетка высокой упругости даёт давление на живот и бёдра.')
def w05(m):
    G = Garment()
    d = g_m(m, 'crotch_depth')
    r = briefs(G, m, top_f=0.0, e=-0.15, side_h=150, front_len=215+0.5*d, back_len=270+0.7*d,
               gusset=(60, 75, 130), fabric='power_mesh', gusset_fabric='jersey_cotton')
    elastic(G, r['top'], 0.92, 25)
    elastic(G, r['leg_L']+r['leg_R'], 0.95, 10)
    return G


@garment('W06', 'Кружевные трусы', 'бельё', 'облегающая', 'lace',
         'Средне-низкая посадка, края по фестону кружева без резинки.')
def w06(m):
    G = Garment()
    d = g_m(m, 'crotch_depth')
    r = briefs(G, m, top_f=0.6, e=-0.10, side_h=65, front_len=145+0.5*d, back_len=195+0.7*d,
               gusset=(58, 72, 128), fabric='lace', gusset_fabric='jersey_cotton')
    G.fin(r['top']+r['leg_L']+r['leg_R'], 'scallop', note='фестонный край кружева, без резинки')
    return G


@garment('W07', 'Бралетт с треугольными чашками', 'бельё', 'облегающая', 'lace',
         'Чашки без косточек и поролона на резинке под грудью, бретели из резинки, застёжка на спинке.')
def w07(m):
    G = Garment()
    base = m['underbust']/4+15
    height = 0.13*m['bust']+50
    c = triangle_cups(G, m, base=base, height=height, fabric='lace')
    cups = G.length('cup_L.bottom')
    total = m['underbust']*0.88
    back = (total-2*cups-20)/2
    segs = [('cb_R', None, 70), ('strap_R', None, 12), ('side_R', None, back-82),
            ('cup_R', ['cup_R.bottom'], None), ('gap', None, 20), ('cup_L', ['cup_L.bottom'], None),
            ('side_L', None, back-82), ('strap_L', None, 12), ('cb_L', None, 70)]
    band(G, 'underband', segs, 30, attach='top', ring=False, fabric='elastic', layers=1, grain=(1, 0),
         closure=dict(type='hooks', overlap_mm=20, note='для симуляции можно сварить как шов'))
    L = (m['hps_to_bust']-100+0.215*m['bust']+70)*0.9
    straps(G, {s: (f'cup_{s}.apex', f'underband.top_strap_{s}') for s in 'LR'}, L, 12, 'elastic')
    elastic(G, ['cup_L.inner', 'cup_L.outer', 'cup_R.inner', 'cup_R.outer'], 0.95, 8,
            note='пико-резинка')
    G.measures.append(('underbust', [('underband', 15)], m['underbust']))
    return G


@garment('W08', 'Бюстгальтер на косточках с двухшовной чашкой', 'бельё', 'облегающая', 'foam',
         'Нижняя и верхняя части чашки из поролона, каркас с косточками, крылья из сетки, застёжка на крючки.')
def w08(m):
    G = Garment()
    r = underwire_cups(G, m, fabric='foam', frame_fabric='power_mesh')
    L = (m['hps_to_bust']-110+0.215*m['bust']+50)*0.9
    straps(G, {s: (r['strap_front'][s], r['strap_back'][s]) for s in 'LR'}, L, 12, 'elastic')
    elastic(G, ['upper_cup_L.neck', 'upper_cup_R.neck', 'upper_cup_L.outer', 'upper_cup_R.outer'], 0.97, 8)
    G.fin(['upper_cup_L.inner', 'upper_cup_R.inner', 'frame.gore'], 'binding', width_mm=6)
    elastic(G, ['frame.wing_L', 'frame.wing_R'], 0.95, 10)
    elastic(G, 'frame.bottom', 0.95, 15, note='плюшевая резинка по низу')
    return G


@garment('W09', 'Спортивный топ', 'бельё', 'облегающая', 'sport',
         'Перед с округлым вырезом, спинка-борцовка, широкая резинка под грудью.')
def w09(m):
    G = Garment()
    t = torso(G, m, length=0.215*m['bust']+10+80, eb=-0.12, ew=-0.12, eh=0, neck='scoop', nd=110, bnd=60,
              arm='tank', back_arm='racer', ad_add=-10, fabric='sport')
    band(G, 'underband', [('hem', t['hem_front']+t['hem_back'], None)], 40, attach='top', ratio=0.9,
         fabric='sport', layers=2)
    elastic(G, [t['neck'][0], t['neck'][1]]+t['armhole']['L'][0]+t['armhole']['L'][1]+t['armhole']['R'][0]
            + t['armhole']['R'][1], 0.92, 10, note='окантовка с резинкой')
    torso_measures(G, t, m, ('bust',))
    return G


@garment('W10', 'Боди с длинным рукавом', 'бельё', 'облегающая', 'jersey_viscose',
         'Цельный лиф с трусиковой частью, шов в шаге, застёжка-кнопки в шаге закрыта.')
def w10(m):
    G = Garment()
    t = torso(G, m, length=700, eb=-0.08, ew=-0.08, eh=-0.08, neck='scoop', nd=95, bnd=25,
              ad_add=-10, fabric='jersey_viscose',
              bottom=dict(leg_cut=60, crotch=0.96*(m['crotch_depth']+30), gw=60))
    sleeve(G, t, 'L', bicep=m['biceps']*0.95, length=m['arm_length']+15, hem=m['wrist']*1.05, fabric='jersey_viscose')
    sleeve(G, t, 'R', bicep=m['biceps']*0.95, length=m['arm_length']+15, hem=m['wrist']*1.05, fabric='jersey_viscose')
    G.fin(t['neck'], 'binding', width_mm=10, ratio=0.9)
    elastic(G, t['leg_L']+t['leg_R'], 0.92, 8)
    G.fin(['sleeve_L.hem', 'sleeve_R.hem'], 'coverstitch', width_mm=15)
    G.closures.append(dict(a='front.crotch', b='back.crotch', type='snaps', count=3,
                           note='кнопки в шаге, в выкройке шов закрыт'))
    torso_measures(G, t, m, ('bust', 'waist'))
    return G


@garment('W11', 'Комбинация по косой', 'бельё', 'свободная', 'satin',
         'Перед с V-образным верхом и спинка на тонких бретелях, крой по косой, до колена.')
def w11(m):
    G = Garment()
    strap = dict(front=dict(cf=245, x=m['bust_span']/2+5, y=150), back=dict(cf=265, x=75, y=230),
                 width=8, side_drop=30)
    t = torso(G, m, length=m['back_waist']+m['waist_to_knee']-20, eb=0.06, ew=0.15, eh=0.08, flare=60,
              strap=strap, fabric='satin', grain=(1, 1))
    L = 150+230+20
    straps(G, t['strap'], L, 8, 'satin')
    G.fin(t['top_front']+t['top_back'], 'binding', width_mm=8)
    G.fin(t['hem_front']+t['hem_back'], 'rolled_hem', width_mm=3)
    torso_measures(G, t, m, ('waist', 'hips'))
    return G


@garment('W12', 'Ночная сорочка', 'бельё', 'свободная', 'challis',
         'Трапеция до колена с короткими втачными рукавами и округлым вырезом.')
def w12(m):
    G = Garment()
    t = torso(G, m, straight=True, length=1000, eb=0.20, ew=0.35, eh=0.20, flare=80, neck='scoop', nd=110, bnd=40,
              ad_add=20, fabric='challis')
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*1.35, length=200, hem=m['biceps']*1.4, cap_ease=0.02,
               fabric='challis')
    G.fin(t['neck'], 'binding', width_mm=8)
    G.fin(t['hem_front']+t['hem_back']+['sleeve_L.hem', 'sleeve_R.hem'], 'hem', width_mm=15)
    torso_measures(G, t, m)
    return G


@garment('W13', 'Пижамные шорты', 'бельё', 'свободная', 'poplin',
         'Широкие короткие шорты на резинке.')
def w13(m):
    G = Garment()
    t = trousers(G, m, inseam_to=m['crotch_depth']+90, eh=0.18, ew=0.40, k_crotch=1.1, hemc=m['thigh']*1.4,
                 fabric='poplin')
    waistband(G, waist_segs_trousers(t), 35, ratio=m['waist']*0.98/G.lengths(t['waist']), fabric='poplin',
              kind='gather', grain=(1, 0))
    G.fin(t['hem_L']+t['hem_R'], 'hem', width_mm=20)
    return G


@garment('W14', 'Пижамные брюки', 'бельё', 'свободная', 'challis',
         'Прямые широкие брюки в пол на резинке.')
def w14(m):
    G = Garment()
    t = trousers(G, m, inseam_to=m['waist_to_floor']-20, eh=0.20, ew=0.45, kneec=m['knee']*1.6,
                 hemc=m['knee']*1.5, k_crotch=1.1, fabric='challis')
    waistband(G, waist_segs_trousers(t), 35, ratio=m['waist']*0.98/G.lengths(t['waist']), fabric='challis',
              kind='gather', grain=(1, 0))
    G.fin(t['hem_L']+t['hem_R'], 'hem', width_mm=30)
    return G


@garment('W15', 'Халат-кимоно', 'бельё', 'свободная', 'satin',
         'Запашной халат ниже колена с глубоким V, спущенным плечом и широкими рукавами 3/4, на поясе-завязке.')
def w15(m):
    G = Garment()
    t = torso(G, m, straight=True, length=1050, eb=0.25, ew=0.5, eh=0.25, flare=40, neck='v', nd=m['back_waist']-20,
              drop=60, ad_add=50, front_open=110, fabric='satin')
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*1.6, length=480, hem=m['biceps']*1.7, fabric='satin')
    G.fin(t['neck']+list(t['opening']), 'facing', width_mm=40)
    G.fin(t['hem_front']+t['hem_back']+['sleeve_L.hem', 'sleeve_R.hem'], 'hem', width_mm=30)
    G.closures.append(dict(a=t['opening'][0], b=t['opening'][1], type='wrap_tie', overlap_mm=220,
                           at_y=[m['back_waist']], note='запах с поясом на талии, пояс отдельной деталью не задан'))
    torso_measures(G, t, m)
    return G


# =============================================================== swimwear

@garment('W16', 'Слитный купальник', 'купальник', 'облегающая', 'swim',
         'Перед на подкладке с округлым вырезом, глубокий вырез спинки, широкие бретели.')
def w16(m):
    G = Garment()
    t = torso(G, m, length=700, eb=-0.12, ew=-0.12, eh=-0.12, neck='scoop', nd=140, bnd=180,
              arm='tank', back_arm='tank', ad_add=-15, fabric='swim',
              bottom=dict(leg_cut=95, crotch=0.93*(m['crotch_depth']+30), gw=65))
    G.pieces['front'].layers = 2
    G.pieces['front'].note = 'с подкладкой из подкладочного трико'
    elastic(G, t['neck']+t['armhole']['L'][0]+t['armhole']['L'][1]+t['armhole']['R'][0]
            + t['armhole']['R'][1], 0.9, 8)
    elastic(G, t['leg_L']+t['leg_R'], 0.88, 8)
    torso_measures(G, t, m, ('bust', 'waist'))
    return G


@garment('W17', 'Бикини: верх-треугольник', 'купальник', 'облегающая', 'swim',
         'Треугольные чашки на кулиске-завязке под грудью и завязки на шее.')
def w17(m):
    G = Garment()
    base = m['underbust']/4+10
    height = 0.13*m['bust']+40
    triangle_cups(G, m, base=base, height=height, fabric='swim')
    for s in 'LR':
        G.pieces[f'cup_{s}'].layers = 2
    cups = G.length('cup_L.bottom')
    tail = 260
    segs = [('tie_R', None, tail+m['underbust']*0.85/2-cups-10), ('cup_R', ['cup_R.bottom'], None),
            ('gap', None, 20), ('cup_L', ['cup_L.bottom'], None),
            ('tie_L', None, tail+m['underbust']*0.85/2-cups-10)]
    band(G, 'tie_band', segs, 14, attach='top', ring=False, fabric='swim', layers=2, grain=(1, 0),
         closure=dict(type='tie', note='завязывается на спине, хвосты по 26 см'))
    for s in 'LR':
        p = rect(f'neck_tie_{s}', 14, 420, ('end_back', 'side_a', 'end_front', 'side_b'),
                 fabric='swim', grain=(0, 1), layers=2)
        G.add(p)
        G.seam(f'cup_{s}.apex', f'neck_tie_{s}.end_front')
        G.fin([f'neck_tie_{s}.side_a', f'neck_tie_{s}.side_b', f'neck_tie_{s}.end_back'], 'fold')
    G.closures.append(dict(a='neck_tie_L.end_back', b='neck_tie_R.end_back', type='tie',
                           note='завязка на шее'))
    G.fin(['cup_L.inner', 'cup_L.outer', 'cup_R.inner', 'cup_R.outer'], 'fold', note='чашка двойная')
    return G


@garment('W18', 'Бикини: плавки', 'купальник', 'облегающая', 'swim',
         'Плавки низкой посадки с подкладкой-ластовицей.')
def w18(m):
    G = Garment()
    d = g_m(m, 'crotch_depth')
    r = briefs(G, m, top_f=0.9, e=-0.12, side_h=50, front_len=118+0.5*d, back_len=178+0.7*d,
               gusset=(60, 70, 125), fabric='swim', gusset_fabric='swim_lining')
    elastic(G, r['top'], 0.9, 8)
    elastic(G, r['leg_L']+r['leg_R'], 0.88, 8)
    return G


# =============================================================== tops

@garment('W19', 'Футболка облегающая', 'верх', 'облегающая', 'jersey_ce',
         'Короткий рукав, круглый вырез с бейкой из рибаны, длина до бёдер.')
def w19(m):
    G = Garment()
    t = torso(G, m, length=m['back_waist']+m['waist_to_hip']-30, eb=-0.05, ew=0.0, eh=-0.02,
              ad_add=-5, fabric='jersey_ce')
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*0.97, length=170, hem=m['biceps']*0.95, fabric='jersey_ce')
    neckband(G, t)
    G.fin(t['hem_front']+t['hem_back']+['sleeve_L.hem', 'sleeve_R.hem'], 'coverstitch', width_mm=20)
    torso_measures(G, t, m)
    return G


@garment('W20', 'Футболка оверсайз', 'верх', 'свободная', 'jersey_cotton',
         'Спущенное плечо, широкий короткий рукав, удлинённая.')
def w20(m):
    G = Garment()
    t = torso(G, m, straight=True, length=680, eb=0.30, ew=0.45, eh=0.18, nd=None, drop=70, ad_add=55,
              fabric='jersey_cotton')
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*1.45, length=230, hem=m['biceps']*1.35, fabric='jersey_cotton')
    neckband(G, t, height=22)
    G.fin(t['hem_front']+t['hem_back']+['sleeve_L.hem', 'sleeve_R.hem'], 'coverstitch', width_mm=25)
    torso_measures(G, t, m)
    return G


@garment('W21', 'Майка-борцовка', 'верх', 'облегающая', 'rib',
         'Округлый вырез, спинка-борцовка, длина до бёдер.')
def w21(m):
    G = Garment()
    t = torso(G, m, length=560, eb=-0.06, ew=-0.02, eh=-0.02, neck='scoop', nd=120, bnd=60,
              arm='tank', back_arm='racer', ad_add=10, fabric='rib')
    G.fin(t['neck']+t['armhole']['L'][0]+t['armhole']['L'][1]+t['armhole']['R'][0]+t['armhole']['R'][1],
          'binding', width_mm=10, ratio=0.88)
    G.fin(t['hem_front']+t['hem_back'], 'coverstitch', width_mm=20)
    torso_measures(G, t, m)
    return G


@garment('W22', 'Водолазка', 'верх', 'облегающая', 'jersey_viscose',
         'Длинный узкий рукав, воротник-стойка в два слоя высотой 9 см.')
def w22(m):
    G = Garment()
    t = torso(G, m, length=600, eb=-0.08, ew=-0.06, eh=-0.05, neck='high', ad_add=-10,
              fabric='jersey_viscose')
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*0.95, length=m['arm_length']+10, hem=m['wrist']*1.05,
               fabric='jersey_viscose')
    band(G, 'collar', [('neck', t['neck'], None)], 90, attach='bottom', ratio=0.9, fabric='jersey_viscose',
         note='в два слоя, сгиб по верхнему краю')
    G.fin(t['hem_front']+t['hem_back']+['sleeve_L.hem', 'sleeve_R.hem'], 'coverstitch', width_mm=20)
    torso_measures(G, t, m)
    G.notes.append(f"Горловина {G.lengths(t['neck']):.0f} мм при обхвате головы {m['head']} мм: "
                   'надевание через голову требует растяжения; в проекте надевание не моделируется.')
    return G


@garment('W23', 'Свитшот', 'верх', 'свободная', 'french_terry',
         'Спущенное плечо, длинный рукав с манжетой, низ на поясе из рибаны.')
def w23(m):
    G = Garment()
    t = torso(G, m, straight=True, length=580, eb=0.22, ew=0.35, eh=0.15, nd=None, drop=55, ad_add=45,
              fabric='french_terry')
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*1.35, length=m['arm_length']-55+20-60, hem=m['wrist']*1.75,
               fabric='french_terry')
    cuffs(G, ratio=0.72, height=60)
    hem_band(G, t, ratio=0.85, height=60)
    neckband(G, t, height=20)
    torso_measures(G, t, m, ('bust', 'waist'))
    return G


@garment('W24', 'Худи', 'верх', 'свободная', 'fleece',
         'Спущенное плечо, капюшон из двух частей, манжеты и пояс из рибаны.')
def w24(m):
    G = Garment()
    t = torso(G, m, straight=True, length=600, eb=0.25, ew=0.38, eh=0.18, widen=10, nd=m['neck']/6+5+10+25, drop=60,
              ad_add=50, fabric='fleece', split_neck=True)
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*1.4, length=m['arm_length']-60+20-60, hem=m['wrist']*1.8,
               fabric='fleece')
    cuffs(G, ratio=0.72, height=60)
    hem_band(G, t, ratio=0.85, height=60)
    hood(G, t, height=0.62*m['head'], depth=0.45*m['head'], fabric='fleece')
    torso_measures(G, t, m, ('bust', 'waist'))
    return G


@garment('W25', 'Блузка из шифона', 'верх', 'свободная', 'chiffon',
         'Свободная блузка с V-вырезом и короткими втачными рукавами.')
def w25(m):
    G = Garment()
    t = torso(G, m, straight=True, length=620, eb=0.18, ew=0.28, eh=0.12, neck='v', nd=150, ad_add=25, fabric='chiffon')
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*1.3, length=220, hem=m['biceps']*1.3, cap_ease=0.03,
               fabric='chiffon')
    G.fin(t['neck'], 'binding', width_mm=8)
    G.fin(t['hem_front']+t['hem_back']+['sleeve_L.hem', 'sleeve_R.hem'], 'rolled_hem', width_mm=3)
    torso_measures(G, t, m)
    return G


@garment('W26', 'Рубашка приталенная', 'верх', 'облегающая', 'poplin',
         'Рельефы от проймы, застёжка на пуговицы, воротник на стойке, длинный рукав с манжетой.')
def w26(m):
    G = Garment()
    t = torso(G, m, length=640, eb=0.08, ew=0.10, eh=0.06, nd=m['neck']/6+5+12, ad_add=8,
              princess=True, front_open=15, fabric='poplin')
    cuff_len = m['wrist']*1.15
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*1.18, length=m['arm_length']-60+15, hem=cuff_len*1.35,
               cap_ease=0.03, fabric='poplin')
    cuffs(G, ratio=cuff_len/G.length('sleeve_L.hem'), height=60, fabric='poplin', ring=False,
          closure=dict(type='buttons', count=1, overlap_mm=20), grain=(1, 0), kind='gather')
    band(G, 'collar', [('neck', t['neck'], None)], 75, attach='bottom', ring=False, fabric='poplin',
         grain=(1, 0), closure=dict(type='buttons', count=1, overlap_mm=30),
         note='стойка с отложным воротником объединены, два слоя с прокладкой')
    G.fin(list(t['opening']), 'button_band', width_mm=30, note='планка с прокладкой')
    G.fin(t['hem_front']+t['hem_back'], 'hem', width_mm=6)
    ys = [int(t['refs']['front_h']['neck_d']+20+90*i) for i in range(7)]
    G.closures.append(dict(a=t['opening'][0], b=t['opening'][1], type='buttons', overlap_mm=30,
                           at_y=ys))
    torso_measures(G, t, m)
    return G


@garment('W27', 'Кардиган свободный', 'верх', 'свободная', 'sweater_knit',
         'Спущенное плечо, глубокий V-вырез, планка из рибаны по борту и горловине, пуговицы.')
def w27(m):
    G = Garment()
    t = torso(G, m, straight=True, length=700, eb=0.25, ew=0.35, eh=0.20, neck='v', nd=270, drop=50, ad_add=50,
              front_open=12, fabric='sweater_knit')
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*1.4, length=m['arm_length']-50+10, hem=m['wrist']*1.8,
               fabric='sweater_knit')
    edge = [t['opening'][0]]+t['neck']+[t['opening'][1]]
    band(G, 'front_band', [('edge', edge, None)], 30, attach='bottom', ring=False, ratio=0.95, fabric='rib',
         note='планка в два слоя по борту и горловине')
    G.fin(['front_band.end_a', 'front_band.end_b'], 'clean_edge')
    G.fin(t['hem_front']+t['hem_back']+['sleeve_L.hem', 'sleeve_R.hem'], 'hem', width_mm=40)
    G.closures.append(dict(a=t['opening'][0], b=t['opening'][1], type='buttons', overlap_mm=30,
                           at_y=[300, 380, 460, 540, 620]))
    torso_measures(G, t, m)
    return G


# =============================================================== dresses

@garment('W28', 'Платье-футляр', 'платье', 'облегающая', 'suiting',
         'Рельефы от проймы спереди и сзади, без рукавов, длина до колена, средний шов спинки с молнией.')
def w28(m):
    G = Garment()
    t = torso(G, m, length=m['back_waist']+m['waist_to_knee']+20, eb=0.05, ew=0.06, eh=0.04, flare=-25,
              nd=m['neck']/6+10+20, widen=5, sh_in=20, ad_add=-5, princess=True, cb=True, fabric='suiting')
    G.seam(*t['cb'], note='верх 550 мм — потайная молния, в симуляции закрыта')
    G.fin(t['neck']+t['armhole']['L'][0]+t['armhole']['L'][1]+t['armhole']['R'][0]+t['armhole']['R'][1],
          'facing', width_mm=40)
    G.fin(t['hem_front']+t['hem_back'], 'hem', width_mm=40)
    torso_measures(G, t, m)
    return G


@garment('W29', 'Трикотажное облегающее платье миди', 'платье', 'облегающая', 'jersey_viscose',
         'Короткий рукав, округлый вырез, длина до середины икры.')
def w29(m):
    G = Garment()
    t = torso(G, m, length=m['back_waist']+720, eb=-0.06, ew=-0.06, eh=-0.05, flare=-30, neck='scoop',
              nd=95, ad_add=-8, fabric='jersey_viscose')
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*0.97, length=180, hem=m['biceps']*0.95, fabric='jersey_viscose')
    G.fin(t['neck'], 'binding', width_mm=10, ratio=0.9)
    G.fin(t['hem_front']+t['hem_back']+['sleeve_L.hem', 'sleeve_R.hem'], 'coverstitch', width_mm=25)
    torso_measures(G, t, m)
    return G


@garment('W30', 'Платье-трапеция', 'платье', 'свободная', 'linen',
         'Без рукавов, расширено от груди, до колена, застёжка-петля на спинке.')
def w30(m):
    G = Garment()
    t = torso(G, m, straight=True, length=950, eb=0.12, ew=0.30, eh=0.18, flare=120, nd=m['neck']/6+5+25, sh_in=15,
              ad_add=15, cb=True, fabric='linen')
    G.seam(*t['cb'], note='верх 150 мм — разрез с петлёй, в симуляции закрыт')
    G.fin(t['neck']+t['armhole']['L'][0]+t['armhole']['L'][1]+t['armhole']['R'][0]+t['armhole']['R'][1],
          'facing', width_mm=35)
    G.fin(t['hem_front']+t['hem_back'], 'hem', width_mm=30)
    torso_measures(G, t, m)
    return G


@garment('W31', 'Сарафан на бретелях', 'платье', 'свободная', 'challis',
         'Прямой верх на широких бретелях, расширенный подол миди, резинка по верху спинки.')
def w31(m):
    G = Garment()
    strap = dict(front=dict(cf=200, x=m['bust_span']/2+15, y=165), back=dict(cf=225, x=85, y=215),
                 width=20, side_drop=30)
    t = torso(G, m, straight=True, length=1100, eb=0.12, ew=0.40, eh=0.30, flare=150, strap=strap, fabric='challis')
    straps(G, t['strap'], 165+215+20, 20, 'challis')
    G.fin(t['top_front'], 'facing', width_mm=30)
    elastic(G, t['top_back'], 0.8, 20, note='сборка спинки на резинке')
    G.fin(t['hem_front']+t['hem_back'], 'hem', width_mm=25)
    torso_measures(G, t, m, ('waist', 'hips'))
    return G


# =============================================================== skirts

def full_from_skirt(edges, facing):
    return mirror_full(edges, ('waist', 'hem'), facing)


@garment('W32', 'Юбка-карандаш', 'юбка', 'облегающая', 'suiting',
         'Вытачки спереди и сзади, сужена к низу, средний шов сзади со шлицей, пояс.')
def w32(m):
    G = Garment()
    f = skirt_half(m, length=600, ew=0.02, eh=0.04, flare=-25, darts=1, dart_depth=90, front=True)
    G.add(Piece('front', full_from_skirt(f, 'front'), 'suiting'))
    b = skirt_half(m, length=600, ew=0.02, eh=0.04, flare=-25, darts=1, dart_depth=130, front=False)
    top, bot = b[0].start, b[-1].end
    b = b+[Edge('vent', [Pen(bot).line((0, bot[1]-180), 'v').items[0][1]]),
           Edge('cb', [Pen((0, bot[1]-180)).line(top, 'c').items[0][1]])]
    bR = Piece('back_R', b, 'suiting')
    G.add(bR, bR.mirrored('back_L'))
    G.seam('front.side_L', 'back_L.side')
    G.seam('front.side_R', 'back_R.side')
    G.seam('back_L.cb', 'back_R.cb', note='верх 200 мм — молния, в симуляции закрыта')
    for p, d in (('front', '_L'), ('front', '_R')):
        G.seam(f'front.dart_a{d}', f'front.dart_b{d}')
    for s in 'LR':
        G.seam(f'back_{s}.dart_a', f'back_{s}.dart_b')
    segs = [('back_R', ['back_R.waist_1', 'back_R.waist_2'], None),
            ('front', ['front.waist_2_R', 'front.waist_1_R', 'front.waist_1_L', 'front.waist_2_L'], None),
            ('back_L', ['back_L.waist_2', 'back_L.waist_1'], None)]
    waistband(G, segs, 35, fabric='suiting', ring=False, closure=dict(type='hook_and_eye', overlap_mm=25))
    G.fin(['front.hem', 'back_L.hem', 'back_R.hem'], 'hem', width_mm=40)
    G.fin(['back_L.vent', 'back_R.vent'], 'facing', width_mm=40, note='шлица')
    for lv, y in (('hips', m['waist_to_hip']),):
        G.measures.append((lv, [('front', y), ('back_L', y), ('back_R', y)], m['hips']))
    G.measures.append(('waist', [('front', 30), ('back_L', 30), ('back_R', 30)], None))
    return G


@garment('W33', 'Юбка А-силуэта из денима', 'юбка', 'свободная', 'denim',
         'Расширена к низу, по вытачке на каждой половинке, пояс, длина до колена.')
def w33(m):
    G = Garment()
    f = skirt_half(m, length=520, ew=0.03, eh=0.08, flare=110, darts=1, dart_depth=80, front=True)
    b = skirt_half(m, length=520, ew=0.03, eh=0.08, flare=110, darts=1, dart_depth=110, front=False)
    G.add(Piece('front', full_from_skirt(f, 'front'), 'denim'), Piece('back', full_from_skirt(b, 'back'), 'denim'))
    for s in 'LR':
        G.seam(f'front.side_{s}', f'back.side_{s}')
        G.seam(f'front.dart_a_{s}', f'front.dart_b_{s}')
        G.seam(f'back.dart_a_{s}', f'back.dart_b_{s}')
    segs = [('front', ['front.waist_2_R', 'front.waist_1_R', 'front.waist_1_L', 'front.waist_2_L'], None),
            ('back', ['back.waist_2_L', 'back.waist_1_L', 'back.waist_1_R', 'back.waist_2_R'], None)]
    waistband(G, segs, 40, fabric='denim')
    G.notes.append('Молния в левом боковом шве, в выкройке шов закрыт.')
    G.fin(['front.hem', 'back.hem'], 'hem', width_mm=25)
    y = m['waist_to_hip']
    G.measures.append(('hips', [('front', y), ('back', y)], m['hips']))
    return G


def half_circle(name, r, R, facing, fabric, angle=math.pi):
    a0, a1 = math.pi/2+angle/2, math.pi/2-angle/2
    pen = Pen((r*math.cos(a0), r*math.sin(a0)))
    pen.arc((0, 0), r, a0, a1, 'waist')
    pen.line((R*math.cos(a1), R*math.sin(a1)), 'sideP')
    pen.arc((0, 0), R, a1, a0, 'hem')
    pen.line((r*math.cos(a0), r*math.sin(a0)), 'sideN')
    sm = {'front': {'P': 'L', 'N': 'R'}, 'back': {'P': 'R', 'N': 'L'}}[facing]
    edges = [Edge({'sideP': 'side_'+sm['P'], 'sideN': 'side_'+sm['N']}.get(e.name, e.name), e.segs)
             for e in pen.edges()]
    return Piece(name, edges, fabric)


@garment('W34', 'Юбка-солнце', 'юбка', 'свободная', 'challis',
         'Две половины круга, пояс, длина ниже колена.')
def w34(m):
    G = Garment()
    W = m['waist']*1.03
    r = W/(2*math.pi)
    R = r+620
    G.add(half_circle('front', r, R, 'front', 'challis'), half_circle('back', r, R, 'back', 'challis'))
    for s in 'LR':
        G.seam(f'front.side_{s}', f'back.side_{s}')
    waistband(G, [('front', ['front.waist'], None), ('back', ['back.waist'], None)], 35, fabric='challis',
              ratio=m['waist']*1.02/G.lengths(['front.waist', 'back.waist']))
    G.notes.append('Молния в левом боковом шве, в выкройке шов закрыт. Подол по косой нити вытягивается, '
                   'обычно его подравнивают после вылеживания.')
    G.fin(['front.hem', 'back.hem'], 'rolled_hem', width_mm=5)
    return G


@garment('W35', 'Юбка в сборку', 'юбка', 'свободная', 'poplin',
         'Два прямоугольника, собранные на пояс, длина миди.')
def w35(m):
    G = Garment()
    w = 0.8*m['hips']
    for name, facing in (('front', 'front'), ('back', 'back')):
        sm = {'front': ('L', 'R'), 'back': ('R', 'L')}[facing]
        pen = Pen((0, 0)).line((w, 0), 'waist').line((w, 680), f'side_{sm[0]}').line((0, 680), 'hem') \
            .line((0, 0), f'side_{sm[1]}')
        G.add(Piece(name, pen.edges(), 'poplin'))
    for s in 'LR':
        G.seam(f'front.side_{s}', f'back.side_{s}')
    waistband(G, [('front', ['front.waist'], None), ('back', ['back.waist'], None)], 35, fabric='poplin',
              ratio=m['waist']*1.03/(2*w), kind='gather')
    G.notes.append('Молния в левом боковом шве, в выкройке шов закрыт.')
    G.fin(['front.hem', 'back.hem'], 'hem', width_mm=40)
    return G


# =============================================================== trousers

@garment('W36', 'Леггинсы', 'брюки', 'облегающая', 'sport',
         'Длина до щиколотки, широкий трикотажный пояс.')
def w36(m):
    G = Garment()
    t = trousers(G, m, inseam_to=m['waist_to_floor']-50, eh=-0.12, ew=-0.12, kneec=m['knee']*0.85,
                 hemc=m['ankle']*0.95, k_crotch=0.6, back_rise=15, fabric='sport')
    waistband(G, waist_segs_trousers(t), 50, ratio=0.9, fabric='sport', grain=(0, 1))
    G.fin(t['hem_L']+t['hem_R'], 'coverstitch', width_mm=20)
    return G


@garment('W37', 'Джинсы скинни', 'брюки', 'облегающая', 'denim_stretch',
         'Средняя посадка, узкие до щиколотки, пояс с застёжкой спереди.')
def w37(m):
    G = Garment()
    t = trousers(G, m, inseam_to=m['waist_to_floor']-40, rise=-30, eh=0.0, ew=0.0, kneec=m['knee']*1.0,
                 hemc=max(m['ankle']*1.25, 260), k_crotch=0.85, back_rise=30, fabric='denim_stretch',
                 waist_girth=m['waist']+0.25*(m['hips']-m['waist']))
    waistband(G, waist_segs_trousers(t, 'CF'), 40, fabric='denim_stretch', ring=False,
              closure=dict(type='button', overlap_mm=30))
    G.notes.append('Гульфик с молнией, кокетка и карманы не моделируются; средний шов переда закрыт.')
    G.fin(t['hem_L']+t['hem_R'], 'hem', width_mm=20)
    return G


@garment('W38', 'Брюки прямые', 'брюки', 'свободная', 'suiting',
         'Классическая посадка, по вытачке на каждой детали, прямые от колена, пояс.')
def w38(m):
    G = Garment()
    t = trousers(G, m, inseam_to=m['waist_to_floor']-30, eh=0.07, ew=0.03, kneec=m['knee']*1.35,
                 hemc=m['knee']*1.35, k_crotch=1.0, darts=True, fabric='suiting')
    waistband(G, waist_segs_trousers(t, 'CF'), 40, fabric='suiting', ring=False,
              closure=dict(type='hook_and_eye', overlap_mm=30))
    G.notes.append('Гульфик с молнией и карманы не моделируются; средний шов переда закрыт.')
    G.fin(t['hem_L']+t['hem_R'], 'hem', width_mm=40)
    return G


@garment('W39', 'Брюки-палаццо', 'брюки', 'свободная', 'challis',
         'Очень широкие от бедра, в пол, на резинке.')
def w39(m):
    G = Garment()
    t = trousers(G, m, inseam_to=m['waist_to_floor']-10, eh=0.25, ew=0.45, kneec=760, hemc=820, k_crotch=1.1,
                 fabric='challis')
    for k in ('kneec', 'hemc'):
        pass
    waistband(G, waist_segs_trousers(t), 40, ratio=m['waist']*0.98/G.lengths(t['waist']), fabric='challis',
              kind='gather')
    G.fin(t['hem_L']+t['hem_R'], 'hem', width_mm=30)
    return G


@garment('W40', 'Шорты льняные', 'брюки', 'свободная', 'linen',
         'Свободные шорты на 12 см ниже промежности, пояс на резинке.')
def w40(m):
    G = Garment()
    t = trousers(G, m, inseam_to=m['crotch_depth']+120, eh=0.14, ew=0.35, k_crotch=1.0, hemc=m['thigh']*1.3,
                 fabric='linen')
    waistband(G, waist_segs_trousers(t), 35, ratio=m['waist']*0.98/G.lengths(t['waist']), fabric='linen',
              kind='gather')
    G.fin(t['hem_L']+t['hem_R'], 'hem', width_mm=30)
    return G


# =============================================================== mini and micro skirts

def simple_skirt(G, m, *, length, ew, eh, flare, darts, fabric, front_dd=80, back_dd=110, waist_girth=None,
                 rise=0.0):
    f = skirt_half(m, length=length, ew=ew, eh=eh, flare=flare, darts=darts, dart_depth=front_dd, front=True,
                   waist_girth=waist_girth, rise=rise)
    b = skirt_half(m, length=length, ew=ew, eh=eh, flare=flare, darts=darts, dart_depth=back_dd, front=False,
                   waist_girth=waist_girth, rise=rise)
    G.add(Piece('front', full_from_skirt(f, 'front'), fabric), Piece('back', full_from_skirt(b, 'back'), fabric))
    for s in 'LR':
        G.seam(f'front.side_{s}', f'back.side_{s}')
        if darts:
            G.seam(f'front.dart_a_{s}', f'front.dart_b_{s}')
            G.seam(f'back.dart_a_{s}', f'back.dart_b_{s}')
    if darts:
        fw = ['front.waist_2_R', 'front.waist_1_R', 'front.waist_1_L', 'front.waist_2_L']
        bw = ['back.waist_2_L', 'back.waist_1_L', 'back.waist_1_R', 'back.waist_2_R']
    else:
        fw, bw = ['front.waist'], ['back.waist']
    y = m['waist_to_hip']+rise
    if length > y+10:
        G.measures.append(('hips', [('front', y), ('back', y)], m['hips']))
    return [('front', fw, None), ('back', bw, None)]


def zip_note(G, where='левом боковом шве'):
    G.notes.append(f'Молния в {where}, в выкройке шов закрыт.')


@garment('W41', 'Мини-юбка-карандаш из экокожи', 'юбка', 'облегающая', 'faux_leather',
         'Длина 40 см, по вытачке на каждой половинке, сужена к низу, пояс.')
def w41(m):
    G = Garment()
    segs = simple_skirt(G, m, length=400, ew=0.02, eh=0.03, flare=-15, darts=1, fabric='faux_leather')
    waistband(G, segs, 35, fabric='faux_leather')
    zip_note(G, 'среднем шве спинки')
    G.fin(['front.hem', 'back.hem'], 'hem', width_mm=30, note='подгибка на клей, без отстрочки')
    return G


@garment('W42', 'Микро-юбка трикотажная облегающая', 'юбка', 'облегающая', 'jersey_viscose',
         'Длина 30 см, только боковые швы, широкий трикотажный пояс без застёжки.')
def w42(m):
    G = Garment()
    segs = simple_skirt(G, m, length=300, ew=-0.08, eh=-0.08, flare=-10, darts=0, fabric='jersey_viscose')
    waistband(G, segs, 50, ratio=0.9, fabric='jersey_viscose', grain=(0, 1))
    G.fin(['front.hem', 'back.hem'], 'coverstitch', width_mm=20)
    return G


@garment('W43', 'Джинсовая мини-юбка низкой посадки', 'юбка', 'облегающая', 'denim_stretch',
         'Пояс на 3 см ниже талии, длина 36 см, по вытачке на каждой половинке.')
def w43(m):
    G = Garment()
    segs = simple_skirt(G, m, length=360, ew=0.0, eh=0.02, flare=10, darts=1, fabric='denim_stretch',
                        front_dd=60, back_dd=80, rise=-30, waist_girth=m['waist']+0.25*(m['hips']-m['waist']))
    waistband(G, segs, 40, fabric='denim_stretch')
    G.notes.append('Застёжка-молния спереди, кокетка и карманы не моделируются; в выкройке перед цельный.')
    G.fin(['front.hem', 'back.hem'], 'hem', width_mm=15)
    return G


@garment('W44', 'Мини-юбка из рибаны с высокой посадкой', 'юбка', 'облегающая', 'rib',
         'Длина 38 см, широкий пояс 8 см выше талии, без застёжки.')
def w44(m):
    G = Garment()
    segs = simple_skirt(G, m, length=380, ew=-0.05, eh=-0.06, flare=-5, darts=0, fabric='rib')
    waistband(G, segs, 80, ratio=0.88, fabric='rib', grain=(0, 1))
    G.fin(['front.hem', 'back.hem'], 'coverstitch', width_mm=20)
    return G


@garment('W45', 'Микро-юбка с разрезом спереди', 'юбка', 'облегающая', 'suiting',
         'Длина 30 см, средний шов переда с разрезом 9 см, вытачки, пояс.')
def w45(m):
    G = Garment()
    f = skirt_half(m, length=300, ew=0.02, eh=0.03, flare=-10, darts=1, dart_depth=80, front=True)
    top, bot = f[0].start, f[-1].end
    f = f+[Edge('slit', [Pen(bot).line((0, bot[1]-90), 's').items[0][1]]),
           Edge('cf', [Pen((0, bot[1]-90)).line(top, 'c').items[0][1]])]
    fL = Piece('front_L', f, 'suiting')
    b = skirt_half(m, length=300, ew=0.02, eh=0.03, flare=-10, darts=1, dart_depth=100, front=False)
    G.add(fL, fL.mirrored('front_R'), Piece('back', full_from_skirt(b, 'back'), 'suiting'))
    for s in 'LR':
        G.seam(f'front_{s}.side', f'back.side_{s}')
        G.seam(f'front_{s}.dart_a', f'front_{s}.dart_b')
        G.seam(f'back.dart_a_{s}', f'back.dart_b_{s}')
    G.seam('front_L.cf', 'front_R.cf')
    segs = [('front', ['front_R.waist_2', 'front_R.waist_1', 'front_L.waist_1', 'front_L.waist_2'], None),
            ('back', ['back.waist_2_L', 'back.waist_1_L', 'back.waist_1_R', 'back.waist_2_R'], None)]
    waistband(G, segs, 35, fabric='suiting')
    zip_note(G)
    G.fin(['front_L.slit', 'front_R.slit'], 'facing', width_mm=30, note='разрез')
    G.fin(['front_L.hem', 'front_R.hem', 'back.hem'], 'hem', width_mm=30)
    y = m['waist_to_hip']
    G.measures.append(('hips', [('front_L', y), ('front_R', y), ('back', y)], m['hips']))
    return G


@garment('W46', 'Мини-юбка-солнце из шифона', 'юбка', 'свободная', 'chiffon',
         'Длина 38 см, две половины круга, пояс.')
def w46(m):
    G = Garment()
    r = m['waist']*1.03/(2*math.pi)
    G.add(half_circle('front', r, r+380, 'front', 'chiffon'), half_circle('back', r, r+380, 'back', 'chiffon'))
    for s in 'LR':
        G.seam(f'front.side_{s}', f'back.side_{s}')
    waistband(G, [('front', ['front.waist'], None), ('back', ['back.waist'], None)], 35, fabric='chiffon',
              ratio=m['waist']*1.02/G.lengths(['front.waist', 'back.waist']))
    zip_note(G)
    G.notes.append('Шифон просвечивает, в изделии нужна подъюбка; в наборе она не задана.')
    G.fin(['front.hem', 'back.hem'], 'rolled_hem', width_mm=3)
    return G


@garment('W47', 'Микро-юбка-полусолнце из атласа', 'юбка', 'свободная', 'satin',
         'Длина 29 см, две четверти круга, пояс.')
def w47(m):
    G = Garment()
    r = m['waist']*1.03/math.pi
    G.add(half_circle('front', r, r+290, 'front', 'satin', math.pi/2),
          half_circle('back', r, r+290, 'back', 'satin', math.pi/2))
    for s in 'LR':
        G.seam(f'front.side_{s}', f'back.side_{s}')
    waistband(G, [('front', ['front.waist'], None), ('back', ['back.waist'], None)], 35, fabric='satin',
              ratio=m['waist']*1.02/G.lengths(['front.waist', 'back.waist']))
    zip_note(G)
    G.fin(['front.hem', 'back.hem'], 'rolled_hem', width_mm=4)
    return G


@garment('W48', 'Мини-юбка в сборку', 'юбка', 'свободная', 'poplin',
         'Два прямоугольника длиной 40 см, собранные на пояс.')
def w48(m):
    G = Garment()
    w = 0.75*m['hips']
    for name, facing in (('front', 'front'), ('back', 'back')):
        sm = {'front': ('L', 'R'), 'back': ('R', 'L')}[facing]
        pen = Pen((0, 0)).line((w, 0), 'waist').line((w, 400), f'side_{sm[0]}').line((0, 400), 'hem') \
            .line((0, 0), f'side_{sm[1]}')
        G.add(Piece(name, pen.edges(), 'poplin'))
    for s in 'LR':
        G.seam(f'front.side_{s}', f'back.side_{s}')
    waistband(G, [('front', ['front.waist'], None), ('back', ['back.waist'], None)], 35, fabric='poplin',
              ratio=m['waist']*1.03/(2*w), kind='gather')
    zip_note(G)
    G.fin(['front.hem', 'back.hem'], 'hem', width_mm=25)
    return G


@garment('W49', 'Джинсовая мини-юбка А-силуэта', 'юбка', 'свободная', 'denim',
         'Длина 40 см, расширена к низу, по вытачке на каждой половинке, пояс.')
def w49(m):
    G = Garment()
    segs = simple_skirt(G, m, length=400, ew=0.03, eh=0.06, flare=80, darts=1, fabric='denim')
    waistband(G, segs, 40, fabric='denim')
    zip_note(G)
    G.fin(['front.hem', 'back.hem'], 'hem', width_mm=20)
    return G


@garment('W50', 'Ярусная мини-юбка', 'юбка', 'свободная', 'challis',
         'Верхний ярус в сборку на поясе, нижний ярус в полтора раза шире, общая длина 39 см.')
def w50(m):
    G = Garment()
    w1, h1 = 0.6*m['hips'], 170
    w2, h2 = 1.5*w1, 220
    for tier, w, h in (('', w1, h1), ('tier_', w2, h2)):
        for facing in ('front', 'back'):
            sm = {'front': ('L', 'R'), 'back': ('R', 'L')}[facing]
            top = 'top' if tier else 'waist'
            pen = Pen((0, 0)).line((w, 0), top).line((w, h), f'side_{sm[0]}').line((0, h), 'hem') \
                .line((0, 0), f'side_{sm[1]}')
            G.add(Piece(f'{tier}{facing}', pen.edges(), 'challis'))
    for s in 'LR':
        G.seam(f'front.side_{s}', f'back.side_{s}')
        G.seam(f'tier_front.side_{s}', f'tier_back.side_{s}')
    for f_ in ('front', 'back'):
        G.seam(f'{f_}.hem', f'tier_{f_}.top', 'gather', ratio=round(w2/w1, 4))
    waistband(G, [('front', ['front.waist'], None), ('back', ['back.waist'], None)], 35, fabric='challis',
              ratio=m['waist']*1.03/(2*w1), kind='gather')
    zip_note(G)
    G.fin(['tier_front.hem', 'tier_back.hem'], 'hem', width_mm=15)
    return G


# =============================================================== crop tops

@garment('W51', 'Облегающий кроп-топ с коротким рукавом', 'верх', 'облегающая', 'jersey_ce',
         'Заканчивается на 13 см ниже проймы, живот открыт, круглый вырез с бейкой.')
def w51(m):
    G = Garment()
    t = torso(G, m, length=0.215*m['bust']+10+130, eb=-0.05, ew=0.0, eh=0.0, ad_add=-5, fabric='jersey_ce')
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*0.97, length=150, hem=m['biceps']*0.95, fabric='jersey_ce')
    neckband(G, t)
    G.fin(t['hem_front']+t['hem_back']+['sleeve_L.hem', 'sleeve_R.hem'], 'coverstitch', width_mm=15)
    torso_measures(G, t, m, ('bust',))
    return G


@garment('W52', 'Кроп-топ на бретелях', 'верх', 'облегающая', 'jersey_viscose',
         'Прямой верх на тонких бретелях, низ на 11 см ниже проймы.')
def w52(m):
    G = Garment()
    strap = dict(front=dict(cf=210, x=m['bust_span']/2+10, y=160), back=dict(cf=235, x=80, y=220),
                 width=10, side_drop=30)
    t = torso(G, m, length=0.215*m['bust']+10+110, eb=-0.04, ew=0.0, eh=0.0, strap=strap, fabric='jersey_viscose')
    straps(G, t['strap'], 160+220+20, 10, 'jersey_viscose')
    G.fin(t['top_front']+t['top_back'], 'binding', width_mm=8, ratio=0.95)
    G.fin(t['hem_front']+t['hem_back'], 'coverstitch', width_mm=15)
    return G


@garment('W53', 'Топ-бандо', 'верх', 'облегающая', 'rib',
         'Трубка без бретелей на резинке по верху и низу.')
def w53(m):
    G = Garment()
    w = m['bust']*0.88/2
    h = 230+(m['bust']-880)/8
    for facing in ('front', 'back'):
        sm = {'front': ('L', 'R'), 'back': ('R', 'L')}[facing]
        pen = Pen((0, 0)).line((w, 0), 'top').line((w, h), f'side_{sm[0]}').line((0, h), 'hem') \
            .line((0, 0), f'side_{sm[1]}')
        G.add(Piece(facing, pen.edges(), 'rib', grain=(0, 1)))
    for s in 'LR':
        G.seam(f'front.side_{s}', f'back.side_{s}')
    elastic(G, ['front.top', 'back.top'], 0.9, 10, note='силиконовая лента по верху')
    elastic(G, ['front.hem', 'back.hem'], 0.92, 10)
    G.measures.append(('bust', [('front', 70), ('back', 70)], m['bust']))
    return G


@garment('W54', 'Свободный кроп-свитшот', 'верх', 'свободная', 'french_terry',
         'Спущенное плечо, длинный рукав с манжетой, короткий пояс выше талии.')
def w54(m):
    G = Garment()
    t = torso(G, m, straight=True, length=330, eb=0.25, ew=0.40, eh=0.20, drop=60, ad_add=45,
              fabric='french_terry')
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*1.4, length=m['arm_length']-60+20-60, hem=m['wrist']*1.75,
               fabric='french_terry')
    cuffs(G, ratio=0.72, height=60)
    hem_band(G, t, ratio=0.85, height=50)
    neckband(G, t, height=20)
    torso_measures(G, t, m, ('bust',))
    return G


@garment('W55', 'Укороченная рубашка с завязкой', 'верх', 'свободная', 'poplin',
         'Свободная, короткий рукав, три пуговицы, полочки внизу завязываются узлом над талией.')
def w55(m):
    G = Garment()
    t = torso(G, m, straight=True, length=0.215*m['bust']+10+150, eb=0.15, ew=0.30, eh=0.20,
              nd=m['neck']/6+5+15, ad_add=15, front_open=15, fabric='poplin')
    for s in 'LR':
        sleeve(G, t, s, bicep=m['biceps']*1.25, length=200, hem=m['biceps']*1.25, cap_ease=0.03,
               fabric='poplin')
    G.fin(t['neck'], 'binding', width_mm=8)
    G.fin(list(t['opening']), 'button_band', width_mm=30)
    G.fin(t['hem_front']+t['hem_back']+['sleeve_L.hem', 'sleeve_R.hem'], 'hem', width_mm=10)
    nd = t['refs']['front_h']['neck_d']
    G.closures.append(dict(a=t['opening'][0], b=t['opening'][1], type='buttons', overlap_mm=30,
                           at_y=[int(nd+20), int(nd+110), int(nd+200)]))
    G.closures.append(dict(a=t['opening'][0], b=t['opening'][1], type='tie', at_y=[int(t['L'])],
                           note='концы полочек завязаны узлом; удлинённые хвосты не заданы'))
    torso_measures(G, t, m, ('bust',))
    return G
