"""Read-only entry point for a VisualWardrobe session. Works without local assets."""
import argparse
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / 'Tasks/VisualWardrobe'
ARCHIVE = ROOT / 'Docs/Reports/VisualWardrobe'
CLOSED = {'recorded', 'skipped'}


def read(name, key):
    with (PLAN / name).open() as f:
        rows = list(csv.DictReader(f))
    result = {row[key]: row for row in rows}
    if not result or len(result) != len(rows):
        raise ValueError(f'empty table or duplicate keys in {name}')
    return result


def verify(stages, modules):
    if list(stages) != [f'V{i:02d}' for i in range(13)]:
        raise ValueError('expected V00..V12')
    text = (PLAN / 'README.md').read_text()
    for code, stage in stages.items():
        if stage['status'] not in CLOSED | {'planned', 'active', 'optional', 'blocked'}:
            raise ValueError(stage)
        if text.count(f'## {code} · ') != 1:
            raise ValueError(f'missing or duplicate section {code}')
        if any(dep not in stages or dep >= code for dep in stage['requires'].split()):
            raise ValueError(f'invalid dependency in {code}')
        if stage['report'] or stage['status'] in CLOSED | {'blocked'}:
            report = ROOT / stage['report']
            if not report.is_file() or report != ARCHIVE / code / 'README.md':
                raise ValueError(f'missing report for {code}')
    for mod in modules.values():
        if not set(mod['stages'].split()) <= stages.keys():
            raise ValueError(mod)
        for k in ('entry', 'reference'):
            if not (ROOT / mod[k]).is_file():
                raise FileNotFoundError(mod[k])
    for path in [*PLAN.glob('*.md'), *ARCHIVE.glob('*/README.md')]:
        for ref in re.findall(r'\]\(([^)]+)\)', path.read_text()):
            if '://' not in ref and not (path.parent / ref.split('#')[0]).exists():
                raise FileNotFoundError(f'{path.name} -> {ref}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', nargs='?', help='V00..V12')
    args = parser.parse_args()
    stages = read('stages.csv', 'id')
    modules = read('modules.csv', 'module')
    verify(stages, modules)
    code = args.stage and args.stage.upper().replace('В', 'V')
    if code and code not in stages:
        parser.error('Укажите V00..V12')
    for key, item in stages.items():
        if code and key != code:
            continue
        deps = item['requires'].split()
        pending = [d for d in deps if stages[d]['status'] not in CLOSED]
        print(key, item['subject'], '·', item['status'], item['report'])
        if pending:
            print('  Ожидаются записи', *pending)
        if code:
            for d in deps:
                print(' ', d, stages[d]['status'], stages[d]['report'])
            for name, row in modules.items():
                if code in row['stages'].split():
                    print(' ', name, row['entry'], row['reference'])
            print('  Задача и инструкции', PLAN / 'README.md', PLAN / 'Handoff.md')


if __name__ == '__main__':
    main()
