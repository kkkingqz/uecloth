"""Second editor session on S. Include the whole release of the 187-frame pull."""
from pathlib import Path
import sys


def generate(out):
    root=out/'confirm'
    root.mkdir()
    (root/'input').symlink_to('../batch/input')
    cases=[]
    for line in (out/'batch/plan.txt').read_text().splitlines():
        fields=line.split()
        code,b,profile,key=fields[0].split('_')
        if b!='S' or key=='reach':
            continue
        if key in ('rest','repeat'):
            if code!='W44':
                continue
            fields[6]='187'
        elif key=='pull' and profile!='base':
            continue
        cases.append(' '.join(fields))
    (root/'plan.txt').write_text('\n'.join(cases)+'\n')


if __name__=='__main__':
    generate(Path(sys.argv[1]))
