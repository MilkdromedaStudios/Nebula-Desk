import tempfile, unittest
from pathlib import Path
from nebula.pet import Companion

class PetTests(unittest.TestCase):
    def test_progress(self):
        p=Companion()
        for _ in range(20): p.complete()
        self.assertEqual((p.level,p.stage,p.tasks,p.dust),(5,"Comet",20,70))
        self.assertEqual(p.progress,0)
    def test_care_never_gates(self):
        p=Companion(dust=1)
        self.assertIn("stardust",p.care("feed")); self.assertEqual(p.dust,0)
        self.assertIn("free",p.care("feed")); self.assertEqual(p.dust,0)
        p.care("pet"); p.care("play")
        self.assertEqual((p.pats,p.snacks,p.games,p.xp),(1,2,1,0))
    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"companion.json"; p=Companion(name="Orbit"); p.complete(); p.save(f)
            self.assertEqual(Companion.load(f),p)
            f.write_text('{"xp":-5,"dust":"oops","name":12}')
            q=Companion.load(f); self.assertEqual((q.xp,q.dust,q.name),(0,10,"Nebula"))
            f.write_text("not json"); self.assertEqual(Companion.load(f),Companion())
    def test_stage_colors(self):
        self.assertNotEqual(Companion().palette,Companion(xp=700).palette)
