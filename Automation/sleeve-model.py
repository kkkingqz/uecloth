"""Resample Anny's left arm in the elbow frame. Distances are centimetres."""
import csv
import sys
from pathlib import Path
import numpy as np

src, out = map(Path, sys.argv[1:3])
series = sys.argv[3]
top = np.load(src / 'topology.npz')
body = np.load(src / 'base.npz')
labels = list(top['labels'])
joints = ['upperarm01.L', 'lowerarm01.L', 'lowerarm02.L', 'wrist.L']
shoulder, elbow, _, wrist = body['bone_heads_cm'][[labels.index(l) for l in joints]]
unit = lambda x: x / np.linalg.norm(x)
z, distal = unit(elbow-shoulder), unit(wrist-elbow)
y = unit(np.cross(z, distal))
basis = np.stack([np.cross(y, z), y, z])
angle = np.arccos(z @ distal)
verts = (body['vertices_cm'] - elbow) @ basis.T
fore = (top['weights'] * np.isin(top['indices'], [labels.index(l) for l in joints[1:]])).sum(1)
tri = top['faces'].astype(int)
tri = tri[(np.linalg.norm(verts, axis=1)[tri].min(axis=1) < 26)]
a, b, c = verts[tri].transpose(1, 0, 2)
e1, e2 = b-a, c-a
sides, half, spacing = 24, 14, 1.5
phase = np.arange(sides)*2*np.pi/sides
rows = np.arange(-half, half+1)*spacing
# Blend cross-section orientations near the elbow. The origins stay on the bones.
arm, weights, centers, normals = [], [], [], []
for h in rows:
    theta = angle*np.clip((h+7.5)/15, 0, 1)
    n = np.array([np.cos(theta), 0., -np.sin(theta)])
    center = np.array([max(0,h)*np.sin(angle), 0, min(0,h)+max(0,h)*np.cos(angle)])
    ray = np.outer(np.cos(phase),n) + np.outer(np.sin(phase),[0,1,0])
    # Moller-Trumbore intersections and barycentric interpolation of bone weights.
    p = np.cross(ray[:, None, :],e2)
    det = (e1*p).sum(-1)
    q = np.cross(center-a,e1)
    with np.errstate(divide='ignore',invalid='ignore'):
        u = ((center-a)*p).sum(-1)/det
        v = (q*ray[:,None,:]).sum(-1)/det
        t = (e2*q).sum(-1)/det
    t = np.where((u>=0)&(v>=0)&(u+v<=1)&(t>0), t, np.inf)
    i = np.arange(sides),t.argmin(1)
    assert np.all((t[i]>1) & (t[i]<9)), (h,t[i])
    w = np.stack([1-u[i]-v[i],u[i],v[i]],axis=1)
    weights.append((fore[tri[i[1]]]*w).sum(-1))
    arm.append(center+t[i][:,None]*ray)
    centers.append(center)
    normals.append(ray)
arm, weights, centers, normals = map(np.array, (arm,weights,centers,normals))
if series in ('curved','compare','flexion','limit','bend','repeat','finalists'):
    # Smooth skinning along the limb to avoid folding the animation target into
    # itself on the inside of the elbow. Keep both end rings on their bones.
    kernel = np.exp(-.5*((rows[:,None]-rows)/5.)**2)
    weights = (kernel / kernel.sum(1,keepdims=True)) @ weights
    weights[0], weights[-1] = 0., 1.
print('angle',np.degrees(angle),'gravity', -981*basis[:,2])
print('arm ring perimeters mm',np.round(10*np.linalg.norm(np.roll(arm,1,1)-arm,axis=2).sum(1)))
print('forearm weights',weights.mean(1).round(2))
cut = slice(4,-4)
surface = arm[cut]
radius = np.linalg.norm(surface-centers[cut,None,:],axis=2)
# Same mount on the upper arm for both patterns. Free hem on the forearm.
# Use a short tapered yoke and a circular, lightly tapered tube at rest.
for fit, sizes in [('close',(29,25)), ('loose',(41,37))]:
    r = np.linspace(*sizes,len(surface)) / (2*sides*np.sin(np.pi/sides))
    mount = surface[0]+normals[cut][0]*.52
    blend = np.maximum(0, 1-np.arange(len(r))/3)[:,None,None]
    flat = r[:,None,None]*normals[0] * (1-blend) + (mount-centers[cut][0])*blend
    flat[:,:,2] = rows[cut,None]
    if series in ('curved','compare','flexion','limit','bend','repeat','finalists'):
        flat = centers[cut,None,:] + r[:,None,None]*normals[cut]*(1-blend) + (mount-centers[cut][0])*blend
    start = centers[cut,None,:]+normals[cut]*np.maximum(radius+.72, r[:,None])[:,:,None]
    start[0] = mount
    rest = np.concatenate([arm,flat+[0,32,0]])
    placed = np.concatenate([arm,start])
    skin = np.concatenate([weights,np.zeros_like(radius)])
    limits = np.full_like(skin,80.)
    limits[:len(rows)] = 1.8
    limits[[0,len(rows)-1,len(rows)]]=0.
    with (out/(fit+'.bin')).open('wb') as f:
        np.array([sides,len(rows),len(surface)],'<i4').tofile(f)
        np.array([-981*basis[:,2]],'<f4').tofile(f)
        np.concatenate([rest,placed,skin[...,None],limits[...,None]],-1).astype('<f4').tofile(f)
    np.savez(out/(fit+'.npz'),rest=rest,placed=placed,weights=weights,basis=basis,angle=angle,elbow=elbow,
             centers=centers,normals=normals,upper_cm=np.linalg.norm(elbow-shoulder))

with (out/'trials.csv').open('w') as f:
    writer=csv.writer(f,lineterminator='\n')
    writer.writerow(['name','fit','stretch','bend','friction','iterations','substeps','peak_delta','contact','drive','mount','thickness','separate','untangle'])
    for fit in ['close','loose']:
        def trial(label,k=.85,bend=.45,friction=.45,it=5,sub=2,delta=55,contact=1,drive=.74,mount=0,thick=.10,separate=0,untangle=0):
            writer.writerow([fit+'-'+label,fit,k,bend,friction,it,sub,delta,contact,drive,mount,thick,separate,untangle])
        if series == 'range':
            for label,k in [('max',1.),('firm',.85),('flex',.55),('soft',.25)]:
                trial(label,k)
            trial('no-contact',contact=0)
            trial('stiff-bend',bend=.85)
            trial('soft-bend',bend=.12)
            trial('slippery',friction=.05)
            trial('grippy',friction=.85)
            trial('max-fine',k=1.,it=10,sub=4)
            trial('firm-fine',it=10,sub=4)
            trial('strong-drive',drive=.95)
        elif series == 'refine':
            for label, k in [('max',1.),('woven',.999),('dense',.99),('knit',.97),('elastic',.93),('stretch',.89)]:
                trial(label,k,it=10,sub=4)
            trial('control',1.,it=10,sub=4,contact=0)
            trial('smooth',1.,friction=.05,it=10,sub=4)
            trial('rough',1.,friction=.85,it=10,sub=4)
            trial('drape',1.,bend=.10,it=10,sub=4)
            trial('canvas',1.,bend=.97,it=10,sub=4)
            trial('drive',1.,drive=.95,it=10,sub=4)
            trial('fast',1.,it=5,sub=2)
            trial('substeps',1.,it=5,sub=4)
            trial('iterations',1.,it=10,sub=2)
        elif series == 'mount':
            for label, k in [('max',1.),('dense',.99),('knit',.97),('elastic',.93)]:
                trial(label,k,it=10,sub=4,mount=40)
            trial('drive',1.,drive=.95,it=10,sub=4,mount=40)
            trial('control',1.,it=10,sub=4,mount=40,contact=0)
        elif series == 'curved':
            for k in [1.,.98]:
                for thick in [.10,.20,.30]:
                    trial('k%03d-t%d'%(k*100, thick*100), k, bend=.82, it=6, sub=4, drive=.91, mount=40, thick=thick)
        elif series == 'compare':
            def test(label, k=1., bend=.82, friction=.45, it=6, sub=4, drive=.91, thick=.2, contact=1, delta=55):
                trial(label,k,bend,friction,it,sub,delta,contact,drive,40,thick,1)
            for label,k in [('max',1.),('dense',.995),('knit',.98),('elastic',.95),('soft',.90)]:
                test(label,k)
            test('thin',thick=.1)
            test('thick',thick=.3)
            test('control',contact=0)
            test('slippery',friction=.05)
            test('rough',friction=.85)
            test('canvas',bend=.97)
            test('drape',bend=.25)
            test('fast',it=5,sub=2)
            test('fine',it=10,sub=6)
            test('relaxed',drive=.74)
        elif series == 'flexion':
            for k in [1.,.995 if fit=='close' else .95]:
                for delta in [55,45,30]:
                    for untangle in [0,1]:
                        label='k%04d-%d-u%d'%(k*1000,round(np.degrees(angle))+delta,untangle)
                        trial(label,k,.82,.45,6,4,delta,1,.91,40,.20,1,untangle)
            trial('control',1.,.82,.45,6,4,55,0,.91,40,.20,1)
        elif series == 'limit':
            trial('high',1.,.82,.45,10,10,55,1,.91,40,.20,1)
            trial('high-drive74',1.,.82,.45,10,10,55,1,.74,40,.20,1)
            trial('baseline',1.,.82,.45,6,4,55,1,.91,40,.20,1)
        elif series == 'bend':
            for bend in [.94,.97,.99,1.]:
                trial('bend%03d'%(bend*100),.995 if fit=='close' else .95,bend,.45,6,4,55,1,.91,40,.20,1)
        elif series == 'repeat':
            for rep in range(3):
                for k in [1., .995 if fit=='close' else .95]:
                    trial('k%04d-run%d'%(k*1000,rep+1),k,.82,.45,6,4,55,1,.91,40,.20,1)
        elif series == 'finalists':
            for rep in range(3):
                for k in [1., .995 if fit=='close' else .95]:
                    label='k%04d-run%d'%(k*1000,rep+1)
                    trial(label,k,.97 if fit=='close' else 1.,.45,6,4,55,1,.91,40,.20,1)
            trial('control',1.,.82,.45,6,4,55,0,.91,40,.20,1)
        else:
            raise ValueError(series)
