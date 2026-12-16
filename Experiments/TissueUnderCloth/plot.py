"""Measured signed excursions for the same geometry with and without feedback."""
from records import *
c,dp,doc=map(Path,sys.argv[1:])
data=[]
for k in 'ABHNLOT':
    s=baseline(c,k)
    j=s['marks'][0]
    t=s['tracks']
    for n in (32,34):
        for rep in (1,2,3):
            key=f'teagan{n}_{k}_moving_{rep}'
            raw,x,z,p,q,y=buffers(c,key)
            x0=y[1104:1201,j].astype(float)
            trial=np.fromfile(dp/(key+'.replay'),'f').reshape(1261,49)[1104:1201,28:31]
            ref=t['world_cm'][1104:1201,0]
            linked=(x0-ref)*10
            direct=(trial-ref)*10
            for i in range(len(ref)):
                data.append(dict(figure=k,size=n,rep=rep,frame=1104+i,load=p[1104+i,0],
                  free_x=t['full_mm'][1104+i,0,0],direct_x=direct[i,0]-direct[0,0],linked_x=linked[i,0]-linked[0,0]))
table(doc/'chest.csv',data)
svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1020" height="440" viewBox="0 0 1020 440">',
'<rect width="1020" height="440" rx="12" fill="#f3f7fc"/>',
'<g font-family="sans-serif" font-size="15" fill="#19354d">',
'<text x="32" y="36" font-size="21" font-weight="bold">Teagan 32 · Смещение левой точки груди при боковом движении</text>',
'<text x="32" y="64">Медианы 21 траектории по оси X, мм. Отсчёт от позы в начале разгона.</text>']
def x(f):return 68+9.25*(f-1104)
def y(u):return 225-14*u
for v in [-8,-4,0,4,8]:
    svg.append(f'<path d="M68 {y(v)}h888" stroke="#bbcddb"/><text x="49" y="{y(v)+5}" text-anchor="end">{v}</text>')
for f in range(1104,1201,12):
    stroke='#84364c' if f==1140 else '#d2deea'
    svg.append(f'<path d="M{x(f)} 94v260" stroke="{stroke}"/><text x="{x(f)}" y="378" text-anchor="middle">{f}</text>')
svg.append('<text x="401" y="86" fill="#84364c" text-anchor="middle">Стоп</text>')
for key,label,start,color,width,dash in [('direct_x','Только вдавливание',360,'#dc8021',5,''),('free_x','Без одежды',68,'#223c68',2,'stroke-dasharray="5 4"'),('linked_x','Вдавливание и усиление пружин',637,'#007e7d',3,'')]:
    vals=np.array([r[key] for r in data if r['size']==32]).reshape(21,97)
    pts=' '.join(f'{x(1104+i)},{y(u):.2f}' for i,u in enumerate(np.median(vals,axis=0)))
    svg.append(f'<g stroke="{color}" stroke-width="{width}" fill="none" {dash}><polyline points="{pts}"/><path d="M{start} 412h36"/></g>')
    svg.append(f'<text x="{start+46}" y="417">{label}</text>')
(doc/'chest.svg').write_text('\n'.join(svg+['</g></svg>','']))
