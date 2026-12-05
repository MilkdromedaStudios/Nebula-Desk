"""Dark, translucent Qt surfaces; no private Windows compositor APIs."""
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QColor,QPainter,QPen,QLinearGradient,QPalette,QFont
from PySide6.QtWidgets import QDialog,QWidget,QHBoxLayout,QVBoxLayout,QLabel,QPushButton,QMessageBox

STYLE="""
QWidget { color:#edf0fa; font-family:'Segoe UI Variable','Segoe UI'; font-size:13px; }
QLabel { background:transparent; color:#edf0fa; }
QLineEdit,QPlainTextEdit,QSpinBox,QComboBox {
 background:rgba(10,13,22,180); border:1px solid #414858;
 border-radius:10px; padding:8px 10px; selection-background-color:#6555b8;
}
QLineEdit:focus,QPlainTextEdit:focus,QSpinBox:focus,QComboBox:focus { border-color:#aa9af5; }
QPushButton {
 background:rgba(74,80,105,110); border:1px solid #4c5266;
 border-radius:10px; padding:8px 14px; min-height:18px;
}
QPushButton:hover {background:#41445d;border-color:#8782ae;}
QPushButton:pressed {background:#292b42;}
QPushButton:disabled {color:#858a9e;}
QPushButton#primary {background:#b4a6f7;color:#171429;border:1px solid #d0c6ff;font-weight:600;}
QPushButton#primary:hover {background:#d0c6ff;}
QPushButton#close {background:transparent;border:none;padding:3px;min-height:24px;font-size:18px;color:#b4b9cd;}
QPushButton#close:hover {background:#49313f;color:white;}
QCheckBox {spacing:8px;}
QCheckBox::indicator {width:17px;height:17px;border:1px solid #737990;border-radius:5px;background:#1b1e2c;}
QCheckBox::indicator:checked {background:#b4a6f7;border:2px solid #ede8ff;}
QComboBox QAbstractItemView {background:#202330;color:#edf0fa;selection-background-color:#484265;border:1px solid #54596e;padding:5px;}
QMenu {background:rgba(23,26,37,246);border:1px solid #555b70;padding:7px;border-radius:12px;}
QMenu::item {padding:8px 26px 8px 12px;border-radius:7px;}
QMenu::item:selected {background:#41435c;}
QMenu::separator {height:1px;background:#414658;margin:5px 6px;}
QToolTip {background:#242735;color:#edf0fa;border:1px solid #53576a;padding:6px;}
QMessageBox,QFileDialog {background:#191c28;}
QScrollBar:vertical {background:transparent;width:9px;margin:2px;}
QScrollBar::handle:vertical {background:#555b70;border-radius:4px;min-height:24px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
"""

def install_theme(app):
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI",10))
    p=QPalette()
    for role,color in {
        QPalette.ColorRole.Window:"#191c28",QPalette.ColorRole.WindowText:"#edf0fa",
        QPalette.ColorRole.Base:"#121520",QPalette.ColorRole.AlternateBase:"#252938",
        QPalette.ColorRole.Text:"#edf0fa",QPalette.ColorRole.Button:"#303447",
        QPalette.ColorRole.ButtonText:"#edf0fa",QPalette.ColorRole.Highlight:"#7868c5",
        QPalette.ColorRole.HighlightedText:"#ffffff",QPalette.ColorRole.PlaceholderText:"#9ca3b8",
        QPalette.ColorRole.ToolTipBase:"#242735",QPalette.ColorRole.ToolTipText:"#edf0fa"
    }.items(): p.setColor(role,QColor(color))
    app.setPalette(p); app.setStyleSheet(STYLE)

def draw_glass(p,rect,radius=18,opaque=False):
    """A real alpha-tinted gradient, not a claim of live acrylic blur."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r=QRectF(rect).adjusted(.5,.5,-.5,-.5)
    g=QLinearGradient(r.topLeft(),r.bottomRight())
    g.setColorAt(0,QColor(38,42,56,255 if opaque else 236))
    g.setColorAt(.48,QColor(22,25,37,255 if opaque else 229))
    g.setColorAt(1,QColor(15,17,27,255 if opaque else 239))
    p.setBrush(g); p.setPen(QPen(QColor(140,147,178,125),1))
    p.drawRoundedRect(r,radius,radius)

class TitleLabel(QLabel):
    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            w=self.window().windowHandle()
            if w: w.startSystemMove()
            event.accept()
        else: super().mousePressEvent(event)

class GlassDialog(QDialog):
    def __init__(self,title,subtitle=""):
        super().__init__(None,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("Nebula Desk · "+title)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(STYLE)
        self.body=QVBoxLayout(self); self.body.setContentsMargins(24,20,24,22); self.body.setSpacing(14)
        row=QHBoxLayout(); row.setSpacing(8)
        heading=TitleLabel("✦  "+title)
        heading.setStyleSheet("font-size:21px;font-weight:600;color:#e4dcff;")
        row.addWidget(heading,1)
        close=QPushButton("×"); close.setObjectName("close"); close.setFixedSize(30,30); close.setAccessibleName("Close"); close.clicked.connect(self.reject)
        row.addWidget(close); self.body.addLayout(row)
        if subtitle:
            sub=QLabel(subtitle); sub.setWordWrap(True); sub.setStyleSheet("color:#adb4c9;"); self.body.addWidget(sub)
    def paintEvent(self,event):
        p=QPainter(self); draw_glass(p,self.rect(),20); p.end()

def question(title,message):
    d=GlassDialog(title,message); d.setMinimumWidth(360)
    row=QHBoxLayout(); row.addStretch()
    cancel=QPushButton("Cancel"); cancel.clicked.connect(d.reject)
    ok=QPushButton("Enable"); ok.setObjectName("primary"); ok.clicked.connect(d.accept)
    row.addWidget(cancel); row.addWidget(ok); d.body.addLayout(row)
    return d.exec()==QDialog.DialogCode.Accepted

def warning(title,message):
    d=GlassDialog(title,message); d.setMinimumWidth(360)
    ok=QPushButton("OK"); ok.setObjectName("primary"); ok.clicked.connect(d.accept); d.body.addWidget(ok)
    d.exec()
