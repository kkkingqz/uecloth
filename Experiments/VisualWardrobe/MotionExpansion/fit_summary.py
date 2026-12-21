"""Report all static attempts, without hiding a rejected starting placement."""
from pathlib import Path
import re,sys
from costs import read,save
from package_io import Package,sha
from combined import profiles,shorts


def summarize(root):
    log=[]
    summary=[]
    for b in ('New1','New2'):
        chosen=(root/(b+'.trial')).read_text().strip()
        times=(root/(b+'.static.log')).read_text()
        for trial in ('oriented','raised'):
            path=root/trial/b
            if not path.is_dir():
                continue
            for name in ('none','press'):
                log.extend(dict(trial=trial,chosen=int(trial==chosen),**r) for r in
                           read(path/'static'/f'W13_{b}_{name}.csv'))
            if trial!=chosen:
                continue
            pack=path/'fit/package'
            package=Package(pack)
            assert package.files['body']==Package(profiles/b/'fit/package').files['body']
            assert package.files['item_W13']==Package(shorts/'oriented/B/fit/package').files['item_W13']
            def seconds(kind):
                return float(re.search(r'^'+trial+' '+kind+r'_seconds ([.0-9]+)',times,re.M)[1])
            summary.append(dict(body=b,trial=chosen,fit_s=seconds('fit'),package_s=seconds('package'),
                 bytes_new=sum((pack/f'{k}_W13.npz').stat().st_size for k in ('fit','set')),
                 skin_sha=package.files['body'],cloth_sha=package.files['item_W13'],index_sha=sha(pack/'index.json')))
    save(root/'static.csv',log)
    save(root/'static_cost.csv',summary)


if __name__=='__main__':
    summarize(Path(sys.argv[1]))
