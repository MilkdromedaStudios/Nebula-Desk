import os, unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QImage,QPainter
from PySide6.QtWidgets import QApplication
from nebula.pet_ui import paint_pet,PetHome
from nebula.pet import Companion

class PetUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
    def test_expressions_render_differently(self):
        def render(mood):
            image=QImage(60,60,QImage.Format.Format_ARGB32); image.fill(Qt.GlobalColor.transparent)
            p=QPainter(image); paint_pet(p,QRectF(0,0,60,60),mood); p.end()
            return bytes(image.constBits())
        self.assertNotEqual(render("sleep"),render("curious"))
        self.assertNotEqual(render("happy"),render("thinking"))
    def test_home_care(self):
        class Fake:
            pet=Companion(); cfg={"pet_mode":True}
            def save_pet(self): pass
            def pet_care(self,k): return self.pet.care(k)
            def set_pet_mode(self,v): self.cfg["pet_mode"]=v
        f=Fake(); d=PetHome(f)
        d.interact("feed"); self.assertEqual(f.pet.snacks,1)
        d.name.setText("Orbit"); d.rename(); self.assertEqual(f.pet.name,"Orbit")
        d.toggle_mode(); self.assertFalse(f.cfg["pet_mode"]); d.close()
