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

class TaskbarTests(unittest.TestCase):
    def test_follow_autohide_slide(self):
        # search box discovered while taskbar visible; taskbar slides down 46px
        self.assertEqual(shift_rect((100,1040,350,1080),(0,1032),(0,1078)),(100,1086,350,1126))
    def test_visible_fraction(self):
        mon=(0,0,1920,1080)
        self.assertEqual(visible_fraction((100,1040,350,1080),mon),1.0)
        self.assertEqual(visible_fraction((100,1078,350,1118),mon),.05)
        self.assertEqual(visible_fraction((100,1090,350,1130),mon),0.0)
    def test_physical_point_scaled_monitor(self):
        self.assertEqual(physical_point((.5,.5),(1920,0,1536,864),1.25),(1920+960,540))

class ActionTests(unittest.TestCase):
    def test_explicit_requests_act(self):
        for p in ["click the save button","Type hello world into notepad","can you click Save for me?","open notepad and type hi","press ctrl+s",
                  "turn on word wrap in notepad","enable dark mode","switch to the Format tab","save this file","zoom in"]:
            self.assertTrue(wants_action(p),p)
    def test_questions_only_point(self):
        for p in ["where do I click to save?","how do I type an em dash","what is this window?","explain this error","how to open task manager",
                  "how do I turn on word wrap?","what does disable do here?","is dark mode enabled?"]:
            self.assertFalse(wants_action(p),p)
    def test_actions_parsed_and_gated(self):
        raw='{"steps":[{"text":"Save","x":500,"y":250,"action":"click"},{"text":"Name","action":"type","value":"report"},{"text":"Run","action":"key","value":"win+r"}]}'
        p=parse_plan(raw,vision=True)
        self.assertEqual(p.steps[0].action,Action("click"))
        self.assertEqual(p.steps[1].action,Action("type","report"))
        self.assertIsNone(p.steps[2].action)          # Windows key refused
        self.assertTrue(all(s.action is None for s in allowed_actions(p,False).steps))
    def test_click_needs_screen_point(self):
        p=parse_plan('{"steps":[{"text":"Save","x":500,"y":250,"action":"click"}]}',vision=False)
        self.assertIsNone(p.steps[0].action)
    def test_action_cap(self):
        raw='{"steps":['+",".join('{"text":"t%d","action":"type","value":"x"}'%i for i in range(6))+']}'
        p=parse_plan(raw)
        self.assertEqual(sum(1 for s in allowed_actions(p,True).steps if s.action),MAX_ACTIONS)
    def test_keys(self):
        self.assertEqual(parse_keys("ctrl+s"),[0x11,ord("S")])
        self.assertEqual(parse_keys("Enter"),[0x0D])
        for bad in ["win+r","ctrl","rm -rf","",None]:
            with self.assertRaises(ValueError): parse_keys(bad)

class SearchTests(unittest.TestCase):
    APPS=[("Notepad","np"),("Notion","no"),("Microsoft Edge","edge"),("Visual Studio Code","code")]
    def kinds(self,q): return [(r.kind,r.title) for r in search_results(q,self.APPS)]
    def test_app_first(self): self.assertEqual(self.kinds("notep")[0],("app","Notepad"))
    def test_initials(self): self.assertEqual(self.kinds("vsc")[0],("app","Visual Studio Code"))
    def test_open_launches(self): self.assertEqual(self.kinds("open edge")[0],("app","Microsoft Edge"))
    def test_question_asks_ai(self): self.assertEqual(self.kinds("how do I change my wallpaper?")[0][0],"ask")
    def test_question_suggests_setting(self): self.assertIn(("setting","Background"),self.kinds("how do I change my wallpaper?"))
    def test_setting(self): self.assertEqual(self.kinds("bluetooth")[0],("setting","Bluetooth & devices"))
    def test_calc(self):
        self.assertEqual(calc("12*(3+4)/2"),"42"); self.assertEqual(calc("2^10"),"1,024"); self.assertEqual(calc("7 x 6"),"42")
        for bad in ["notepad","9**9**9","__import__('os')","1/0","12"]: self.assertIsNone(calc(bad),bad)
        self.assertEqual(self.kinds("1+1")[0],("calc","= 2"))
    def test_unknown_word_offers_ask(self): self.assertEqual(self.kinds("zzqx")[0][0],"ask")
    def test_empty(self): self.assertEqual(search_results("  ",self.APPS),[])

class MotionTests(unittest.TestCase):
    def test_easing_ends(self):
        for f in (ease_in_out,ease_out_back,ease_in):
            self.assertAlmostEqual(f(0),0,places=6); self.assertAlmostEqual(f(1),1,places=6)
        self.assertGreater(max(ease_out_back(i/50) for i in range(51)),1.0)   # overshoot
    def test_arc_bulges_up(self):
        for a,b in [((0,500),(800,500)),((800,500),(0,500)),((100,900),(600,200))]:
            c=arc_control(a,b); mid=bezier(a,c,b,.5)
            self.assertLess(mid[1],(a[1]+b[1])/2)
    def test_bezier_endpoints(self):
        self.assertEqual(bezier((0,0),(5,-9),(10,0),0),(0,0)); self.assertEqual(bezier((0,0),(5,-9),(10,0),1),(10,0))

class WaitTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_wait("12"),12); self.assertAlmostEqual(parse_wait("2m59.5s"),179.5)
        self.assertEqual(parse_wait("1h2m"),3720); self.assertAlmostEqual(parse_wait("250ms"),.25)
        for bad in [None,"soon","5 apples"]: self.assertIsNone(parse_wait(bad))
    def test_format(self):
        self.assertEqual(fmt_wait(7.2),"8s"); self.assertEqual(fmt_wait(179.5),"3 min"); self.assertEqual(fmt_wait(3720),"1 h 2 min")
        self.assertEqual(fmt_wait(42+1e-9),"42s"); self.assertEqual(fmt_wait(42.01),"43s")   # float noise from monotonic()

class UpdateTests(unittest.TestCase):
    def rel(self,tag,draft=False,assets=True):
        a=[{"name":"NebulaDesk-Setup-x64.exe","browser_download_url":f"https://github.com/x/releases/download/{tag}/NebulaDesk-Setup-x64.exe"},
           {"name":"SHA256SUMS.txt","browser_download_url":f"https://github.com/x/releases/download/{tag}/SHA256SUMS.txt"}] if assets else []
        return {"tag_name":tag,"draft":draft,"prerelease":True,"assets":a,"html_url":"https://github.com/x/releases/tag/"+tag}
    def test_newest_newer(self):
        u=pick_update([self.rel("v0.4.0"),self.rel("v0.5.1"),self.rel("v0.5.0")],"0.4.0")
        self.assertEqual(u.version,"0.5.1"); self.assertTrue(u.installer.endswith("v0.5.1/NebulaDesk-Setup-x64.exe"))
    def test_none_when_current(self): self.assertIsNone(pick_update([self.rel("v0.4.0"),self.rel("v0.3.0")],"0.4.0"))
    def test_skips_drafts_and_missing_assets(self):
        self.assertIsNone(pick_update([self.rel("v0.9.0",draft=True),self.rel("v0.8.0",assets=False)],"0.4.0"))
    def test_skipped_version(self): self.assertIsNone(pick_update([self.rel("v0.5.0")],"0.4.0",skipped="v0.5.0"))
    def test_rejects_foreign_urls(self):
        r=self.rel("v0.5.0"); r["assets"][0]["browser_download_url"]="https://evil.example/setup.exe"
        self.assertIsNone(pick_update([r],"0.4.0"))
    def test_checksum(self):
        h="a"*64
        self.assertEqual(checksum_for(f"{h}  NebulaDesk-Setup-x64.exe\n{'b'*64}  other.zip","NebulaDesk-Setup-x64.exe"),h)
        self.assertIsNone(checksum_for("nope","NebulaDesk-Setup-x64.exe"))
    def test_pill_is_slim_and_off_the_edge(self):
        for h in (40,48,60,72): self.assertLessEqual(pill_height(h),min(34,h-8))
        self.assertEqual(pill_height(48),33); self.assertEqual(pill_height(24),22)
    def test_full_screen_overlay(self):
        mon=(0,0,1920,1080)
        self.assertTrue(covers((0,0,1920,1080),mon)); self.assertTrue(covers((-1,-1,3840,1080),mon))
        self.assertFalse(covers((0,0,1920,1032),mon)); self.assertFalse(covers(None,mon))
    def test_versions(self): self.assertGreater(parse_version("v0.10.0"),parse_version("0.9.9")); self.assertIsNone(parse_version("latest"))

if __name__=="__main__": unittest.main()
