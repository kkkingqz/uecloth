"""Two TRP shear inputs, prescribed poses and a reduced rail for force control."""
from concurrent.futures import ThreadPoolExecutor
import csv
import ctypes as ct
from pathlib import Path
import sys

import numpy as np

import cloth_exchange as ex

REV = '9c6cbe3a5bef09a967ca8d420056adfafdf1fc9a'
PREFIX = {'straight':'slide_+00_16', 'bias':'slide_-45_04'}
LAWS = {'remote':(0,0.), 'principal':(1,0.), 'fiber12':(0,.12),
        'fiber08':(0,.08), 'both12':(1,.12)}
VARIANTS = {'main':4, 'repeat':4, 'half_dt':8, 'planar':4}


def write_csv(path, rows):
    with path.open('x') as f:
        w = csv.DictWriter(f, rows[0], lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def scenes(suite):
    for cut, prefix in PREFIX.items():
        path, = (suite/'scenes').glob(prefix+'*')
        yield cut, ex.load(path)


class Panel:
    def __init__(self, lib, scene):
        self.lib = ct.CDLL(str(lib.resolve()))
        self.lib.last_error.restype = ct.c_char_p
        i, d = ct.c_int, ct.c_double
        floats, ints = [np.ctypeslib.ndpointer(dtype=t, flags='C_CONTIGUOUS')
                        for t in (np.float64, np.int32)]
        self.lib.run_panel.argtypes = [i,i,floats,ints,floats,ints,i,d,i,d,floats,floats,floats]
        self.lib.run_panel.restype = i
        self.scene = scene
        m,a = scene
        n = len(a['start_m'])
        flags = np.zeros(n, dtype=np.int32)
        flags[a['pins']] = 1
        flags[a['rail']] = 2
        ex.require(n==81 and len(a['tri'])==128 and m['hz']==60 and
                   m['fixture']=='slide' and len(a['force_N'])==360 and
                   not a['velocity_m_s'].any() and not a['gravity_m_s2'].any() and
                   np.all(a['pin_target_m']==a['start_m'][a['pins']]) and
                   np.array_equal(np.sort(a['uv_node']),np.arange(n)) and
                   np.all(a['uv_node'][a['uv_tri']]==a['tri']) and
                   np.all(a['cap']==.10) and np.isclose(a['load_weights'].sum(),1),
                   'unsupported panel or drive')
        uv = a['uv_m'][np.argsort(a['uv_node'])]
        self.args = (n,len(a['tri']),uv,a['tri'],a['mass_kg'],flags)

    def pose(self, law, x, v=None):
        if v is None:
            v = np.zeros_like(x)
        out = np.zeros(1+2*x.size)
        failed = self.lib.run_panel(*self.args,*LAWS[law],0,0.,v,x,out)
        ex.require(not failed, str(self.lib.last_error()))
        return out[0], *out[1:].reshape(2,*x.shape)

    def drive(self, law, variant, folder):
        m,a = self.scene
        sub = VARIANTS[variant]
        # After elimination of the rail, the generalized force is the sum.
        force = np.repeat(a['force_N'][:,0]*a['load_weights'].sum(),sub)
        h = 1/(sub*m['hz'])
        x = np.zeros((len(force)+1,*a['start_m'].shape))
        x[0] = a['start_m']
        trace = np.zeros((len(force),5))
        iso, shear = LAWS[law]
        settings = dict(law=law, principal=bool(iso), onset=1.08, upper=1.10, kappa_N_m=.001,
                        abs_green_limits=[.105,.105,shear] if shear else [2.,2.,2.],
                        membrane_N_m=[1.887,0.,9.67,.70], bend_Nm=1e-6, contact=False,
                        substeps=sub, driver='TRP implicit Euler / one rail DOF')
        flags = self.args[-1].copy()
        if variant=='planar':
            ex.require(np.ptp(x[0,:,1])==0,'nonplanar input')
            flags[flags==0] = 4
        settings['planar'] = variant=='planar'
        failed = self.lib.run_panel(*self.args[:-1],flags,iso,shear,len(force),h,force,x,trace)
        header = ex.result(self.scene,'Codim-IPC panel',REV,'CPU',settings)
        if failed:
            reason = self.lib.last_error().decode()+' at step '+str(failed)
            header.update(status='solver_error',reason=reason)
            data = {}
        else:
            data = dict(time_s=np.arange(len(x))*h,position_m=x)
            ex.check_run(self.scene,(header,data))
        ex.save(folder,header,data)
        np.save(folder/'newton.npy',trace[:failed or len(force)])
        print(folder.name,header['status'],header['reason'],trace.max(0),flush=True)
        return not failed


def affine(a, mm):
    x = a['build_m'].copy()
    x[:,0] += (x[0,2]-x[:,2])*mm/120
    return x


def metrics(a, x):
    p,u,v,s = ex.deformation(x,a['tri'],a['uv_m'][a['uv_tri']])
    return p,u,v,np.abs(u+u*u/2),np.abs(v+v*v/2),np.abs(s)


def admissible(law, p, eu, ev, shear):
    iso, b = LAWS[law]
    good = (eu < (.105 if b else 2)) & (ev < (.105 if b else 2)) & (shear < (b or 2))
    return good & (p < .10) if iso else good


def poses(panel, suite):
    m,a = panel.scene
    yield 'start',a['start_m']
    for mm in (12.35,24.18):
        yield f'affine_{mm}',affine(a,mm)
    for k in (.88,1.11):
        x = a['build_m'].copy()
        x[:,0] *= k
        yield f'scale_x_{k}',x
    for law in ('stock','barrier'):
        run = ex.load(suite/'runs'/(m['name']+'_'+law))
        _,series,_ = ex.measure(panel.scene,run)
        peak = series['peak_pct'].argmax()
        yield 'chaos_'+law,run[1]['position_m'][peak]
        yield 'affine_'+law,affine(a,series['response_mm'][peak])


def controls(panels, suite, out):
    rows, tests = [], []
    for cut,panel in panels.items():
        _,a = panel.scene
        for name,x in poses(panel,suite):
            p,u,v,eu,ev,s = metrics(a,x)
            mm = 1000*(x-a['build_m'])[a['rail'],0].mean()
            row = dict(cut=cut,pose=name,mm=mm,principal_pct=p.max()*100,
                       weft_min_pct=u.min()*100,weft_max_pct=u.max()*100,
                       warp_min_pct=v.min()*100,warp_max_pct=v.max()*100,
                       abs_E11=eu.max(),abs_E22=ev.max(),abs_E12=s.max())
            for law in LAWS:
                value = panel.pose(law,x)[0]
                good = admissible(law,p,eu,ev,s)
                ex.require(np.isfinite(value)==good.all(),f'{name} {law} predicate mismatch')
                row[law+'_bad_faces'] = int((~good).sum())
            rows.append(row)
        # In-plane directions on a flat shear have zero bending. Test the
        # *unprojected* membrane Hessian, including an active principal barrier.
        rng = np.random.default_rng(182)
        for law in LAWS:
            x = affine(a,21 if law in ('principal','both12') else 12.35)
            v = rng.normal(size=x.shape)
            v[:,1] = 0
            v /= np.linalg.norm(v)
            eps = 1e-6
            E,g,Hv = panel.pose(law,x,v)
            ep,gp,_ = panel.pose(law,x+eps*v)
            em,gm,_ = panel.pose(law,x-eps*v)
            derr = abs((ep-em)/(2*eps)-(g*v).sum())/np.linalg.norm(g)
            herr = np.linalg.norm((gp-gm)/(2*eps)-Hv)/np.linalg.norm(Hv)
            # Exercise the signed dihedral gradient on a curved sheet.
            x[:,1] += .002*np.sin(np.pi*(x[0,2]-x[:,2])/.12)
            v = rng.normal(size=x.shape)
            v /= np.linalg.norm(v)
            g3 = panel.pose(law,x)[1]
            ep = panel.pose(law,x+eps*v)[0]
            em = panel.pose(law,x-eps*v)[0]
            bend_err = abs((ep-em)/(2*eps)-(g3*v).sum())/np.linalg.norm(g3)
            tests.append(dict(cut=cut,law=law,energy_J=E,gradient_rel=derr,
                              hessian_rel=herr,curved_gradient_rel=bend_err))
    write_csv(out/'poses.csv',rows)
    write_csv(out/'derivatives.csv',tests)
    for row in tests:
        ex.require(all(row[k]<1e-5 for k in ('gradient_rel','hessian_rel','curved_gradient_rel')), str(row))


def main(suite,out):
    panels = {cut:Panel(out/'panel.so',scene) for cut,scene in scenes(suite)}
    controls(panels,suite,out)
    jobs = [(panel,law,variant,out/'runs'/f'{law}_{variant}__{panel.scene[0]["name"]}')
            for variant in VARIANTS for law in LAWS for cut,panel in panels.items()
            if variant!='planar' or cut=='straight']
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda args: Panel.drive(*args), jobs))
    print('complete',sum(results),'total',len(results))


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
