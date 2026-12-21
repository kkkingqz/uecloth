"""Measure creation and consumption separately. The UE run still reads V09.6.1."""
from pathlib import Path
import sys,time,resource,subprocess
import numpy as np
from package_io import Package,SETS,sha

def timer():
    return time.perf_counter(),time.process_time()

def measure(stage,job):
    t,c=timer()
    result=job()
    print(stage,'wall_s',round(time.perf_counter()-t,6),'cpu_s',round(time.process_time()-c,6),
          'max_mib',round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2),flush=True)
    return result

def run(dst,ref):
    import build_cache
    if not dst.exists():
        # Time only the three top-level bake operations. No profiler inside the kernels.
        original=build_cache.track
        def setup(event,args):
            original(event,args)
        sys.addaudithook(setup)
        import static_fit,bake
        body,fit,export=static_fit.body_inputs,static_fit.fit,bake.bake
        static_fit.body_inputs=lambda *a,**k:measure('body_inputs',lambda:body(*a,**k))
        static_fit.fit=lambda *a,**k:measure('fit_'+a[1],lambda:fit(*a,**k))
        bake.bake=lambda *a,**k:measure('export_sets',lambda:export(*a,**k))
        # build_cache.run installs its own hook. Retire this early import tracker.
        original=lambda *_:None
        measure('build',lambda:build_cache.run(dst))
    else:
        measure('reuse',lambda:build_cache.run(dst))
        a,b=Package(dst/'package'),Package(ref)
        for code in a.files:
            x,y=a.get(code),b.get(code)
            assert set(x)==set(y)
            for k in x:
                np.testing.assert_array_equal(x[k],y[k])
        print('identical components',len(a.files))

if __name__=='__main__':
    run(*map(Path,sys.argv[1:]))
