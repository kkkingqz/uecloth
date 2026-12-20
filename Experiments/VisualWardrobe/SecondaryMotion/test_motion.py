"""Isolated checks for the inputs and measurement conventions of V02.3."""
import unittest
import numpy as np
from prepare import anchors
from measure import lag, reducer
from summary import energy, NAMES


class MotionTests(unittest.TestCase):
    def test_weighted_centroid_equivalence(self):
        rng=np.random.default_rng(437)
        ids=np.arange(27)
        rig=dict(weights=rng.random((27,3)),indices=rng.integers(0,7,(27,3)),labels=np.arange(7),
                 vertices_cm=rng.normal(size=(27,3)),mobility=rng.random(27))
        cache=dict(ids=ids,weights=rng.random((27,4)))
        coeff=anchors(rig,cache)
        m=rng.normal(size=(9,7,3,4))
        points=np.c_[rig['vertices_cm'],np.ones(27)]
        pred=np.einsum('tbjk,zbk->tzj',m,coeff)
        bones=m[:,rig['indices']]
        w=rig['weights']/rig['weights'].sum(1,keepdims=True)
        surface=np.einsum('tnbjk,nk,nb->tnj',bones,points,w)
        z=cache['weights']*rig['mobility'][:,None]
        expected=np.einsum('tnj,nz->tzj',surface,z/z.sum(0))
        np.testing.assert_allclose(pred,expected,atol=1.e-12)

    def test_lag(self):
        signal=np.zeros((31,3))
        signal[10:12,1]=[4,-4]
        for k in [-3,0,4]:
            shift,_,best=lag(signal,np.roll(signal,k,axis=0)*2.)
            self.assertEqual(shift,k)
            self.assertAlmostEqual(best,1.)
        self.assertEqual(lag(signal,signal*0),('','',''))

    def test_scale(self):
        activity=np.zeros((5,len(NAMES),1))
        activity[:,0,0]=4.
        activity[:,3,0]=1.
        error=activity.copy()
        d=dict(zones=['chest'],activity2=activity,error2=error)
        a,b,dot=energy(d,'chest',NAMES[3],(0,4))
        self.assertAlmostEqual(dot/b,2.)
        self.assertAlmostEqual(a+4*b-4*dot,0.)

    def test_overlapping_masks(self):
        rig=dict(zones=['fixed','arm.L','arm.R','back'],
                 region_weights=np.array([[0,.4,0,.6],[0,0,.8,.2],[0,0,0,1.]]))
        zones,weights=reducer(rig,np.arange(3))
        self.assertEqual(zones,['all','arm','back'])
        np.testing.assert_allclose(weights@np.array([2,6,1]),[3,4,1.5])


if __name__=='__main__':
    unittest.main()
