"""Fixed weak-load calibration, then unchanged parameters on the 01.8.0 inputs."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

import cloth_exchange as ex
from exchange_cases import REPORT
import style3d_gpu as gpu


WEAK = ['pull_+90_04','pull_+00_04','slide_+00_04']
DIRECTIONS = ['weft','warp','shear']


def table(file):
    with (REPORT/(file+'.csv')).open() as stream:
        return {r['case']:r for r in csv.DictReader(stream) if r['rep']=='0'}


def lookup(scenes, prefix):
    name, = [s for s in scenes if s.startswith(prefix)]
    return scenes[name]


def write_rows(path,rows):
    with path.open('x') as f:
        writer = csv.DictWriter(f,rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def calibration(scenes,output):
    ref = table('limit')
    base = table('tensile')
    targets = {
        'A':[float(ref[lookup(scenes,p)[0]['name']+'_stock']['hold_mm']) for p in WEAK],
        'B':[float(base['base_'+k+'_04mN_grid4_s04']['hold_end_mm']) for k in DIRECTIONS[:2]]
            +[float(table('shear')['slide_base_+00_slash_+04mN_15mm_s04']['hold_mm'])],
    }
    # 4 mN times L/W divided by measured displacement in mm.
    materials = {key:(np.array([16.,16.,4.])/value).tolist() for key,value in targets.items()}
    materials['bend'] = [2e-5,1e-5,5e-6]
    rows = []
    for iteration in range(3):
        for material in ('A','B'):
            ratios = []
            for j,prefix in enumerate(WEAK):
                m,a = lookup(scenes,prefix)
                if material=='B':
                    m = dict(m,panels=['B'],name=m['name']+'_B')
                    a = dict(a,mix_b=np.ones_like(a['mix_b']))
                scene = m,a
                ex.validate(*scene)
                model,_ = gpu.build(scene,materials)
                data,_ = gpu.simulate(scene,model,frames=75)
                x = data['position_m'][::m['substeps']]
                direction = [1,0,0] if j==2 else [0,0,-1]
                hold = (x[64:76,a['probe']]-x[0,a['probe']]).mean(axis=(0,1))@direction*1000
                goal = targets[material][j]
                ex.require(hold>0,'inverted weak response')
                ratios.append(hold/goal)
                row = dict(stage=iteration,material=material,axis=DIRECTIONS[j],
                           **dict(zip(DIRECTIONS,materials[material])),target_mm=goal,
                           hold_mm=hold,error_pct=(hold/goal-1)*100)
                rows.append(row)
                print('weak',iteration,material,DIRECTIONS[j],goal,hold,flush=True)
                np.save(output/f"weak_{iteration}_{material}_{j}.npy",data['position_m'])
            if iteration<2:
                materials[material] = (np.array(materials[material])*ratios).tolist()
    write_rows(output/'calibration.csv',rows)
    (output/'materials.json').write_text(json.dumps(materials,indent=2)+'\n')
    return materials


def read_scenes(suite):
    scenes = {}
    for entry in json.loads((REPORT/'exchange-index.json').read_text()):
        scene = ex.load(suite/'scenes'/entry['name'])
        ex.require(ex.digest(*scene)==entry['sha256'],'scene hash')
        scenes[entry['name']] = scene
    return scenes


def prepare(suite,out):
    out.mkdir(parents=True,exist_ok=False)
    device = gpu.initialize()
    scenes = read_scenes(suite)
    materials = calibration(scenes,out)
    print('frozen',materials,device,flush=True)
    return materials


def jobs(scenes):
    for scene in scenes.values():
        yield 'main',scene,{}
    for width in (54,66):
        yield 'native',lookup(scenes,f'across_AA_00mN_15mm_s04_width{width}'),dict(mass_mode='native')
    for prefix in ('pull_+90_16mN_15mm_s04_+0.00_normal_cap10_fast','slide_+00_04',
                   'slide_-45','along_AB_16mN_15mm_s04_w50_right','crush'):
        scene = lookup(scenes,prefix)
        yield 'repeat',scene,{}
        yield 'iterations',scene,dict(iterations=12,linear=12)
        yield 'half_dt',scene,dict(multiplier=2)
        yield 'no_contact',scene,dict(contact=False)
    # Same B material as the calibration, different integrator settings.
    m,a = lookup(scenes,'slide_+00_04')
    b = dict(m,panels=['B'],name=m['name']+'_B'),dict(a,mix_b=np.ones_like(a['mix_b']))
    for tag,options in [('main',{}),('half_dt',dict(multiplier=2)),
                        ('iterations',dict(iterations=12,linear=12)),('no_contact',dict(contact=False))]:
        yield tag,b,options


    for scene in [*(s for s in scenes.values() if s[0]['fixture']=='slide'),b]:
        yield 'rail_iter',scene,dict(iteration_rail=True)


def run_suite(suite,out,materials):
    device = gpu.initialize()
    scenes = read_scenes(suite)
    for tag,scene,options in jobs(scenes):
        m,a = scene
        name = m['name']
        if name not in scenes and not (out/'extra'/name).exists():
            ex.save(out/'extra'/name,*scene)
        folder = out/'runs'/(tag+'__'+name)
        opts = dict(iterations=6,linear=8,multiplier=1,contact=True,mass_mode='matched')
        opts.update(options)
        print('begin',folder.name,flush=True)
        model,audit = gpu.build(scene,materials,opts['mass_mode'])
        settings = dict(**opts,materials=materials,warp=gpu.wp.__version__,import_audit=audit,
                        substeps=m['substeps']*opts['multiplier'],self_radius_m=.003 if opts['contact'] else None,
                        rail=('project_each_iteration' if opts.get('iteration_rail') else
                              'project_after_step') if len(a['rail']) else None)
        try:
            arrays,elapsed = gpu.simulate(scene,model,**{k:v for k,v in opts.items() if k!='mass_mode'})
            header = ex.result(scene,'Newton SolverStyle3D',gpu.nt.__version__,device,
                               dict(settings,loop_s=elapsed))
            ex.check_run(scene,(header,arrays))
        except ValueError as err:
            print('solver_error',name,str(err),flush=True)
            header = ex.result(scene,'Newton SolverStyle3D',gpu.nt.__version__,device,settings,
                               'solver_error',str(err))
            ex.save(folder,header,{})
            continue
        ex.save(folder,header,arrays)
        stats,series,idx = ex.measure(scene,ex.load(folder))
        print('complete',name,'hold',series['response_mm'][idx[64:76]].mean(),
              'peak',stats['peak_pct'],'time',elapsed,flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('suite',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    run_suite(args.suite,args.out,prepare(args.suite,args.out))
