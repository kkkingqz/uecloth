"""Compare live clocks only within the run without mesh output and reference simulation."""
import json,re,sys
from pathlib import Path
import numpy as np
from costs import read,save,values


def run(root,bodies='BST',outfits=('W09_W21','W09_W44'),*,steps=390,phase=slice(36,300)):
    rows=[]
    for body in bodies:
        d=root/body
        folder=d/'timing'
        log=(folder/'main/run.log').read_text(errors='ignore')
        assert f'V07_COMPLETE {len(outfits)}' in log and 'hardware=1 timestamps=1 solver=CPU' in log
        assert json.loads((folder/'reads.json').read_text())
        samples=read(d/'timing.host.csv')[1:]
        text=(folder/'worker.log').read_text()
        for uid in outfits:
            name=uid+'_fast0'
            start=float(re.search(r'start '+name+r' ([.\d]+)',text)[1])
            end=float(re.search(r'done '+name+r' [.\d]+ ([.\d]+)',text)[1])
            host=[a for a in samples if start+1<float(a['epoch'])<=end]
            assert host
            assert not (folder/'main'/(name+'.solver')).exists()
            assert not (folder/'main'/(name+'.bin')).exists()
            assert not (folder/name/'source.bin').exists()
            assert not list((folder/name).glob('*.npy'))
            wr=read(folder/name/'timing.csv')
            ue=read(folder/'main'/(name+'.csv'))
            hist=read(d/'live'/name/'timing.csv')
            assert len(ue)==len(wr)==len(hist)==steps
            for field in ('press','carry_mm','bytes','active','cached','step'):
                np.testing.assert_allclose(values(wr,field),values(hist,field),atol=1.e-6,rtol=0.)
            for i,r in enumerate(ue):
                assert int(r['step'])==i and int(r['restart'])==int(i==0)
                assert int(r['sub'])==int(r['it'])==(4 if i else 0)
                assert float(r['pin_mm'])==float(r['proxy_mm'])==0 and float(r['gpu_ms'])>0
            times=values(ue,'interval_ms')[phase]
            row=dict(body=body,uid=uid,n=len(times),fps=1000./times.mean(),within33=int((times<=1000/30).sum()),
                     first_ms=float(ue[0]['interval_ms']),bytes=int(wr[0]['bytes']))
            for key in ('interval_ms','gpu_ms','chaos_ms','input_ms','output_ms','submit_ms',
                        'body_ms','tissue_ms','guide_ms','display_ms','calc_ms','cpu_ms','socket_ms','cuda_ms'):
                if key=='socket_ms':
                    v=values(wr,'rx_ms')+values(wr,'tx_ms')
                elif key=='cuda_ms':
                    v=sum(values(wr,k) for k in ('gap_gpu_ms','guide_gpu_ms','anchor_gpu_ms','display_gpu_ms'))
                else:
                    v=values(ue if key in ue[0] else wr,key)
                row[key],row[key+'_p95']=np.percentile(v[phase],[50,95])
            for key in ('other_cores','wait_cores','swap_in_mib_s','swap_out_mib_s','gpu_busy_pct','gpu_total_mib'):
                row[key],row[key+'_p95']=np.percentile(values(host,key),[50,95])
            rows.append(row)
    save(root/'timing.csv',rows)


if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2:] or 'BST')
