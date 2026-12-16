"""A/B the same upper ring and posed targets inside the solver."""
from pathlib import Path
import sys,csv,shutil,hashlib
sys.path.insert(0,'Experiments/TissueUnderCloth')
from records import table,sha
src,d=map(Path,sys.argv[1:])
for file in ('selected.csv','manifest.csv'):
    rows=list(csv.DictReader((src/file).open()))
    for row in rows:
        assert row['action']=='spacer'
        row['action']='waistpin'
        if file=='selected.csv':
            for ext in ('.bin','.skin','.input','.spacer'):
                p=src/(row['case']+ext)
                (d/p.name).symlink_to(p)
                print(p.name,sha(p))
    table(d/file,rows)
shutil.copy(src/'reference.txt',d)
(d/'cases.txt').write_text((src/'cases.txt').read_text().replace('|spacer','|waistpin'))
