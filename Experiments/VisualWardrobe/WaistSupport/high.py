"""Can the detached 28 mm webbing encircle the natural waist of B? Static only."""
from measure import table,norm
from depth import args,body_inputs,Path,sys,np,matrix
from slide import Sample,volume
from shapely.geometry import MultiPoint
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'FitCapacity'))
from inputs import previous,Geometry


def test(out):
    x,f,ins,room,travel=body_inputs('B',*args)
    rig=np.load(matrix/'B/rig.npz')
    h=10*float(rig['waist_z'])
    bones=rig['indices'][np.arange(len(x)),np.argmax(rig['weights'],axis=1)]
    region=np.logical_or.reduce([np.char.startswith(rig['labels'][bones],p)
                                  for p in ('spine','pelvis','upperleg')])
    faces=f[region[f].all(1)]
    patch=Sample(x,f,room,travel,'belt',0.)
    src=out/'WebbingMotion_B_665'
    m=np.load(src/'meta.npz')
    n=m['rings'].shape[1]
    faces_belt=np.load(src/'W49.npz')['f'][int(m['nf']):int(m['nf'])+4*n]-int(m['n'])
    geo=Geometry(previous/'geometry.so',f,dict(f=faces_belt,mass=np.ones(3*n)))
    rows=[]
    def solve(request,clearance,record):
        change,used,_=patch.shape(request,0.)
        skin=x.copy()
        skin[patch.ids]+=change
        dv=(volume(skin[f])-volume(x[f]))/1000
        # Convex hull of all triangles clipped to the height interval of the band.
        a,b=skin[faces.ravel()],skin[np.roll(faces,1,axis=1).ravel()]
        parts=[a[np.abs(a[:,2]-h)<=14]]
        for z in (h-14,h+14):
            k=(a[:,2]<=z)!=(b[:,2]<=z)
            d=b[k]-a[k]
            parts.append(a[k]+d*((z-a[k,2])/d[:,2])[:,None])
        hull=MultiPoint(np.vstack(parts)[:,:2]).convex_hull
        offset=max(clearance,(665-hull.length)/(2*np.pi))
        for _ in range(6):
            line=hull.buffer(offset,quad_segs=32).exterior
            xy=np.array([line.interpolate(i/n,normalized=True).coords[0] for i in range(n)])
            p=np.vstack([np.column_stack((xy,np.full(n,z))) for z in (h+14,h,h-14)])
            gap=geo.closest(skin,p)[0]
            if gap.min()>=clearance:
                break
            offset+=clearance-gap.min()+.01
        assert gap.min()>=clearance
        dist=norm(xy-np.roll(xy,1,axis=0))
        peak=dist.max()/(665/n)
        if record:
            checks=ins.pairs(x,f,[skin])[0]
            hits=geo.pairs(skin,[p])[0]
            rows.append(dict(load_mm=request,accepted_mm=used,volume_cc=dv,skin_checks='/'.join(map(str,checks)),
                clearance_mm=clearance,hull_mm=hull.length,perimeter_mm=dist.sum(),peak_ratio=peak,
                min_gap_mm=gap.min(),body=hits[0],self=hits[1]))
            if record=='fit':
                np.savez(out/f'waist_{clearance}.npz',skin_mm=skin,strip_mm=p,faces=faces_belt)
        return peak
    for clearance in (1.7,7.):
        lo,hi=0.,15.
        assert solve(lo,clearance,'base')>1.02 and solve(hi,clearance,'end')<1.02
        for _ in range(8):
            mid=(lo+hi)/2
            if solve(mid,clearance,None)>1.02:
                lo=mid
            else:
                hi=mid
        solve(hi,clearance,'fit')
    table(out/'high.csv',rows)


if __name__=='__main__':
    test(Path(sys.argv[1]))
