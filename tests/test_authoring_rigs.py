import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from authoring.actors import knight, portrait
from authoring.hierarchy import hierarchy
from authoring.inspect_pose import View, inspect
from authoring.model import Runtime
from authoring.project import Project, SetGrid
from authoring.rigs import button, chain, inputs, requirements
from authoring.sheets import cell, direction, sheet


@unittest.skipUnless(os.getenv("MORPH2D_LIBRARY") and os.getenv("MORPH2D_PLAYER"),
                     "Use CTest with the authoring build")
class Rigs(unittest.TestCase):
    def setUp(self):
        self.rt = Runtime(Path(os.environ["MORPH2D_LIBRARY"]))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def replay(self, model, args):
        asset, pixels = self.out/"rig.m2d", self.out/"frame.rgba"
        self.rt.export(model, asset)
        cli = [os.environ["MORPH2D_PLAYER"], asset]
        for k, v in args.items():
            cli.extend([k, str(v)])
        meta = json.loads(subprocess.check_output([*cli, pixels]))
        self.assertEqual(self.rt.preview_many(model.encode(), args), (meta, pixels.read_bytes()))
        return meta

    def test_recipes(self):
        times = [i/60 for i in range(61)]
        keys = [(0,0),(.25,1),(.75,-1),(1,0)]
        for role in ("tail", "tentacle"):
            model = chain(role)
            tracks = [self.rt.track(model, axis, keys, times, rate, True)
                      for axis, rate in zip(("root", "mid", "tip"), (0,20,10))]
            peaks = [t.index(max(t)) for t in tracks]
            self.assertTrue(peaks[0] < peaks[1] < peaks[2])
            values = dict(zip(("root","mid","tip"), [t[20] for t in tracks]))
            info = self.replay(model, values)
            vertices = info["parts"][0]["vertices"]
            self.assertAlmostEqual((vertices[0][0]+vertices[2][0])/2,16)
            self.assertAlmostEqual((vertices[0][1]+vertices[2][1])/2,48)
        ui = button("submit")
        self.assertEqual(requirements(ui, {"pad":"submit"}, ["pad","label"]), {"pad":True,"label":False})
        sizes = []
        for v in (0,1,0):
            xy = self.replay(ui, {"press":v})["parts"][0]["vertices"]
            self.assertEqual([sum(z)/4 for z in zip(*xy)], [48,48])
            sizes.append(xy[1][0]-xy[0][0])
        self.assertGreater(sizes[0],sizes[1])
        self.assertEqual(sizes[0],sizes[2])

    def test_wind_revision(self):
        model = hierarchy()
        project = Project.create(self.out/"flag.m2project",self.rt,model)
        changed = project.commit(1,[SetGrid("wave",1,i,(0,20)) for i in (4,9)])
        self.assertNotEqual(project.preview(2,1),self.rt.preview(model.encode(),"bend",1))
        self.replay(project.candidate(changed),{"bend":1})
        restored = project.restore(changed,1)
        self.assertEqual(project.preview(restored,1),self.rt.preview(model.encode(),"bend",1))

    def test_speaker(self):
        m = portrait()
        frames = [self.replay(m, inputs(self.rt, i/8, dialogue=True)) for i in range(17)]
        self.assertEqual(frames[0],frames[-1])
        self.assertEqual(frames[4]["parameters"]["blink"],1)
        self.assertEqual(frames[15]["parameters"]["mouth"],0)
        self.assertEqual(frames[8]["parameters"]["smile"],1)
        self.assertEqual(len(frames[4]["parts"]),5)

    def test_directions(self):
        m = knight()
        data = m.encode()
        angles = self.rt.track(m, "heading", [(0,359), (1,1)], [0,.5,1])
        self.assertEqual(angles,[359,0,1])
        self.assertEqual(direction(17),17)
        self.assertEqual(direction(17,32),22.5)
        self.assertEqual(direction(-11.25,32),348.75)
        for count in (8,16,32,64):
            self.assertEqual(sheet(self.rt,m,self.out,count)["cells"],8*count)
        for row in range(32):
            for col in range(8):
                a,_ = cell(self.rt,data,row,32,col,True)
                b,_ = cell(self.rt,data,row,32,col,False)
                self.assertEqual(a["feet"],b["feet"])
                if row==28:
                    self.assertEqual((a["angle"],a["aim"]),(45,90))
                for item,front in (("sword",a["aim"]<90 or a["aim"]>=270),
                                   ("shield",a["aim"]<180)):
                    order = a["order"]
                    self.assertEqual(order.index(item)>order.index("torso"),front)
        for sign in (1,-1):
            views = []
            for i in range(361):
                a = (sign*i)%360
                # The far wrist and its equipment may pass behind the torso.
                hidden = tuple(name for name,back in (("sword",90<=a<270),("shield",a>=180)) if back)
                views.append(View(inputs(self.rt,.25,a),.25,visible=("sword","shield"),hidden=hidden))
            frames = inspect(self.rt,m,views,jump=1)
            self.assertFalse([d for f in frames for d in f.issues][:3])
            self.assertEqual(frames[0].rgba,frames[-1].rgba)
        for angle in (11.25,17,22.5,33.75,45):
            args = inputs(self.rt,.25,angle,angle+120,1)
            info = self.replay(m,args)
            self.assertEqual(info["parameters"]["aim"],angle+60)
            gold, _ = self.rt.preview_many(data,dict(args,armor=1))
            self.assertEqual([p["vertices"] for p in info["parts"]],[p["vertices"] for p in gold["parts"]])
