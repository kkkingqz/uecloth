from tables import read,sys,Path,save,np


def report(out,variant):
    m=out/'metrics'
    rows=dict(read(m/(variant+".csv")))
    ref=dict(read(m/'finished.csv'))
    summaries=[]
    assert len(rows)==(2080 if variant=="lite" else 1900)
    for k in sorted({key[:3] for key in rows}):
        a=[v for key,v in rows.items() if key[:4]==k+('move',)]
        pivot=90 if k[0].startswith('W21') else 44
        t=k+('move',pivot)
        j=k+('rest',pivot)
        assert len(a)==(181 if pivot==90 else 9)
        summaries.append(dict(pair=k[0],mode=k[1],preset=k[2],n=len(a),
            body=sum(int(r['body']) for r in a),self=sum(int(r['self']) for r in a),
            hit_frames=sum(int(r['body'])+int(r['self'])>0 for r in a),
            max_ratio=max(float(r['stretch']) for r in a),
            median_ms=np.median([float(r['ms']) for r in a]),frame=pivot,
            full_near_pct=ref[t]['near_pct'],lite_near_pct=rows[t]['near_pct'],
            back_mm=float(rows[t]['back'])-float(rows[j]['back'])))
    save(m/(variant+"-summary.csv"),summaries)


if __name__=='__main__':
    for variant in ("lite","local"):
        report(Path(sys.argv[1]),variant)
