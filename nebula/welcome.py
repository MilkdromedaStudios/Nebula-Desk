"""'Meet Nebula': what Nebula can do, in bullet points by category. The tour
opens it and points at each card; afterwards it stays as a handy summary
with a few things to try."""
from PySide6.QtCore import Qt, Signal, QRect, QRectF, QPoint, QPointF, QSize, QSizeF
from PySide6.QtGui import QGuiApplication, QCursor
from PySide6.QtWidgets import (QWidget, QLabel, QPushButton, QHBoxLayout, QVBoxLayout, QGridLayout, QFrame,
                               QScrollArea, QLayout)
from .glass import GlassDialog, STYLE, ACCENT, MUTED, TEXT, SHADOW

WIDTH = 780   # logical px, without the shadow margin

SECTIONS = (
    ("see", "◎", "Sees and shows", (
        "Finds what you name and circles it: “circle the play button”",
        "Points the way, with arrows, boxes and highlights",
        "Looks at your screen only when a request needs it (Screen vision)")),
    ("guide", "➔", "Walks you through it", (
        "“Walk me through turning on dark mode”",
        "One step at a time, and waits while you do each one",
        "Notices when a step didn't work and helps you back on track")),
    ("act", "☛", "Does things for you", (
        "“Click Save”, “open Spotify”",
        "Keeps going until it's done; Esc stops it",
        "Never sends, buys or deletes anything unless you asked")),
    ("voice", "♪", "Talk and dictate", (
        "Hold Ctrl+Alt+V to talk to Nebula",
        "Hold Ctrl+Alt+D to dictate into any app",
        "Reads replies aloud with a natural voice")),
    ("remember", "✎", "Remembers and reminds", (
        "“Remember I prefer metric units”",
        "“Remind me to stretch in 20 minutes”",
        "Notes, email drafts, calendar events and Notion pages")),
    ("agents", "⚙", "Background agents", (
        "“agent: research quiet dishwashers”",
        "Works on its own while you keep going, then reports back",
        "Routines run agents on a schedule: “every weekday at 9…”",
        "The hub shows their progress")),
    ("web", "◍", "Looks things up", (
        "Searches the web for current answers",
        "Reads pages and lists its sources",
        "Reads your app's buttons and menus to find its way")),
    ("you", "♥", "Yours to shape", (
        "Follows your cursor, or waits in the search bar",
        "“Stop following me”, “be brief”, “open voice settings”",
        "A pet to name, feed and play with")),
)
EXAMPLES = ("What can you do?", "Circle the Start button", "Walk me through changing my wallpaper",
            "Remind me to stretch in 20 minutes", "agent: find three great sci-fi books")

WELCOME_STYLE = STYLE + f"""
QFrame#wcard {{ background:rgba(255,255,255,9); border:1px solid rgba(255,255,255,16); border-radius:10px; }}
QFrame#wcard[lit="true"] {{ background:rgba(139,92,246,34); border:2px solid {ACCENT}; }}
QLabel#badge {{ background:rgba(139,92,246,64); color:white; border:1px solid rgba(255,255,255,40); border-radius:15px;
 font-family:'Segoe UI Symbol','Segoe UI'; font-size:14px; }}
QFrame#wcard[lit="true"] QLabel#badge {{ background:{ACCENT}; }}
QLabel#ctitle {{ font-size:13px; font-weight:600; }}
QLabel#bullet {{ color:{TEXT}; }}
QLabel#dot {{ color:{ACCENT}; font-weight:700; }}
QPushButton#chip {{ background:rgba(255,255,255,10); border:1px solid rgba(255,255,255,30); border-radius:13px; padding:4px 12px; min-height:16px; }}
QPushButton#chip:hover {{ background:rgba(139,92,246,70); border-color:{ACCENT}; color:white; }}
QPushButton#chip:pressed {{ background:rgba(139,92,246,40); }}
"""


class FlowLayout(QLayout):
    """Lays items out left to right, wrapping onto new rows (for the example chips)."""
    def __init__(self, parent=None, spacing=8):
        super().__init__(parent); self.items = []; self.gap = spacing; self.setContentsMargins(0, 0, 0, 0)
    def addItem(self, item): self.items.append(item)
    def count(self): return len(self.items)
    def itemAt(self, i): return self.items[i] if 0 <= i < len(self.items) else None
    def takeAt(self, i): return self.items.pop(i) if 0 <= i < len(self.items) else None
    def expandingDirections(self): return Qt.Orientation(0)
    def hasHeightForWidth(self): return True
    def heightForWidth(self, w): return self.arrange(QRect(0, 0, w, 0), True)
    def setGeometry(self, rect): super().setGeometry(rect); self.arrange(rect, False)
    def sizeHint(self): return self.minimumSize()
    def minimumSize(self):
        s = QSize()
        for it in self.items: s = s.expandedTo(it.minimumSize())
        m = self.contentsMargins(); return s + QSize(m.left() + m.right(), m.top() + m.bottom())
    def arrange(self, rect, measure):
        x, y, row = rect.x(), rect.y(), 0
        for it in self.items:
            hint = it.sizeHint()
            if x + hint.width() > rect.right() + 1 and x > rect.x():
                x = rect.x(); y += row + self.gap; row = 0
            if not measure: it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self.gap; row = max(row, hint.height())
        return y + row - rect.y()


class Welcome(GlassDialog):
    tried = Signal(str)     # an example chip was clicked (its text)
    replay = Signal()       # "Replay the tour"
    skipped = Signal()      # "Skip the tour" (only while touring); also Esc or ✕ while touring
    advance = Signal()      # "Next ›" (only while touring)

    def __init__(self, version=""):
        super().__init__("Meet Nebula", "Your desktop buddy from Milkdromeda Studios" + (f" · v{version}" if version else ""))
        self.setStyleSheet(WELCOME_STYLE); self.setFixedWidth(WIDTH + SHADOW * 2); self.setModal(False)
        self.touring = False; self.lit = None; self.cards = {}; self.placed = False
        # The cards scroll inside the window when the screen is short.
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        self.inner = QWidget(); grid = QGridLayout(self.inner); grid.setContentsMargins(0, 0, 10, 0); grid.setSpacing(10)
        for i, (key, glyph, title, bullets) in enumerate(SECTIONS):
            card = self.make_card(key, glyph, title, bullets); self.cards[key] = card
            grid.addWidget(card, i // 2, i % 2)
        grid.setColumnStretch(0, 1); grid.setColumnStretch(1, 1)
        self.scroll.setWidget(self.inner); self.body.addWidget(self.scroll, 1)
        try_label = QLabel("TRY SAYING"); try_label.setObjectName("section"); self.body.addWidget(try_label)
        self.chips = QWidget(); flow = FlowLayout(self.chips, 8); self.chip_buttons = []
        for text in EXAMPLES:
            b = QPushButton(text); b.setObjectName("chip"); b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setAccessibleName(f"Try: {text}"); b.clicked.connect(lambda _=False, t=text: self.tried.emit(t))
            flow.addWidget(b); self.chip_buttons.append(b)
        self.body.addWidget(self.chips)
        foot = QHBoxLayout(); foot.setSpacing(8)
        self.hint = QLabel(); self.hint.setObjectName("muted"); foot.addWidget(self.hint, 1)
        self.skip_btn = QPushButton("Skip the tour"); self.skip_btn.setObjectName("ghost"); self.skip_btn.setAccessibleName("Skip the tour")
        self.next_btn = QPushButton("Next ›"); self.next_btn.setObjectName("primary"); self.next_btn.setAccessibleName("Next")
        self.replay_btn = QPushButton("Replay the tour"); self.replay_btn.setObjectName("ghost"); self.replay_btn.setAccessibleName("Replay the tour")
        self.start_btn = QPushButton("Get started"); self.start_btn.setObjectName("primary"); self.start_btn.setAccessibleName("Get started")
        self.skip_btn.clicked.connect(self.skipped.emit); self.next_btn.clicked.connect(self.advance.emit)
        self.replay_btn.clicked.connect(self.replay.emit); self.start_btn.clicked.connect(self.accept)
        for b in (self.skip_btn, self.replay_btn, self.next_btn, self.start_btn): foot.addWidget(b)
        self.body.addLayout(foot)
        self.set_touring(False); self.fit(None)

    def make_card(self, key, glyph, title, bullets):
        card = QFrame(); card.setObjectName("wcard"); card.setProperty("lit", False); card.setAccessibleName(title)
        row = QHBoxLayout(card); row.setContentsMargins(12, 10, 12, 10); row.setSpacing(10)
        badge = QLabel(glyph); badge.setObjectName("badge"); badge.setFixedSize(30, 30); badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout(); text.setSpacing(3)
        t = QLabel(title); t.setObjectName("ctitle"); text.addWidget(t)
        for line in bullets:
            r = QHBoxLayout(); r.setSpacing(6)
            dot = QLabel("•"); dot.setObjectName("dot"); dot.setFixedWidth(8); r.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
            l = QLabel(line); l.setObjectName("bullet"); l.setWordWrap(True); r.addWidget(l, 1)
            text.addLayout(r)
        text.addStretch(1); row.addLayout(text, 1)
        return card

    # ------------------------------------------------------------ tour ---
    def set_touring(self, on):
        self.touring = bool(on)
        for b, show in ((self.skip_btn, on), (self.next_btn, on), (self.replay_btn, not on), (self.start_btn, not on)): b.setVisible(bool(show))
        (self.next_btn if on else self.start_btn).setDefault(True)
        self.hint.setText("Esc or Skip ends the tour." if on else "Tray → Help → Take the tour shows this again.")
    def highlight(self, key):
        self.lit = key if key in self.cards else None
        for k, card in self.cards.items():
            card.setProperty("lit", k == self.lit)
            card.style().unpolish(card); card.style().polish(card)
            for w in card.findChildren(QLabel): w.style().unpolish(w); w.style().polish(w)
            card.update()
    def card_rect(self, key):
        """A card's rectangle in global logical coordinates, scrolled into view first."""
        card = self.cards.get(key)
        if card is None: return QRectF()
        self.scroll.ensureWidgetVisible(card, 0, 10)
        r = self.global_rect(card)
        view = self.global_rect(self.scroll.viewport())
        return r.intersected(view) if view.isValid() and r.intersects(view) else r
    def examples_rect(self): return self.global_rect(self.chips)
    @staticmethod
    def global_rect(w):
        return QRectF(QPointF(w.mapToGlobal(QPoint(0, 0))), QSizeF(w.size()))

    # ---------------------------------------------------------- placing ---
    def fit(self, screen):
        """As tall as the cards need, but never taller than the screen (less ~80 px)."""
        scr = screen or QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        room = max(320, (scr.availableGeometry().height() if scr else 900) - 80)
        self.ensurePolished()   # measure with the stylesheet's fonts, not the defaults
        for w in self.inner.findChildren(QWidget): w.ensurePolished()
        lay = self.inner.layout(); lay.invalidate(); lay.activate()
        width = WIDTH - self.body.contentsMargins().left() - self.body.contentsMargins().right()
        def needs(w):   # word-wrapped cards: their height depends on the width they get
            return lay.totalHeightForWidth(w) if lay.hasHeightForWidth() else self.inner.sizeHint().height()
        def total():    # the whole window's height at its fixed width (adjustSize caps windows at 2/3 of the screen)
            outer = self.layout(); outer.invalidate(); outer.activate()
            return outer.totalHeightForWidth(self.width()) if outer.hasHeightForWidth() else outer.totalSizeHint().height()
        want = needs(width)
        # The scroll area doesn't follow word-wrapped heights by itself, so the cards
        # would be squeezed; give them what they need (a scrollbar makes them narrower).
        self.inner.setMinimumHeight(want); self.scroll.setFixedHeight(max(120, want))
        height = total(); over = height - room
        if over > 0:
            bar = self.scroll.verticalScrollBar().sizeHint().width()
            self.inner.setMinimumHeight(needs(width - bar))
            self.scroll.setFixedHeight(max(120, want - over)); height = total()
        self.setFixedHeight(min(height, room) if over > 0 else height)
    def place_on(self, screen):
        """Centre on that screen, a little left of centre so Nebula has room on the right."""
        self.fit(screen); self.placed = True
        g = screen.availableGeometry()
        x = g.x() + (g.width() - self.width()) // 2 - int(g.width() * .08)
        y = g.y() + (g.height() - self.height()) // 2
        x = max(g.left(), min(g.x() + g.width() - self.width(), x)); y = max(g.top(), min(g.y() + g.height() - self.height(), y))
        self.move(x, y)

    def showEvent(self, e):
        super().showEvent(e)
        if not self.placed: self.fit(self.screen())
    def reject(self):
        """Esc or ✕ during the tour also ends the tour."""
        if self.touring: self.touring = False; self.skipped.emit()
        super().reject()
