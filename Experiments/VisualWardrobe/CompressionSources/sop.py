"""Native VEX/Point Wrangles and live SOP output. Use the common volume calibration."""
import sys
import time
from pathlib import Path
import hou
import numpy as np
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from common import REGIONS, source, calibration, record, from_fields


def cook(op):
    g=op.geometry()
    if g is None or op.errors() or op.warnings():
        raise RuntimeError((op.path(),op.errors(),op.warnings()))
    return g


def wrangle(obj,src,label,code,**params):
    op=obj.createNode('attribwrangle',label)
    op.setInput(0,src)
    for key,val in params.items():
        op.addSpareParmTuple(hou.FloatParmTemplate(key,key,1,default_value=(float(val),)))
        op.parm(key).set(float(val))
    op.parm('snippet').set(code)
    return op


def read(geo,name):
    a=np.frombuffer(geo.pointFloatAttribValuesAsString(name),'f').reshape(-1,3)
    return np.ascontiguousarray(a[:,[0,2,1]]*np.array([1,-1,1],'f'))


def generate(root,b):
    start=time.perf_counter()
    x,f,w,depth,gap=source(root,b)
    hou.hipFile.clear(suppress_save_prompt=True)
    hou.hipFile.setName(str(root/"sop"/(b+".hiplc")))
    obj=hou.node('/obj').createNode('geo','compression_'+b,run_init_scripts=False)
    g=hou.Geometry()
    g.createPoints((x[:,[0,2,1]]*[.001,.001,-.001]).tolist())
    g.createPolygons(f[:,::-1].tolist())
    g.addAttrib(hou.attribType.Point,'region',0.)
    rest=read(g,'P').astype(float)*1000
    np.testing.assert_allclose(rest,x,atol=.0001,rtol=0)
    print('IMPORT sop',b,time.perf_counter()-start,flush=True)
    for j,zone in enumerate(REGIONS):
        t=time.perf_counter()
        label=zone.replace('.','_')
        g.setPointFloatAttribValuesFromString('region',w[:,j].astype('f').tobytes())
        file=root/'sop'/f'{b}_{zone}_input.bgeo.sc'
        g.saveToFile(str(file))
        src=obj.createNode('file','input_'+label)
        src.parm('file').set('$HIP/'+file.name)
        center=np.average(rest,weights=w[:,j]**3,axis=0)
        op=wrangle(obj,src,'fields_'+label,(here/'fields.vfl').read_text(),
                   cx=center[0],cz=center[2],orient_y=1 if zone=='glute.L' else -1)
        for mode in ('sop','sop_blur'):
            if mode=='sop_blur':
                t=time.perf_counter()
                for n in range(2):
                    op=wrangle(obj,op,f'spread_{label}_{n}',(here/'blur.vfl').read_text())
            fields=cook(op)
            np.testing.assert_array_equal(read(fields,'P'),read(g,'P'))
            vectors=np.stack([read(fields,k) for k in ['inward','lateral','edgeward']],axis=1)
            p=from_fields(rest,f,w[:,j],depth,gap,zone,vectors)
            a=calibration(rest,f,p)
            out=wrangle(obj,op,mode+'_'+label,
                '@P += 0.001*(chf("depth_mm")*v@inward + chf("side_mm")*v@lateral + chf("edge_mm")*v@edgeward);',
                depth_mm=a[0],side_mm=a[1],edge_mm=a[2])
            y=read(cook(out),'P').astype(float)*1000
            record(root/mode,b,zone,y-rest,a,t,len(p.ids))
    obj.layoutChildren()
    hou.hipFile.save(str(root/'sop'/(b+'.hiplc')))
    hou.hipFile.load(str(root/'sop'/(b+'.hiplc')),suppress_save_prompt=True)
    for zone in REGIONS:
        for mode in ('sop','sop_blur'):
            op=hou.node('/obj/compression_'+b+'/'+mode+'_'+zone.replace('.','_'))
            measured=read(cook(op),'P').astype(float)*1000-rest
            with np.load(root/mode/f'{b}_{zone}.npz') as cache:
                d=np.zeros_like(x)
                d[cache['ids']]=cache['delta_mm']
            np.testing.assert_allclose(measured,d,atol=.0001,rtol=0)
    print('BODY sop',b,time.perf_counter()-start,flush=True)


root=Path(sys.argv[1])
for name in ('sop','sop_blur'):
    (root/name).mkdir()
print(hou.applicationVersionString(),flush=True)
for b in 'SBT':
    generate(root,b)
