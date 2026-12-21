from sequence import prepare,Path,sys
prepare(Path(sys.argv[1]),Path(sys.argv[2]))
mode=sys.argv[3]
if mode=='reference':
    methods=['full']
elif mode=='compare':
    methods=['fast','cached','local']
elif mode=='timing':
    methods=['fast','local','fast','cached','full']
else:
    raise ValueError(mode)
target=Path(sys.argv[2])/'main/plan.txt'
lines=[]
for j,key in enumerate(methods):
    for uid in ('W09_W21','W09_W44'):
        clip='whole' if mode=='timing' else 'joined'
        lines.append(f'{uid}_{key}{j} {uid} {clip} full all base 390 4 4 1 1 0 3 0 999\n')
target.write_text(''.join(lines))
