"""Warm replay with fresh device resources and a different frame order."""
from device import Display, data, frame, model, wp, np, Path, sys, time, save
from skirt_results import costs


def run(out,c5,h,ax):
    wp.set_device('cuda:0')
    results=[]
    samples=[]
    for b in 'TBS':
        s=model(ax,'W44_'+b)
        n=len(s.m.rest)
        first=frame(data(c5,h,s,b,'band','normal','rest'),0,n)
        dev=Display(s,first[0])
        dev.prepare(first,32,36,True,-1.,2)
        for mode in (['renew','band'] if b!='T' else ['band']):
            for preset in ('drop','normal'):
                rec=data(c5,h,s,b,mode,preset,'move')
                stem='_'.join([b,mode,preset,'move'])
                expected=np.load(out/'stage/contact'/(stem+'.npy'))
                for order,indices in [('forward',range(96)),('backward',range(95,-1,-1))]:
                    rows=[]
                    for i in indices:
                        start=time.perf_counter()
                        p,gpu,wall=dev.compute(frame(rec,i,n))
                        p*=.001
                        elapsed=(time.perf_counter()-start)*1000.
                        np.testing.assert_array_equal(p,expected[i])
                        rows.append(dict(case=stem,order=order,frame=i,gpu=gpu,wall=wall,input_output=elapsed))
                    samples+=rows
                    results.append(dict(case=stem,order=order,count=len(rows),**costs(rows)))
    save(out/'metrics/repeat.csv',results)
    save(out/'metrics/repeat_samples.csv',samples)
    print(len(samples),costs(samples),np.percentile([r['input_output'] for r in samples],[50,95,100]))


if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
