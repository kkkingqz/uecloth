"""Remeasure actual meshes. All output distances in centimetres unless marked mm."""
from panel import c,axes,auto,root,here,Path,sys,json,np,csv,limbs,dump
from calibrate import controls
import anny,torch
sys.path.insert(0,str(auto))
from torso_section import circumference_section

def write(file,rows):
    with file.open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        for r in rows:w.writerow({k:round(float(v),5) if isinstance(v,(float,np.floating)) else v for k,v in r.items()})

def audit(panel,previous):
    d=c.fresh('Anny_25_measurements_topology_and_rest_contact')
    print(d,flush=True)
    (d/'sources.txt').write_text(str(panel)+'\n'+str(previous)+'\n')
    c.blender(d,'surface',here/'surface.py',panel,d,limit=900)
    torch.set_num_threads(3)
    m=anny.Anny(rig='anny',topology='anny',skinning_method='lbs',phenotypes='all',local_changes='default').float()
    waist=anny.Anthropometry(m).waist_vertex_indices
    catalog=json.loads((panel/'avatars.json').read_text())
    presets=json.loads((here/'profiles.json').read_text())
    refs=json.loads((panel/'export_1/profiles.json').read_text())
    rows=[];details=[];pairs=[];anchors=[]
    for k,item in catalog.items():
        p=panel/item['avatar']
        assert (p/'profile.txt').read_text().strip()==k
        for name in ('A','base',k):assert c.sha(p/(name+'.npz'))==item['mesh']
        assert c.sha(p/'topology.npz')==catalog['A']['topology']
        raw=np.load(p/'A.npz')
        top=np.load(p/'topology.npz')
        assert refs[k]['morphological_age']==25 and refs[k]['phenotype_kwargs']['gender']==1.
        assert set(presets[k]['local_changes'])<=set(m.local_change_labels)
        v=raw['vertices_cm']
        heads=raw['bone_heads_cm']
        poses=raw['rest_bone_poses_m']
        w=top['weights'];indices=top['indices']
        faces=top['faces']
        labels=list(top['labels'])
        assert all(np.isfinite(raw[n]).all() for n in raw.files)
        assert faces.min()>=0 and faces.max()<len(v)
        assert np.allclose(poses[:,:3,3]*100,heads,atol=1e-5)
        assert np.allclose(np.linalg.det(poses[:,:3,:3]),1.,atol=1e-5)
        assert np.all(top['parents']<np.arange(len(heads))) and top['parents'][0]==-1
        assert indices.min()>=0 and indices.max()<len(labels)==len(heads)
        assert np.all(w>=0) and np.allclose(w.sum(1),1.,atol=1e-6)
        def joint(name):return heads[labels.index(name)]
        lengths=limbs(p,k)
        line=v[waist]
        # Circumferences from actual vertices before rounding. Use archived section heights.
        values=dict(height=np.ptp(v[:,2]),bust=circumference_section(v,faces,raw['bust_z']),
            shoulder_span=joint('upperarm01.L')[0]-joint('upperarm01.R')[0],
            arm=raw['arm_perimeter_cm'][len(raw['arm_perimeter_cm'])//2],
            waist=np.linalg.norm(line-np.roll(line,1,axis=0),axis=1).sum(),
            hips=circumference_section(v,faces,raw['hips_z']),
            arm_length=lengths['arm_length'],leg_length=lengths['leg_length'])
        for n,f in refs[k]['measures_cm'].items():assert round(float(values[n]),1)==f,(k,n,values[n],f)
        rows.append(dict(id=k,**values))
        details.append(dict(id=k,**lengths,**{n:float(raw[n+'_z']-v[:,2].min()) for n in ('bust','hips','waist')}))
        if k in 'ADF':
            old=previous/k/'avatar'
            exact=True
            for file in ('A.npz','topology.npz'):
                a,b=np.load(old/file),np.load(p/file)
                assert a.files==b.files and all(np.array_equal(a[n],b[n]) for n in a.files),k
                exact &= c.sha(old/file)==c.sha(p/file)
            anchors.append(dict(id=k,identical_arrays=True,identical_files=exact))
        if k in controls:
            axis,aim,_=controls[k]
            delta={n:values[n]-rows[0][n] for n in axes}
            others={n:abs(x) for n,x in delta.items() if n!=axis}
            peak=max(others,key=others.get)
            pairs.append(dict(id=k,reference='A',changed=axis,target_cm=aim,actual_cm=delta[axis],
                             largest_other=peak,max_other_mm=10*others[peak],**delta))
    write(d/'measures_cm.csv',rows)
    write(d/'landmarks_cm.csv',details)
    write(d/'pairs.csv',pairs)
    write(d/'references.csv',anchors)
    print(len(rows),len(pairs),len(anchors))
if __name__=='__main__': audit(*map(Path,sys.argv[1:]))
