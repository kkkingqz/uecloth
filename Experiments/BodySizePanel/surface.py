"""Blender BVH rest-surface diagnostics. Distinguish previously present pairs from new pairs."""
import sys,csv,json
from collections import Counter
from pathlib import Path
import numpy as np
from mathutils.bvhtree import BVHTree
panel,d=map(Path,sys.argv[sys.argv.index('--')+1:])
manifest=json.loads((panel/'avatars.json').read_text())
base=set()
with (d/'intersections.csv').open('w') as pairs,(d/'surface.csv').open('w') as summary:
    wp=csv.writer(pairs,lineterminator='\n')
    wp.writerow(['id','first','second','dominant_first','dominant_second','in_A'])
    ws=csv.writer(summary,lineterminator='\n')
    ws.writerow(['id','pairs','extra_vs_A','min_area_mm2','regions'])
    for k,info in manifest.items():
        p=panel/info['avatar']
        g=np.load(p/'A.npz')
        top=np.load(p/'topology.npz')
        v=g['vertices_cm']
        tri=top['faces']
        faces=tri.tolist()
        ids=top['indices'][np.arange(len(v)),top['weights'].argmax(1)]
        names=top['labels'][ids]
        def region(a):return Counter(names[tri[a]]).most_common(1)[0][0]
        t=BVHTree.FromPolygons(v.tolist(),faces,all_triangles=True)
        hits={(a,b) for a,b in t.overlap(t) if a<b and not set(faces[a])&set(faces[b])}
        if k=='A':base=hits.copy()
        zones=set()
        for a,b in sorted(hits):
            r,s=region(a),region(b)
            wp.writerow([k,a,b,r,s,int((a,b) in base)])
            zones.update((r,s))
        a,b,c=v[tri].transpose(1,0,2)
        areas=np.linalg.norm(np.cross(b-a,c-a),axis=1)*50
        assert np.isfinite(areas).all() and areas.min()>0
        ws.writerow([k,len(hits),len(hits-base),round(areas.min(),6),' '.join(sorted(zones))])
