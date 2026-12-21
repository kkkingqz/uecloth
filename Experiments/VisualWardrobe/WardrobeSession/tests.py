"""Run from the project root with env.sh. Use only scratch copies for corruption tests."""
import tempfile
import unittest
from pathlib import Path
from wardrobe import cached,publish,sha,groups
from library import original,layers,parse,line,working,digest

class WardrobeTest(unittest.TestCase):
    def test_generations(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Path(tmp)
            self.assertIsNone(cached(store,''))
            versions=[]
            for i in (1,2):
                p=store/str(i)
                p.write_bytes(bytes([i]))
                versions.append(sha(p))
                publish(store,p,versions[-1])
            old,new=versions
            self.assertEqual(cached(store,old).read_bytes(),bytes([1]))
            self.assertEqual(cached(store,'').read_bytes(),bytes([2]))
            cached(store,new).write_bytes(b'damaged')
            self.assertIsNone(cached(store,''))
            self.assertIsNone(cached(store,new))
            self.assertIsNone(cached(store,'../'+old))
            self.assertEqual(sha(cached(store,old)),old)

    def test_catalog(self):
        self.assertEqual(len(groups),12)
        keys=set()
        for outer in ('W21','W44'):
            for body in 'BST':
                for kind,num in dict(skin=0,inner=1,base=1,top=2).items():
                    uid=f'{outer}_{body}_{kind}'
                    self.assertEqual(len(layers(uid)),num)
                    data=original(uid)
                    serialized=''.join(line([k,p,*v,*working(p)]) for k,(p,v) in data.items())
                    self.assertEqual(parse(uid,serialized),data)
                    keys.add(digest(uid,data))
                    with self.assertRaises(ValueError):
                        parse(uid,serialized+'extra')
        self.assertEqual(len(keys),24)
        self.assertEqual({k for k,v in groups.items() if v=='closed'},{'W44_B_top','W44_S_top'})

if __name__=='__main__':
    unittest.main()
