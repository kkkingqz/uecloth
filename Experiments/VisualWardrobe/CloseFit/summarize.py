"""Aggregate over common probe IDs, never infer continuous contact from the geometry sample."""
from fit_surface import *


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def col(rows,k):
    return np.array([float(r[k]) for r in rows])


def summarize(out):
    folder=out/'metrics'
    surface=read(folder/'surface.csv')
    checks=read(folder/'contact.csv')
    marks=read(folder/'markers.csv')
    assert (len(surface),len(checks),len(marks))==(720,1440,180)
    def index(rows):
        d={(x['item'],x['body'],int(x['step']),x['mode']):x for x in rows}
        assert len(rows)==len(d)
        return d
    mesh,tests=index(surface),index(checks)
    events=[]
    quality=[]
    motion_stats=[]
    for b in 'SBT':
        for code,steps in [('W44',LOW),('W09',HIGH)]:
            route=read(folder/(code+'_'+b+'.csv'))
            assert len(route)==1054
            for i,r in enumerate(route):
                assert int(r['step'])==i
                if int(r['reset']):
                    assert float(r['carry_mm'])==0.
                if abs(float(r['slide_mm']))>1.e-5 and float(r['gain'])==1:
                    assert abs(abs(float(r['carry_mm']))-float(r['limit_mm']))<1.e-5
            for lo,hi,part in [(0,903,'natural'),(78,249,'upper'),(567,639,'quick'),
                               (663,879,'walk'),(903,963,'release'),(963,1054,'cut')]:
                a=route[lo:hi]
                def v(k):
                    return col(a,k)
                motion_stats.append(dict(item=code,body=b,section=part,first=lo,n=hi-lo,
                    load_min=v('load').min(),load_max=v('load').max(),gravity_max=v('gravity').max(),
                    map_max=v('from_stand').max(),lr_max=abs(v('left')-v('right')).max(),
                    drive_max_mm=abs(v('drive_mm')).max(),held_max_mm=abs(v('carry_mm')).max(),
                    offset_max_mm=abs(v('offset_mm')).max(),slip_steps=np.count_nonzero(abs(v('slide_mm'))>1.e-5)))
            for mode in ('free','baked','curve','total'):
                rows=[mesh[code,b,i,mode] for i in steps]
                for i,r in zip(steps,rows,strict=True):
                    if i in (918,932):
                        assert float(r['skin_delta_mm'])==0.
                    if mode=='total':
                        events.append(dict(**r,drive_mm=route[i]['drive_mm'],offset_mm=route[i]['offset_mm']))
                for key in [mode,mode+'_fit']:
                    a=[tests[code,b,i,key] for i in steps]
                    def v(k):
                        return col(a,k)
                    def nz(k):
                        return int(np.count_nonzero(v(k)))
                    quality.append(dict(item=code,body=b,mode=key,samples=len(a),
                        contact_frames=nz('contact'),pairs=int(v('contact').sum()),fold_frames=nz('fold'),
                        inside_frames=nz('inside'),max_frames=int((v('cap')>1).sum()),max_ratio=v('cap').max(),
                        area_over_max_pct=v('over_pct').max(),reserve_frames=nz('reserve'),new_skin_frames=nz('new_skin'),
                        new_skin_pairs=int(v('new_skin').sum()),hip_pairs=int(v('new_hip').sum()),
                        arm_pairs=int(v('new_arm').sum()),min_near5_pct=v('near5_pct').min(),
                        adjust_peak_mm=v('diff_max_mm').max(),peak_volume_cc=abs(col(rows,'total_cc')).max(),
                        room_max_mm=col(rows,'over_room_mm').max()))
    save(folder/'response.csv',motion_stats)
    save(folder/'quality.csv',quality)
    save(folder/'events.csv',events)
    reference=[r for r in read(fit/'motion.csv') if r['code'] in ('W09','W44')]
    assert len(reference)==6
    save(folder/'vellum.csv',reference)
    print('replay',max(col(marks,'repeat_skin_mm')),max(col(marks,'repeat_cloth_mm')))
    print('volume',max(abs(col(marks,'total_cc'))))
    for code in ('W44','W09'):
        for mode in ('free','baked','curve','total','free_fit','baked_fit','curve_fit','total_fit'):
            a=[r for r in checks if r['item']==code and r['mode']==mode]
            print(code,mode,len(a),*(np.count_nonzero(col(a,k)) for k in ('contact','fold','new_skin','reserve')),
                  (col(a,'cap')>1).sum(),max(col(a,'cap')),max(col(a,'diff_max_mm')))


if __name__=='__main__':
    summarize(Path(sys.argv[1]))
