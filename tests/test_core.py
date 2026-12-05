import unittest,json,struct
from nebula.core import *
class CoreTests(unittest.TestCase):
    def test_model_text(self): self.assertEqual(choose_model([TEXT[0],VISION],False),TEXT[0])
    def test_model_vision(self): self.assertEqual(choose_model([TEXT[0],VISION],True),VISION)
    def test_no_vision_model(self): self.assertIsNone(choose_model([TEXT[0]],True))
    def test_plan(self):
        p=parse_plan('{"steps":[{"text":"Look","x":500,"y":250}]}',vision=True)
        self.assertEqual(p.steps[0].point,(.5,.25))
    def test_no_screen(self): self.assertIsNone(parse_plan('{"steps":[{"text":"Look","x":500,"y":250}]}').steps[0].point)
    def test_ocr_priority(self):
        p=parse_plan('{"steps":[{"text":"Look","target_id":1,"x":999,"y":999}]}',[dict(id=1,x=200,y=300)],True)
        self.assertEqual(p.steps[0].point,(.2,.3))
    def test_invalid_coordinates(self):
        for x in [True,-1,1001,float("nan"),None,"4"]:
            with self.assertRaises(ValueError): normalized(x)
    def test_empty(self):
        with self.assertRaises(ValueError): parse_plan('{"steps":[]}')
    def test_screen_edges(self):
        self.assertEqual(screen_point((1,1),(-1920,0,1920,1080)),(-1,1079))
    def test_duration(self): self.assertEqual((duration(0,850),duration(100000,850)),(240,2400))
    def test_taskbar(self): self.assertTrue(valid_search((100,1040,350,1080),(0,1040,1920,1080)))
    def test_bad_taskbar(self):
        self.assertFalse(valid_search((100,100,350,140),(0,1040,1920,1080)))
        self.assertFalse(valid_search((0,1040,1920,1080),(0,1040,1920,1080)))
    def test_ani_invalid(self):
        with self.assertRaises(ValueError): ani_frames(b"invalid")
    def test_ani_sequence(self):
        def chunk(tag,p): return struct.pack("<4sI",tag,len(p))+p+(b"\0" if len(p)%2 else b"")
        body=b"ACON"+chunk(b"anih",struct.pack("<9I",36,2,2,0,0,0,0,6,1))+chunk(b"seq ",struct.pack("<2I",1,0))+chunk(b"LIST",b"fram"+chunk(b"icon",b"one")+chunk(b"icon",b"two"))
        self.assertEqual(ani_frames(b"RIFF"+struct.pack("<I",len(body))+body),[(b"two",100),(b"one",100)])
    def test_fractional_dpi_cover(self):
        self.assertEqual(logical_cover((101,1001,351,1041),(0,0),1.25),(80,800,201,33))
    def test_search_modes(self):
        self.assertEqual(search_mode(48),"compact")
        self.assertEqual(search_mode(250),"inline")
if __name__=="__main__": unittest.main()
