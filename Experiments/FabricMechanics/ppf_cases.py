"""01.8.3. Fixed geometry, no material search."""
from pathlib import Path
import json
import sys
import csv
import numpy as np

import cloth_exchange as ex
from samples import grid


def table(path,rows):
    with path.open('x') as f:
        w = csv.DictWriter(f,rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def save(out,name,a,*,source='',start,body=0,static=True,correct=True,
         offset=4,cap=.10,gravity=0.,lift=False,hz=120,duration=2):
    folder = out/'cases'/name
    folder.mkdir(parents=True)
    # Uniform extension in exactly one direction, hence a common area ratio.
    ratio = (300 if body else 240)/start
    density = .17*(ratio if correct else 1)
    padding = offset*.0005 if body else .0005
    cloth = {'density':density,'young-mod':60.,'bend':.1,'strain-limit':cap,
             'contact-gap':.001,'contact-offset':padding,'friction':.30,
             'deformation-damping':.01,'bending-damping':.001}
    solver = {'dt':1./hz,'fps':float(hz),'gravity':[0.,0.,-float(gravity)],
              'frames':int(duration*hz),'air-density':0.}
    cfg = dict(source=source,start_mm=start,body_mm=body,static_rest=static,
               lift=lift,cloth=cloth,solver=solver)
    (folder/'case.json').write_text(json.dumps(cfg,indent=2)+'\n')
    np.savez(folder/'input.npz',**a)


def generate(suite,out):
    for source in ('flat','stretch_2d','stretch_transfer'):
        scene = ex.load(suite/'scenes'/source)
        m,b = scene
        x = b['start_m']
        rest = x.copy()
        rest[:,2] *= .24/np.ptp(rest[:,2])
        a = dict(start=x,rest=rest,tri=b['tri'],uv=b['uv_m'][b['uv_tri']],
                 pins=b['pins'],body=b['body_m'][0],faces=b['body_tri'])
        np.testing.assert_allclose(ex.deformation(rest,a['tri'],a['uv'])[0],0,atol=1e-6)
        common = dict(source=source,start=round(1000*np.ptp(x[:,2]),3),hz=240)
        save(out,source,a,duration=6,**common)
        if source=='stretch_2d':
            save(out,'as_built',a,static=False,correct=False,duration=6,**common)
            save(out,'raw_density',a,correct=False,**common)
        if source=='flat':
            for tag,cap in [('limited',.1),('open',0.)]:
                save(out,'load_'+tag,a,gravity=60,cap=cap,duration=1,**common)
    N = 32
    rest,tri,uv = grid(N,6,.30,.06,.30)
    rows = []
    for perimeter in (280,300,305,330,345):
        lower = perimeter+2*np.pi*4
        regular = perimeter+2*N*np.tan(np.pi/N)*4
        rows.append(dict(body_mm=perimeter,lower_mm=lower,aligned_mm=regular,
                         lower_pct=(lower/300-1)*100,margin_mm=330-lower,
                         feasible=regular<330,impossible=lower>=330))
    table(out/'geometry.csv',rows)

    def ring(name,perimeter,start,grip=False,**kw):
        body,faces,_ = grid(N,30,perimeter/1000,.30,perimeter/1000,.12)
        x,_,_ = grid(N,6,.30,.06,start/1000)
        a = dict(start=x,rest=rest,tri=tri,uv=uv,pins=np.arange(N if grip else 0),
                 body=body,faces=faces)
        save(out,name,a,start=start,body=perimeter,gravity=9.81 if grip else 0.,**kw)

    ring('free_280',280,312)
    ring('free_300',300,326)
    ring('wide_start',300,329.5)
    ring('exact_limit',300,330)
    ring('held',300,326,True)
    ring('lift',300,326,True,lift=True)
    ring('lift_repeat',300,326,True,lift=True)
    ring('lift_half_dt',300,326,True,lift=True,hz=240)
    ring('lift_open',300,326,True,lift=True,cap=0.)
    ring('gap3_305',305,329.5,offset=3)
    ring('conflict_305',305,337,duration=.25)
    ring('open_305',305,337,cap=0.)


if __name__=='__main__':
    generate(*map(Path,sys.argv[1:]))
