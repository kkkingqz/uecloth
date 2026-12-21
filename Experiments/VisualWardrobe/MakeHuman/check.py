"""Проверки совместимости именно комплекта B/S/T, включая обратное чтение UE."""
from pathlib import Path
import json
import sys
import numpy as np

lab=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(lab/'Reserve'),str(lab)]
from motion import read_body_mesh,compose,CLIPS,table
from MotionHistory.prepare import unpack
from TissueLab.layout import layout
from MotionStream.stream import slices


def validate(src,root):
    template=json.loads((src/'export/profiles.json').read_text())
    profiles=json.loads((root/'body/export/profiles.json').read_text())
    assert profiles=={b:template[b] for b in 'SBT'}
    names=(root/'Editor/bones.txt').read_text().splitlines()
    joints = len(names)
    version, slots = layout(names)
    assert version in (2402,2403)
    assert names[100:104] == ['neck01','neck02','neck03','head']
    if version == 2403:
        assert names[-1] == 'head' and not set(('eye.L','eye.R','jaw')).intersection(names)
    track=root/'gait/parts'
    rows=[]
    for b in 'BST':
        old=src/b
        body=root/'body'/b
        assert (body/'profile.json').read_bytes()==(old/'profile.json').read_bytes()
        np.testing.assert_array_equal(np.load(body/'neutral.npz')['vertices_cm'],np.load(old/'neutral.npz')['vertices_cm'])
        dense=np.load(body/'dense.npz')
        for field in ['vertices_cm','faces','uv','uv_faces']:
            np.testing.assert_array_equal(dense[field],np.load(old/'dense.npz')[field])
        bind=np.load(body/'bind_cm.npz')
        assert list(bind['labels'])==names
        for side in 'LR':
            assert names[bind['parents'][names.index('breast.'+side)]]=='spine02'
        rig=np.load(root/'rigs'/b/'rig.npz')
        for file in [body/'topology.npz', root/'reserve'/b/'Reserve.npz',
                     root/'reserve'/b/'joints.npz',track/(b+'.rig.npz')]:
            np.testing.assert_array_equal(np.load(file)['labels'],names)
        np.testing.assert_array_equal(rig['labels'],names)
        for field in ['weights','indices']:
            np.testing.assert_array_equal(rig[field],dense[field])
        for prefix in ['rigs','roll']:
            transforms=np.load(root/prefix/b/'targets.npz')['m']
            assert transforms.shape[1:]==(joints,3,4) and np.isfinite(transforms).all()
        assert np.load(root/'rigs'/b/'coeff.npy').shape==(16,joints,4)
        count=0
        for clip in CLIPS:
            baked=np.load(body/(clip+'.npz'))
            orig=np.load(old/(clip+'.npz'))
            for k in ('seconds','envelope','peak'):
                np.testing.assert_array_equal(baked[k],orig[k])
            count+=len(baked['seconds'])
            assert baked['transform_cm'].shape==(len(baked['seconds']),joints,3,4)
        for folder in (root/'pack',track):
            assert np.fromfile(folder/(b+'.bin'),'<i4',1)[0]==version
        _,_,clips=unpack(root/'pack',b)
        _,_,gait=unpack(track,b)
        assert len(clips)==16 and len(gait)==30
        assert all(x.shape[1:]==(joints,3,4) and np.isfinite(x).all() for x in [*clips.values(),*gait.values()])
        for key,span,_ in slices(root/'gait'):
            assert len(gait[key])==span.stop-span.start
        positions,local,weights,_=read_body_mesh(root/'Editor',b)
        world,_=compose(local,bind['parents'])
        np.testing.assert_allclose(positions,dense['vertices_cm'],atol=1.e-5,rtol=0)
        influence=weights['weights']
        ids=weights['indices']
        np.testing.assert_allclose(influence.sum(1),1.)
        assert ids.shape[1]==slots
        assert ids.max()<joints and ids.min()>=0
        coverage=[int(np.sum((ids==names.index('breast.'+s)) & (influence>0))) for s in 'LR']
        assert min(coverage)>0
        hdr=np.fromfile(root/'idle'/('Idle_'+b+'.bin'),'<i4',5)
        assert tuple(hdr[:3])==(0x314c4449,2719,joints)
        assert [names[k] for k in hdr[3:]]==['neck01','neck02']
        peak=np.max(np.linalg.norm(world[:,:3,3]-bind['heads'],axis=1))*10
        rows.append(dict(body=b,ue_bones=len(names),ue_slots=ids.shape[1],ue_breast_l=coverage[0],
                         ue_breast_r=coverage[1],ue_bind_error_mm=peak,source_frames=count,
                         tissue_clips=len(clips),stream_frames=sum(map(len,gait.values()))))
    table(root/'readback.csv',rows)


if __name__=='__main__':
    validate(*map(Path,sys.argv[1:]))
