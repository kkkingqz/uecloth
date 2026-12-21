"""Track all descendants of one run and the rest of the host, once per second."""
import csv,subprocess,sys,time,psutil
from pathlib import Path

def measure():
    cpu={}
    for p in psutil.process_iter(['cpu_times','ppid','name','memory_info']):
        a=p.info
        if a['cpu_times'] and a['memory_info']:
            cpu[p.pid]=(sum(a['cpu_times'][:2]),a['ppid'],a['name'],a['memory_info'].rss/2**20)
    return cpu

def gpu():
    q=subprocess.check_output(['nvidia-smi','--query-gpu=memory.used,utilization.gpu,power.draw',
                               '--format=csv,noheader,nounits'],text=True)
    return list(map(float,q.splitlines()[0].split(',')))

def machine():
    # The process namespace may exclude other users or concurrent virtual machines.
    # Linux user and nice already include guest and guest_nice.
    c=psutil.cpu_times()
    swap=psutil.swap_memory()
    return c.user+c.nice+c.system+c.irq+c.softirq,c.iowait,swap.sin/2**20,swap.sout/2**20

def quiet():
    stable=0
    prev=machine()
    since=time.monotonic()
    for _ in range(45):
        time.sleep(2.)
        now=time.monotonic()
        sample=machine()
        busy,wait,si,so=[(a-b)/(now-since) for a,b in zip(sample,prev)]
        used,util,_=gpu()
        print('busy wait swap_in swap_out gpu',busy,wait,si,so,util,flush=True)
        ok=busy<4 and wait<1.5 and si+so<2 and util<25
        stable=stable+1 if ok else 0
        if stable==3:
            return 0
        prev,since=sample,now
    print('BACKGROUND_BUSY: no quiet window, flag this run as loaded',flush=True)
    return 0

def run(log,command):
    old=measure()
    total=machine()
    start=prev=time.monotonic()
    with log.open('x') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['s','ue_cores','worker_cores','external_cores','top_external','top_cores',
                    'ue_mib','worker_mib','gpu_total_mib','gpu_busy_pct','watts','all_cores','wait_cores','swap_in_mib_s','swap_out_mib_s','other_cores','available_mib','epoch'])
        w.writerow([0,0,0,0,'',0,0,0,*gpu(),0,0,0,0,0,psutil.virtual_memory().available/2**20,time.time()])
        p=subprocess.Popen(command)
        while p.poll() is None:
            time.sleep(1)
            data=measure()
            now=time.monotonic()
            ids={p.pid}
            while True:
                extra={pid for pid,v in data.items() if v[1] in ids}-ids
                if not extra: break
                ids.update(extra)
            totals=[0.,0.,0.]
            rss=[0.,0.,0.]
            top=('',0.)
            for pid,(cpu,_,name,mib) in data.items():
                kind=2 if pid not in ids else int(not name.startswith('UnrealEditor'))
                active=max(0.,(cpu-old.get(pid,[cpu])[0])/(now-prev))
                totals[kind]+=active
                rss[kind]+=mib
                if kind==2 and active>top[1]:
                    top=(name,active)
            sample=machine()
            rates=[(a-b)/(now-prev) for a,b in zip(sample,total)]
            total=sample
            extra=max(0.,rates[0]-sum(totals[:2]))
            w.writerow([now-start,*totals,*top,*rss[:2],*gpu(),*rates,extra,psutil.virtual_memory().available/2**20,time.time()])
            f.flush()
            old,prev=data,now
        return p.returncode

if __name__=='__main__':
    if sys.argv[1]=='quiet':
        sys.exit(quiet())
    sys.exit(run(Path(sys.argv[1]),sys.argv[2:]))
