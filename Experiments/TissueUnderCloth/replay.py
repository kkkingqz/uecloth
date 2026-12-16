"""One-way comparison at fixed fabric positions, including the local normal response."""
from measure import zones,settle
from records import *

d,out,report=map(Path,sys.argv[1:])
assert 'TRP_MOTION_REPLAY_COMPLETE' in (out/'console.log').read_text()
rows=[]
measured={(r['label'],r['zone']):r for r in csv.DictReader((report/'zones.csv').open())}
for key,_,label,mode in jobs(d):
    a=np.fromfile(out/(label+'.replay'),'f').reshape(1261,49)
    assert np.isfinite(a).all()
    s=baseline(d,key[-1])
    t=s['tracks']
    w=s['mask'][np.searchsorted(s['active'],s['marks'])].astype(float)
    error=abs((w@a[:,7:28].reshape(-1,7,3))*10-t['full_mm']).max()
    assert error<.0001
    x=10*(a[:,28:].reshape(-1,7,3)-t['world_cm'])
    for j,zone in enumerate(zones):
        r=measured[label,zone]
        u=norm(x[:,j]-x[1104,j])
        peak=u[1104:1141].max()
        rows.append(dict(label=label,figure=key[-1],variant=r['variant'],rep=r['rep'],zone=zone,
          free_mm=r['free_mm'],replay_mm=peak,linked_mm=r['total_excursion_mm'],
          replay_settle_ms=settle(u[1140:],peak),linked_settle_ms=r['total_settle_ms'],
          load_without=a[1104:1141,j].mean(),load_with=r['shift_load'],error_mm=error))
table(report/'replay.csv',rows)
print(len(rows),max(r['error_mm'] for r in rows))
