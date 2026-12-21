"""Check every UV corner in the archived UE matrix before enabling the optional tile preview."""
import sys
from library import Path, np, textures, json, item, patterns, panels, names, values, working, line

def build(room,root,check):
    root.mkdir(parents=True)
    (root/'fabrics.txt').write_text(''.join(line([t['fabric'],t['name'],t['color_srgb'][1:],t['ue_tiling_per_m'],
        t['ue_cloth']['cloth'],*values(t['fabric']),*working(t['fabric'])]) for t in textures))
    steps=[]
    for desc in json.loads((Path(__file__).parents[1]/'FabricTextures/atlases.json').read_text()):
        code=desc['code']
        key,=desc['fabrics']
        dst=root/code
        dst.mkdir()
        g,_=item(patterns,code)
        for figure in 'BST':
            with (room/figure/code/'sf7.bin').open('rb') as fp:
                fp.read(16)
                for _ in range(2):
                    n,m,k=np.fromfile(fp,'i',3)
                    ids=np.fromfile(fp,'i',m)
                    tri=np.fromfile(fp,'i',k).reshape(-1,3)
                    uv=np.fromfile(fp,'f',m*2).reshape(-1,2)
                    fp.read(8*m)
                assert n==len(g['mass'])
                np.testing.assert_array_equal(ids[tri],g['f'])
                np.testing.assert_array_equal(uv[tri],(g['uv'][g['face_uv']]*.001).astype('f'))
            print(figure,code,k,'corners')
            steps+=['pair '+figure+' '+code,'shot '+figure+'_'+code]
        with (dst/'panels.bin').open('wb') as fp,(dst/'panels.txt').open('w') as labels:
            for name in sorted(set(panels(g))):
                face=panels(g)==name
                indices=g['f'][face].ravel()
                tex=g['uv'][g['face_uv'][face]].reshape(-1,2)*[.001,-.001]
                if name in desc['parts_grain_rotated']:
                    tex=tex[:,::-1]*[-1,1]
                np.array([len(indices)],'<i4').tofile(fp)
                indices.astype('<i4').tofile(fp)
                tex.astype('<f4').tofile(fp)
                g['direction_coeff'][face].astype('<f4').tofile(fp)
                labels.write(line([code+'_'+name,names.get(name,name),key,*values(key),*working(key)]))
    if check:
        steps+=['color 29CDAD','shot tinted','zoom','shot detail']
        for t in textures:
            steps+=['preset '+t['fabric'],'shot detail_'+t['fabric']]
        (root/'checks.txt').write_text('\n'.join(steps)+'\n')

if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]=='check')
