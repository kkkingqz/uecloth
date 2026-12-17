"""Compare on the original TRP time grid, count all substep violations."""
import csv
from pathlib import Path
import sys
import numpy as np

from codim_suite import LAWS, VARIANTS, scenes, metrics, admissible, write_csv, ex


def geometry(folder):
    with (folder/'geometry.csv').open() as stream:
        return {(r['case'],r['variant']):r for r in csv.DictReader(stream)}


def analyze(suite,out):
    rows,curves = [],{}
    geo = geometry(out)
    held = geometry(out/'relaxation')
    ex.require(len(geo)==35 and len(held)==7,'missing geometry')
    for cut,scene in scenes(suite):
        m,a = scene
        name = m['name']
        base = {}
        for variant,laws in [('archive',('stock','barrier'))]+[(v,LAWS) for v in VARIANTS]:
            if variant=='planar' and cut!='straight':
                continue
            for law in laws:
                source = variant=='archive'
                tag = law+'_'+variant
                folder = suite/'runs'/(name+'_'+law) if source else out/'runs'/(tag+'__'+name)
                run = ex.load(folder)
                stats,series,idx = ex.measure(scene,run)
                x = run[1]['position_m']
                steps = len(x)-1
                p,u,v,eu,ev,s = metrics(a,x[1:])
                row = dict(cut=cut,variant=variant,law=law,steps=steps,
                           max_mm=series['response_mm'].max(),
                           hold_mm=series['response_mm'][idx[64:76]].mean(),
                           second_mm=series['response_mm'][idx[244:256]].mean(),
                           normal_mm=abs(x[:,:,1]-a['build_m'][:,1]).max()*1000,
                           **stats,weft_min_pct=u.min()*100,warp_min_pct=v.min()*100,
                           abs_E11=eu.max(),abs_E22=ev.max())
                for check in ('principal','fiber12','fiber08','both12'):
                    good = admissible(check,p,eu,ev,s)
                    row[check+'_bad_steps'] = int((~good.all(axis=1)).sum())
                if variant in ('main','archive'):
                    curves[cut,law] = series
                if variant=='main':
                    base[law] = x
                row.update(geom_hits='',max_iters='',max_residual_N='',invalid_trials='',
                           reductions='',projected='',delta_node_mm='',delta_rail_mm='',
                           delta_time_s='',delta_id='',main_y_mm='',variant_y_mm='')
                if not source:
                    check = geo[name,tag]
                    trace = np.load(folder/'newton.npy')
                    ex.require(len(trace)==int(check['steps'])==steps==360*VARIANTS[variant],
                               'incomplete step log')
                    ex.require(admissible(law,p,eu,ev,s).all(),f'{tag} violation')
                    sampled = x[::VARIANTS[variant]//4]
                    aligned = sampled-base[law]
                    norm = np.linalg.norm(aligned,axis=2)
                    t,j = np.unravel_index(norm.argmax(),norm.shape)
                    y0 = a['build_m'][j,1]
                    row.update(geom_hits=int(check['hit_steps']),max_iters=int(trace[:,0].max()),
                               max_residual_N=trace[:,1].max(),invalid_trials=int(trace[:,3].sum()),
                               reductions=int(trace[:,2].sum()),projected=int(trace[:,4].sum()),
                               delta_node_mm=norm[t,j]*1000,delta_time_s=t/(m['hz']*4),delta_id=int(j),
                               main_y_mm=(base[law][t,j,1]-y0)*1000,
                               variant_y_mm=(sampled[t,j,1]-y0)*1000,
                               delta_rail_mm=abs(aligned[:,a['rail'],0]).max()*1000)
                rows.append(row)
    write_csv(out/'codim.csv',rows)
    with (out/'held.csv').open() as f:
        fixed = list(csv.DictReader(f))
    names = {cut:scene[0]['name'] for cut,scene in scenes(suite)}
    for row in fixed:
        geometry_row = held[names[row['cut']],row['law']+'_held']
        ex.require(int(geometry_row['steps'])==400,'missing relaxation')
        row.update(geom_hits=geometry_row['hit_steps'])
    write_csv(out/'codim-held.csv',fixed)
    trials = [r for r in rows if r['variant']!='archive']
    print('runs',len(trials),'steps',sum(r['steps'] for r in trials),
          'hit steps',sum(r['geom_hits'] for r in trials))
    print('fixed',len(fixed),'hit steps',sum(int(r['geom_hits']) for r in fixed))
    plot(curves,out/'codim.svg')


def plot(curves,path):
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1160 802" width="1160" height="802">',
             '<rect width="1160" height="802" fill="#f8fafc"/>',
             '<g font-family="DejaVu Sans,sans-serif" text-anchor="middle" fill="#193449">']
    def label(x,y,text,size=15,anchor='middle'):
        lines.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}">{text}</text>')
    def line(x,y,X,Y,color='#d6e0e7',width=1):
        lines.append(f'<path d="M{x} {y} L{X} {Y}" stroke="{color}" stroke-width="{width}"/>')
    colors = dict(barrier='#798797',remote='#b06522',principal='#375ac0',
                  fiber12='#058273',fiber08='#a74376')
    label(580,40,'01.8.2   •   Сдвиг под силой за первый цикл',25)
    for i,(law,text) in enumerate(zip(colors,['Chaos с барьером','Дальние границы','Главный 10%',
                                              'Нити + сдвиг 0,12','Нити + сдвиг 0,08'])):
        x = 43+218*i
        line(x,78,x+24,78,colors[law],4)
        label(x+32,83,text,15,'start')
    for j,(cut,title) in enumerate([('straight','Раскрой 0°   •   16 мН'),('bias','Раскрой −45°   •   4 мН')]):
        left=72+564*j
        label(left+236,134,title,20)
        for k,(metric,title) in enumerate([('response_mm','Ход планки, мм'),('peak_pct','Главное удлинение, %')]):
            bottom = 400+310*k
            ticks = range(-5,31,5) if k==0 and not j else (range(-4,17,4) if k==0 else range(0,26,5))
            scale = 210/(ticks[-1]-ticks[0])
            def ordinate(y):
                return bottom-(y-ticks[0])*scale
            label(left+236,bottom-234,title,16)
            for t in ticks:
                line(left,ordinate(t),left+472,ordinate(t))
                label(left-25,ordinate(t)+5,t,13)
            for t in range(4):
                x = left+472*t/3
                line(x,bottom-210,x,bottom)
                label(x,bottom+21,f'{t} с',13)
            ref = 10 if k else (12.35 if j else 24.18)
            lines.append(f'<path d="M{left} {ordinate(ref)} h472" stroke="#21354a" stroke-dasharray="5 4"/>')
            for law,color in colors.items():
                curve=curves[cut,law]
                take=curve['time_s']<=3
                x = left+472*curve['time_s'][take]/3
                y = ordinate(curve[metric][take])
                points = ' '.join(f'{u:.2f},{v:.2f}' for u,v in zip(x,y))
                lines.append(f'<polyline points="{points}" stroke="{color}" stroke-width="1.7" fill="none"/>')
    label(580,775,'Пунктир сверху показывает ход 24,18 и 12,35 мм. Снизу отмечено удлинение 10%.',16)
    path.write_text('\n'.join(lines+['</g></svg>','']))


if __name__=='__main__':
    analyze(*map(Path,sys.argv[1:]))
