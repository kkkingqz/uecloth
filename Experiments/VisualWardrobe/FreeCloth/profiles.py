"""Join measured frames with sampled visible-mesh contacts. Extract both LOD transitions."""
import sys
import csv
from pathlib import Path
from review import save, take, dist, rms


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def summarize(out):
    src=out/'metrics'
    profiles=[]
    events=[]
    visible={r['id'][:3]:r['points'] for r in read(src/'screen.csv') if r['id'].endswith('_uncut')}
    for batch in ('screen','cost','refine','material','serial'):
        folder=out/batch
        traces=read(src/(batch+'.csv'))
        contacts=read(src/(batch+'_contact.csv'))
        assert [r['id'] for r in traces]==[l.split()[0] for l in (folder/'plan.txt').read_text().splitlines()]
        for r in traces:
            assert r['gpu_valid']==r['frames']
            assert float(r['pin_mm'])==float(r['proxy_mm'])==0
            name=r['id']
            sub=[x for x in contacts if x['id']==name]
            if not sub:
                continue
            row=dict(batch=batch,id=name,samples=len(sub))
            for key in ['body_pairs','self_pairs','free_body_pairs','free_self_pairs']:
                counts=[int(x[key]) for x in sub]
                row[key]=sum(counts)
                row[key+'_peak']=max(counts)
                row[key+'_frames']=sum(c>0 for c in counts)
            row['mean_gap_p10_mm']=sum(float(x['gap_p10_mm']) for x in sub)/len(sub)
            profiles.append(row)
            if name.endswith('_lod'):
                t=read(folder/(name+'.csv'))
                _,x=take(folder,name,int(visible[name[:3]]))
                for i in (15,16,17,38,39,40):
                    d=dist(x[i],x[i-1])
                    events.append(dict(id=name,**t[i],all_step_max_mm=d.max(),all_step_rms_mm=rms(d)))
    save(src/'profiles.csv',profiles)
    save(src/'events.csv',events)


if __name__=='__main__':
    summarize(Path(sys.argv[1]))
