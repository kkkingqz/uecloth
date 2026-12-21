"""Run inside env.sh, independent of Houdini, Chaos and rendering."""
import unittest
from library import (original, values, working, fabrics, np, textures, item, patterns, digest,
                     parse, groups, arrays, panels, line, per_vertex)
from recipes import changed

class FabricTest(unittest.TestCase):
    def test_available(self):
        self.assertEqual(len(textures),25)
        self.assertEqual(set(fabrics),{t['fabric'] for t in textures})
        for t in textures:
            self.assertEqual(t['color_mask_scale'],2)
            self.assertEqual(t['ue_tiling_per_m']*t['repeat_mm'][0],1000)
            p=t['fabric']
            for uid in groups:
                rows=original(uid)
                spec=''.join(line([key,p,*values(p),*working(p)]) for key in rows)
                loaded=parse(uid,spec)
                self.assertTrue(all(v==(p,values(p)) for v in loaded.values()))

    def test_one_waist(self):
        g,_=item(patterns,'W44')
        e,work,limit=arrays('W44',changed('W44_B_top'),g)
        band=panels(g)=='waistband'
        self.assertTrue(np.all(e[band,4]==460))
        self.assertTrue(np.all(e[~band,4]==220))
        self.assertTrue(np.isinf(limit[~band]).all())
        self.assertTrue(np.allclose(limit[band,1],1.42))
        self.assertTrue(np.allclose(work,g['work_ratio']))
        field=per_vertex(g,e[:,4])
        self.assertTrue(np.any((field>221)&(field<459)))
        self.assertEqual(round(field.min()),220)
        self.assertEqual(round(field.max()),460)

    def test_pressure_and_cache(self):
        g,_=item(patterns,'W21')
        rows=changed('W21_B_base')
        v,work,limit=arrays('W21',rows,g)
        front=panels(g)=='front'
        self.assertTrue(np.allclose(work[front,0],1.15))
        self.assertTrue(np.allclose(limit[front,0],1.18))
        self.assertTrue(np.allclose(work[~front,0],1.25))
        self.assertTrue(np.allclose(v[~front,8],1.))
        self.assertNotEqual(digest('W21_B_base',rows),digest('W21_B_top',rows))
        uid='W21_B_top'
        a=original(uid)
        for name in a:
            for index in range(12):
                b=original(uid)
                b[name][1][index]+=.01
                self.assertNotEqual(digest(a),digest(b))

    def test_reject(self):
        uid='W44_T_base'
        text=''.join(line([k,p,*v,*working(p)]) for k,(p,v) in original(uid).items())
        for bad in ['nan','inf','-2','50000','']:
            with self.assertRaises(ValueError):
                parse(uid,text.replace('150.0',bad,1))
        for bad in [text+'\n',text.replace('rib','unknown'),text.replace('front','back')]:
            with self.assertRaises(ValueError):
                parse(uid,bad)

if __name__=='__main__':
    unittest.main()
