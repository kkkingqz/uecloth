"""Test failures only on private copies. No writes into the source bundle."""
import sys
import unittest
import tempfile
import shutil
import json
from pathlib import Path
import numpy as np
from package_io import Package,SETS,key,valid_body
from restore import reconstruct

folder=Path(sys.argv[1])

class Checks(unittest.TestCase):
    def test_pattern_package(self):
        from package_io import Writer
        with tempfile.TemporaryDirectory() as tmp:
            writer=Writer(Path(tmp))
            for name in ('body','fit_W13','item_W13','set_W13'):
                writer.add(name,dict(test=np.arange(3)))
            writer.finish({},'T',('W13',))
            p=Package(tmp)
            self.assertEqual(p.sets,('W13',))
            self.assertEqual(len(p.open('W13')[1]),1)
            with self.assertRaises(ValueError):
                p.open('W44')
            for key in ('../W13','W13_W09'):
                with self.assertRaises(ValueError):
                    writer.finish({},'T',(key,))

    def test_profile_keys(self):
        for name in ('../x', 'A/B', 'A B', 'A.', '', '2', None):
            self.assertFalse(valid_body(name))
        for name in ('New2', 'A_B', 'B'):
            self.assertTrue(valid_body(name))
        files=Package(folder).files
        for uid in SETS:
            self.assertNotEqual(key(files,uid,'New1'),key(files,uid,'New2'))

    def test_dependency_scope(self):
        files=Package(folder).files
        for label,targets in [('body',SETS),('fit_W09',('W09','W09_W21','W09_W44')),
                              ('item_W44',('W44','W09_W44')),('set_W09_W21',('W09_W21',))]:
            changed={**files,label:'different'}
            self.assertEqual({k for k in SETS if key(files,k)!=key(changed,k)},set(targets))
        self.assertEqual(len(set(key(files,k) for k in SETS)),len(SETS))

    def test_detach_and_reset(self):
        p=Package(folder)
        x,q=reconstruct(p,'W09_W21')
        before=x.copy(),q[0].copy(),q[1].copy()
        x[:]=0
        q[0][:]=q[1][:]=0
        for k in ('W21','W09','W44','W09_W44'):
            v,_=reconstruct(p,k)
            self.assertFalse(np.array_equal(v,before[0]))
        v,y=reconstruct(p,'W09_W21')
        for a,b in zip(before,[v,*y],strict=True):
            np.testing.assert_array_equal(a,b)
        with self.assertRaises(ValueError):
            p.open('W21_W44')

    def test_corruption_and_partial_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst=Path(tmp)
            for name in ('index.json','body.npz','item_W21.npz','fit_W21.npz','set_W21.npz'):
                shutil.copyfile(folder/name,dst/name)
            reconstruct(Package(dst),'W21')
            with self.assertRaises(FileNotFoundError):
                reconstruct(Package(dst),'W44')
            with (dst/'fit_W21.npz').open('ab') as fp:
                fp.write(b'wrong')
            with self.assertRaisesRegex(ValueError,'component'):
                Package(dst).open('W21')

    def test_invalid_recipe_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst=Path(tmp)
            data=json.loads((folder/'index.json').read_text())
            data['keys']['W09']=data['keys']['W21']
            (dst/'index.json').write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,'stale'):
                Package(dst).open('W09')

if __name__=='__main__':
    unittest.main(argv=[sys.argv[0]])
