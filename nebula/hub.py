"""Nebula's hub: everything that keeps going after the bubble disappears.
Background agents and their results, routines (scheduled agents), reminders,
quick notes and what Nebula remembers about you, all in one window."""
import datetime as dt, time
from pathlib import Path
from PySide6.QtCore import Qt, QTime, QDateTime, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QWidget, QLabel, QLineEdit, QPushButton, QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem,
                               QStackedWidget, QComboBox, QTimeEdit, QDateTimeEdit, QPlainTextEdit, QButtonGroup, QSizePolicy)
from . import integrations as I
from .core import describe_schedule, fmt_when, WEEKDAYS
from .glass import GlassDialog, STYLE, MUTED, TEXT, question, buttons

HUB_STYLE = STYLE + f"""
QPushButton#tab {{ background:transparent; border:none; color:{MUTED}; padding:6px 12px; border-radius:6px; font-weight:600; }}
QPushButton#tab:hover {{ background:rgba(255,255,255,12); color:{TEXT}; }}
QPushButton#tab:checked {{ background:rgba(139,92,246,60); color:white; }}
QListWidget {{ background:rgba(255,255,255,6); border:1px solid rgba(255,255,255,18); border-radius:8px; padding:4px; outline:none; }}
QListWidget::item {{ padding:7px 8px; border-radius:6px; color:{TEXT}; }}
QListWidget::item:hover {{ background:rgba(255,255,255,12); }}
QListWidget::item:selected {{ background:rgba(139,92,246,70); color:white; }}
QTimeEdit,QDateTimeEdit {{ background:rgba(255,255,255,12); border:1px solid rgba(255,255,255,22); border-bottom:1px solid rgba(255,255,255,60);
 border-radius:6px; padding:4px 8px; min-height:20px; }}
QTimeEdit::up-button,QTimeEdit::down-button,QDateTimeEdit::up-button,QDateTimeEdit::down-button {{ width:0; border:none; }}
QPlainTextEdit#notes {{ font-family:'Segoe UI Variable Text','Segoe UI'; font-size:13px; }}
"""
ICONS = dict(queued="◌", running="◐", waiting="⚑", done="✓", failed="⚠", cancelled="✕")
STATUS = dict(queued="Queued", running="Working", waiting="Needs your OK", done="Done", failed="Failed", cancelled="Cancelled")
KINDS = (("daily", "Every day"), ("weekdays", "Weekdays"), ("weekly", "Every week"), ("hourly", "Every hour"))
REPEATS = (("", "Once"), ("daily", "Every day"), ("weekdays", "Weekdays"), ("weekly", "Every week"), ("hourly", "Every hour"))


def ago(ts):
    if not ts: return ""
    s = max(0, time.time() - ts)
    if s < 60: return "just now"
    if s < 3600: return f"{int(s // 60)} min ago"
    if s < 86400: return f"{int(s // 3600)} h ago"
    return dt.datetime.fromtimestamp(ts).strftime("%d %b")


def ghost(text, tip=""):
    b = QPushButton(text); b.setObjectName("ghost")
    if tip: b.setToolTip(tip)
    return b


def muted(text=""):
    l = QLabel(text); l.setObjectName("muted"); l.setWordWrap(True); return l


class Hub(GlassDialog):
    TABS = ("Agents", "Routines", "Reminders", "Notes", "Memory")

    def __init__(self, app, tab="Agents"):
        super().__init__("Nebula hub", "Agents work in the background while you use your PC. Nothing here sends, buys or deletes anything without you.")
        self.app = app; self.setStyleSheet(HUB_STYLE); self.resize(720 + 28, 560); self.setMinimumSize(620, 480)
        bar = QHBoxLayout(); bar.setSpacing(4); self.group = QButtonGroup(self); self.group.setExclusive(True); self.tabs = {}
        self.stack = QStackedWidget()
        for i, name in enumerate(self.TABS):
            b = QPushButton(name); b.setObjectName("tab"); b.setCheckable(True); b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(b, i); bar.addWidget(b); self.tabs[name] = b
        bar.addStretch(); self.body.addLayout(bar); self.body.addWidget(self.stack, 1)
        self.stack.addWidget(self.agents_page()); self.stack.addWidget(self.routines_page()); self.stack.addWidget(self.reminders_page())
        self.stack.addWidget(self.notes_page()); self.stack.addWidget(self.memory_page())
        self.group.idClicked.connect(self.show_tab)
        self.ticker = QTimer(self); self.ticker.timeout.connect(self.tick); self.ticker.start(15000)
        self.show_tab(self.TABS.index(tab) if tab in self.TABS else 0)

    # ----------------------------------------------------------- frame ---
    def showEvent(self, e):
        for lst in self.findChildren(QListWidget):
            lst.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); lst.setTextElideMode(Qt.TextElideMode.ElideRight)
        super().showEvent(e)
    def show_tab(self, i):
        if self.stack.currentIndex() == 3 and i != 3: self.save_notes(quiet=True)
        self.group.button(i).setChecked(True); self.stack.setCurrentIndex(i)
        (self.refresh_agents, self.refresh_routines, self.refresh_reminders, self.load_notes, self.refresh_memory)[i]()
    def select(self, name): self.show_tab(self.TABS.index(name))
    def tick(self):
        i = self.stack.currentIndex()
        if i == 1: self.refresh_routines()
        elif i == 2: self.refresh_reminders()
    def done(self, r):
        self.save_notes(quiet=True); self.ticker.stop(); super().done(r)

    # ---------------------------------------------------------- agents ---
    def agents_page(self):
        page = QWidget(); v = QVBoxLayout(page); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        row = QHBoxLayout(); self.task = QLineEdit(); self.task.setPlaceholderText("Give an agent a task: “research 3 quiet dishwashers under $800 and compare them”")
        self.task.returnPressed.connect(self.start_agent); go = QPushButton("Start agent"); go.setObjectName("primary"); go.clicked.connect(self.start_agent)
        row.addWidget(self.task, 1); row.addWidget(go); v.addLayout(row)
        self.agent_note = muted(); v.addWidget(self.agent_note)
        split = QHBoxLayout(); split.setSpacing(10)
        self.jobs = QListWidget(); self.jobs.setMinimumWidth(250); self.jobs.setMaximumWidth(330); self.jobs.currentItemChanged.connect(lambda *_: self.show_job())
        split.addWidget(self.jobs, 4)
        right = QVBoxLayout(); right.setSpacing(6)
        self.job_title = QLabel(""); self.job_title.setObjectName("title"); self.job_title.setWordWrap(True)
        self.job_meta = muted(); self.job_text = QPlainTextEdit(); self.job_text.setReadOnly(True); self.job_text.setObjectName("notes")
        right.addWidget(self.job_title); right.addWidget(self.job_meta); right.addWidget(self.job_text, 1)
        self.artifacts = QHBoxLayout(); self.artifacts.setSpacing(6); right.addLayout(self.artifacts)
        acts = QHBoxLayout(); acts.setSpacing(6)
        self.b_folder = QPushButton("Open folder"); self.b_report = QPushButton("Open report")
        self.b_approve = QPushButton("Approve moves"); self.b_approve.setObjectName("primary"); self.b_decline = QPushButton("Decline")
        self.b_undo = QPushButton("Undo moves"); self.b_cancel = QPushButton("Cancel"); self.b_remove = ghost("Remove", "Remove from the list. Files stay in the folder.")
        for b in (self.b_folder, self.b_report, self.b_approve, self.b_decline, self.b_undo, self.b_cancel): acts.addWidget(b)
        acts.addStretch(); acts.addWidget(self.b_remove); right.addLayout(acts)
        self.b_folder.clicked.connect(lambda: self.open_job("folder")); self.b_report.clicked.connect(lambda: self.open_job("report"))
        self.b_approve.clicked.connect(self.approve); self.b_decline.clicked.connect(self.decline); self.b_undo.clicked.connect(self.undo)
        self.b_cancel.clicked.connect(self.cancel_job); self.b_remove.clicked.connect(self.remove_job)
        split.addLayout(right, 6); v.addLayout(split, 1)
        foot = QHBoxLayout(); ws = ghost("Open workspace folder"); ws.clicked.connect(lambda: self.open_target(I.workspace(), make=True))
        clear = ghost("Clear finished"); clear.clicked.connect(self.clear_finished); foot.addWidget(ws); foot.addStretch(); foot.addWidget(clear); v.addLayout(foot)
        return page

    def manager(self): return getattr(self.app, "agents", None)

    def start_agent(self):
        text = self.task.text().strip()
        if not text: self.task.setFocus(); return
        err = self.app.start_agent(text)
        if err: self.agent_note.setText(err); return
        self.task.clear(); self.agent_note.setText("Started. Keep working; Nebula tells you when it's done."); self.refresh_agents(select_first=True)

    def refresh_agents(self, select_first=False):
        m = self.manager()
        if not m: return
        keep = self.current_job_id(); self.jobs.blockSignals(True); self.jobs.clear()
        for job in m.all():
            when = ago(job.finished or job.created)
            item = QListWidgetItem(f"{ICONS.get(job.status, '•')}  {job.title or job.prompt[:60]}\n     {STATUS.get(job.status, job.status)} · {when}" + ("  ↻" if job.routine else ""))
            item.setData(Qt.ItemDataRole.UserRole, job.id); item.setToolTip(job.prompt)
            if job.status == "failed": item.setForeground(QColor("#fca5a5"))
            elif job.status == "waiting": item.setForeground(QColor("#fde68a"))
            self.jobs.addItem(item)
            if job.id == keep and not select_first: self.jobs.setCurrentItem(item)
        if (select_first or self.jobs.currentRow() < 0) and self.jobs.count(): self.jobs.setCurrentRow(0)
        self.jobs.blockSignals(False)
        if not self.jobs.count():
            self.agent_note.setText(self.agent_note.text() or "No agents yet. Start one above, or say “agent: …” in the search bar.")
        self.show_job()

    def current_job_id(self):
        it = self.jobs.currentItem(); return it.data(Qt.ItemDataRole.UserRole) if it else None
    def current_job(self):
        m = self.manager(); ident = self.current_job_id(); return m.get(ident) if m and ident else None

    def job_updated(self, job_id):
        """Called by the controller when an agent reports progress."""
        if not self.isVisible() or self.stack.currentIndex() != 0: return
        if job_id == self.current_job_id(): self.show_job()
        self.refresh_agents()

    def show_job(self):
        job = self.current_job()
        while self.artifacts.count():
            w = self.artifacts.takeAt(0).widget()
            if w: w.deleteLater()
        buttons_on = dict(folder=False, report=False, approve=False, decline=False, undo=False, cancel=False, remove=False)
        if not job:
            self.job_title.setText(""); self.job_meta.setText(""); self.job_text.setPlainText("")
        else:
            self.job_title.setText(job.title or job.prompt[:80])
            meta = [STATUS.get(job.status, job.status)]
            if job.routine: meta.append("from a routine")
            if job.requests: meta.append(f"{job.requests} request{'s' if job.requests != 1 else ''}" + (f", {job.tokens:,} tokens" if job.tokens else ""))
            meta.append(ago(job.finished or job.created))
            self.job_meta.setText(" · ".join(meta))
            parts = [f"Task: {job.prompt}"]
            if job.active and job.progress: parts.append(job.progress)
            if job.summary: parts.append(job.summary)
            if job.error: parts.append("Problem: " + job.error)
            if job.moves:
                parts.append(f"Proposed moves ({len(job.moves)}): approve to apply them. Nothing has moved yet.")
                parts += [f"  {Path(a).name}  →  {Path(b).parent.name}\\" for a, b in job.moves[:40]]
                if len(job.moves) > 40: parts.append(f"  …and {len(job.moves) - 40} more")
            if job.files: parts.append("Files: " + ", ".join(Path(f).name for f in job.files[:12]))
            if job.sources: parts.append("Sources:\n" + "\n".join("• " + s for s in job.sources[:8]))
            self.job_text.setPlainText("\n\n".join(parts))
            for a in job.artifacts[:5]:
                label = {"email": "✉ ", "event": "📅 ", "link": "↗ ", "notion": "N "}.get(a.get("kind"), "") + str(a.get("label") or "Open")[:28]
                b = QPushButton(label); b.setToolTip(str(a.get("target", ""))[:300])
                b.clicked.connect(lambda _=False, t=a.get("target"): self.open_target(t)); self.artifacts.addWidget(b)
            self.artifacts.addStretch()
            folder = job.folder and Path(job.folder).is_dir()
            buttons_on.update(folder=bool(folder), report=bool(folder and (Path(job.folder) / "report.md").exists()),
                              approve=bool(job.moves), decline=bool(job.moves), undo=bool(job.moved), cancel=job.active, remove=not job.active)
        for k, b in dict(folder=self.b_folder, report=self.b_report, approve=self.b_approve, decline=self.b_decline, undo=self.b_undo,
                         cancel=self.b_cancel, remove=self.b_remove).items():
            b.setVisible(buttons_on[k] or k in ("folder", "report") and bool(job)); b.setEnabled(buttons_on[k])

    def open_target(self, target, make=False):
        if not target: return
        try:
            if make: Path(target).mkdir(parents=True, exist_ok=True)
            I.open_path(target)
        except Exception as e: self.agent_note.setText(f"Couldn't open that: {e}")
    def open_job(self, what):
        job = self.current_job()
        if job and job.folder: self.open_target(Path(job.folder) / "report.md" if what == "report" else job.folder)
    def approve(self):
        job = self.current_job()
        if not job or not job.moves: return
        if not question("Move these files?", f"The agent will move {len(job.moves)} file{'s' if len(job.moves) != 1 else ''} into the folders it proposed. Files keep their names, nothing is overwritten or deleted, and you can undo it here.", "Move files"): return
        self.agent_note.setText(self.manager().approve_moves(job.id)); self.refresh_agents()
    def decline(self):
        job = self.current_job()
        if job: self.manager().decline_moves(job.id); self.agent_note.setText("Declined. Nothing was moved."); self.refresh_agents()
    def undo(self):
        job = self.current_job()
        if job: self.agent_note.setText(self.manager().undo_moves(job.id)); self.refresh_agents()
    def cancel_job(self):
        job = self.current_job()
        if job and self.manager().cancel(job.id): self.agent_note.setText("Cancelled."); self.refresh_agents()
    def remove_job(self):
        job = self.current_job()
        if job and self.manager().remove(job.id): self.refresh_agents()
    def clear_finished(self):
        m = self.manager()
        if m: m.clear_finished(); self.refresh_agents()

    # -------------------------------------------------------- routines ---
    def routines_page(self):
        page = QWidget(); v = QVBoxLayout(page); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        v.addWidget(muted("Routines start a background agent on a schedule while Nebula is running. You can also say "
                          "“every weekday at 8am summarize tech news” in the search bar."))
        row = QHBoxLayout(); row.setSpacing(6)
        self.r_prompt = QLineEdit(); self.r_prompt.setPlaceholderText("What should run? e.g. “check the weather and plan my run”")
        self.r_kind = QComboBox(); [self.r_kind.addItem(n, k) for k, n in KINDS]; self.r_kind.setFixedWidth(120)
        self.r_day = QComboBox(); [self.r_day.addItem(d.capitalize(), i) for i, d in enumerate(WEEKDAYS)]; self.r_day.setFixedWidth(110)
        self.r_time = QTimeEdit(QTime(8, 0)); self.r_time.setDisplayFormat("h:mm AP"); self.r_time.setFixedWidth(95)
        add = QPushButton("Add"); add.setObjectName("primary"); add.clicked.connect(self.add_routine)
        self.r_prompt.returnPressed.connect(self.add_routine)
        self.r_kind.currentIndexChanged.connect(self.kind_changed)
        row.addWidget(self.r_prompt, 1); row.addWidget(self.r_kind); row.addWidget(self.r_day); row.addWidget(self.r_time); row.addWidget(add)
        v.addLayout(row); self.kind_changed()
        self.r_note = muted(); v.addWidget(self.r_note)
        self.routines = QListWidget(); self.routines.currentItemChanged.connect(lambda *_: self.routine_buttons()); v.addWidget(self.routines, 1)
        acts = QHBoxLayout(); self.r_run = QPushButton("Run now"); self.r_toggle = QPushButton("Pause"); self.r_remove = ghost("Remove")
        self.r_run.clicked.connect(self.run_routine); self.r_toggle.clicked.connect(self.toggle_routine); self.r_remove.clicked.connect(self.remove_routine)
        acts.addWidget(self.r_run); acts.addWidget(self.r_toggle); acts.addStretch(); acts.addWidget(self.r_remove); v.addLayout(acts)
        return page
    def kind_changed(self):
        kind = self.r_kind.currentData(); self.r_day.setVisible(kind == "weekly")
        self.r_time.setDisplayFormat("mm 'past'" if kind == "hourly" else "h:mm AP")
    def store(self, name):
        from . import reminders
        return getattr(self.app, name, None) or getattr(reminders, name.upper())
    def add_routine(self):
        t = self.r_time.time(); sched = dict(kind=self.r_kind.currentData(), time=f"{t.hour():02d}:{t.minute():02d}", day=self.r_day.currentData() or 0)
        try: item = self.store("routines").add(self.r_prompt.text(), sched)
        except ValueError as e: self.r_note.setText(str(e)); return
        self.r_prompt.clear(); self.r_note.setText(f"Added: {describe_schedule(item['schedule'])}."); self.refresh_routines()
    def refresh_routines(self):
        keep = self.selected(self.routines); self.routines.clear(); now = dt.datetime.now()
        for d in sorted(self.store("routines").all(), key=lambda d: d.get("next") or 0):
            nxt = fmt_when(dt.datetime.fromtimestamp(d["next"]), now) if d.get("enabled", True) and d.get("next") else "paused"
            last = f" · last ran {ago(d['last_run'])}" if d.get("last_run") else ""
            item = QListWidgetItem(f"{'↻' if d.get('enabled', True) else '⏸'}  {d['prompt'][:90]}\n     {describe_schedule(d['schedule'])} · next: {nxt}{last}")
            item.setData(Qt.ItemDataRole.UserRole, d["id"]); item.setToolTip(d["prompt"])
            if not d.get("enabled", True): item.setForeground(QColor(MUTED))
            self.routines.addItem(item)
            if d["id"] == keep: self.routines.setCurrentItem(item)
        if not self.routines.count(): self.r_note.setText(self.r_note.text() or "No routines yet.")
        self.routine_buttons()
    @staticmethod
    def selected(lst):
        it = lst.currentItem(); return it.data(Qt.ItemDataRole.UserRole) if it else None
    def routine_buttons(self):
        ident = self.selected(self.routines); d = self.store("routines").get(ident) if ident else None
        for b in (self.r_run, self.r_toggle, self.r_remove): b.setEnabled(bool(d))
        self.r_toggle.setText("Resume" if d and not d.get("enabled", True) else "Pause")
    def run_routine(self):
        ident = self.selected(self.routines); d = self.store("routines").get(ident) if ident else None
        if not d: return
        err = self.app.start_agent(d["prompt"], routine=d["id"])
        self.r_note.setText(err or "Started. See the Agents tab for its progress.")
    def toggle_routine(self):
        ident = self.selected(self.routines); d = self.store("routines").get(ident) if ident else None
        if d: self.store("routines").set_enabled(ident, not d.get("enabled", True)); self.refresh_routines()
    def remove_routine(self):
        ident = self.selected(self.routines)
        if ident: self.store("routines").remove(ident); self.refresh_routines()

    # ------------------------------------------------------- reminders ---
    def reminders_page(self):
        page = QWidget(); v = QVBoxLayout(page); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        v.addWidget(muted("Nebula pops up and tells you when it's time, as long as it's running. Or just say “remind me to call mum at 6”."))
        row = QHBoxLayout(); row.setSpacing(6)
        self.m_text = QLineEdit(); self.m_text.setPlaceholderText("Remind me to…"); self.m_text.returnPressed.connect(self.add_reminder)
        self.m_when = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600)); self.m_when.setCalendarPopup(True)
        self.m_when.setDisplayFormat("ddd d MMM, h:mm AP"); self.m_when.setFixedWidth(170)
        self.m_repeat = QComboBox(); [self.m_repeat.addItem(n, k) for k, n in REPEATS]; self.m_repeat.setFixedWidth(110)
        add = QPushButton("Add"); add.setObjectName("primary"); add.clicked.connect(self.add_reminder)
        row.addWidget(self.m_text, 1); row.addWidget(self.m_when); row.addWidget(self.m_repeat); row.addWidget(add); v.addLayout(row)
        self.m_note = muted(); v.addWidget(self.m_note)
        self.reminders = QListWidget(); v.addWidget(self.reminders, 1)
        acts = QHBoxLayout(); rm = ghost("Remove"); rm.clicked.connect(self.remove_reminder); acts.addStretch(); acts.addWidget(rm); v.addLayout(acts)
        return page
    def add_reminder(self):
        when = self.m_when.dateTime().toSecsSinceEpoch()
        try: item = self.store("reminders").add(self.m_text.text(), when, self.m_repeat.currentData() or "")
        except ValueError as e: self.m_note.setText(str(e)); return
        self.m_text.clear(); self.m_note.setText("Set. I'll remind you " + fmt_when(dt.datetime.fromtimestamp(item["due"]), dt.datetime.now()) + ".")
        self.refresh_reminders()
        if hasattr(self.app, "reminders_changed"): self.app.reminders_changed()
    def refresh_reminders(self):
        keep = self.selected(self.reminders); self.reminders.clear(); now = dt.datetime.now()
        for d in self.store("reminders").upcoming():
            rep = dict(REPEATS).get(d.get("repeat", ""), "")
            item = QListWidgetItem(f"⏰  {d['text'][:100]}\n     {fmt_when(dt.datetime.fromtimestamp(d['due']), now)}" + (f" · {rep.lower()}" if d.get("repeat") else ""))
            item.setData(Qt.ItemDataRole.UserRole, d["id"]); self.reminders.addItem(item)
            if d["id"] == keep: self.reminders.setCurrentItem(item)
        if not self.reminders.count(): self.m_note.setText(self.m_note.text() or "No reminders.")
        if QDateTime.currentDateTime() > self.m_when.dateTime(): self.m_when.setDateTime(QDateTime.currentDateTime().addSecs(3600))
    def remove_reminder(self):
        ident = self.selected(self.reminders)
        if ident: self.store("reminders").remove(ident); self.refresh_reminders()

    # ----------------------------------------------------------- notes ---
    def notes_page(self):
        page = QWidget(); v = QVBoxLayout(page); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        v.addWidget(muted("Your scratchpad. Say “note: buy batteries” or “jot that down” and Nebula adds it here. Saved on this PC only."))
        self.notes = QPlainTextEdit(); self.notes.setObjectName("notes"); self.notes.setPlaceholderText("Nothing yet."); v.addWidget(self.notes, 1)
        self.n_note = muted(); acts = QHBoxLayout(); acts.addWidget(self.n_note, 1)
        op = ghost("Open in editor"); op.clicked.connect(self.open_notes); save = QPushButton("Save"); save.setObjectName("primary"); save.clicked.connect(self.save_notes)
        acts.addWidget(op); acts.addWidget(save); v.addLayout(acts); self.notes_loaded = None
        return page
    def notes_path(self): return getattr(self.app, "notes_path", None) or I.NOTES
    def load_notes(self):
        text = I.read_notes(self.notes_path()); self.notes_loaded = text
        if self.notes.toPlainText() != text: self.notes.setPlainText(text)
    def save_notes(self, quiet=False):
        if self.notes_loaded is None: return
        text = self.notes.toPlainText()
        if text == self.notes_loaded and quiet: return
        try: I.write_notes(text, self.notes_path()); self.notes_loaded = text
        except OSError as e: self.n_note.setText(f"Couldn't save: {e}"); return
        if not quiet: self.n_note.setText("Saved.")
    def open_notes(self):
        self.save_notes(quiet=True); path = self.notes_path()
        if not Path(path).exists(): I.write_notes("", path)
        self.open_target(path)

    # ---------------------------------------------------------- memory ---
    def memory_page(self):
        page = QWidget(); v = QVBoxLayout(page); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        v.addWidget(muted("Short facts Nebula keeps so you don't have to repeat yourself: names, preferences, how you like answers. "
                          "Never passwords or card numbers. Say “remember …” or “forget …”, or edit them here."))
        row = QHBoxLayout(); self.mem_text = QLineEdit(); self.mem_text.setPlaceholderText("Remember that… e.g. “I use Excel at work, Google Sheets at home”")
        self.mem_text.returnPressed.connect(self.add_memory); add = QPushButton("Remember"); add.setObjectName("primary"); add.clicked.connect(self.add_memory)
        row.addWidget(self.mem_text, 1); row.addWidget(add); v.addLayout(row)
        self.mem_note = muted(); v.addWidget(self.mem_note)
        self.memories = QListWidget(); v.addWidget(self.memories, 1)
        acts = QHBoxLayout(); rm = ghost("Forget selected"); rm.clicked.connect(self.remove_memory); wipe = ghost("Forget everything"); wipe.clicked.connect(self.clear_memory)
        acts.addStretch(); acts.addWidget(rm); acts.addWidget(wipe); v.addLayout(acts)
        return page
    def memory(self):
        from .memory import STORE
        return getattr(self.app, "memory", None) or STORE
    def add_memory(self):
        try: self.memory().add(self.mem_text.text(), "user")
        except ValueError as e: self.mem_note.setText(str(e)); return
        self.mem_text.clear(); self.mem_note.setText("Got it."); self.refresh_memory()
    def refresh_memory(self):
        self.memories.clear(); items = self.memory().all()
        for m in items:
            item = QListWidgetItem(("★  " if m.get("source") == "user" else "·  ") + m["text"]); item.setData(Qt.ItemDataRole.UserRole, m["id"])
            item.setToolTip(("You asked Nebula to remember this" if m.get("source") == "user" else "Nebula picked this up from a conversation") + f" · {ago(m.get('created'))}")
            self.memories.addItem(item)
        if not items: self.mem_note.setText(self.mem_note.text() or "Nothing remembered yet.")
        elif not self.mem_note.text(): self.mem_note.setText(f"{len(items)} saved. ★ = you asked; · = picked up from a chat (turn that off in Settings).")
    def remove_memory(self):
        ident = self.selected(self.memories)
        if ident: self.memory().remove(ident); self.refresh_memory()
    def clear_memory(self):
        if self.memory().count() and question("Forget everything?", "Nebula will forget every fact it has saved about you.", "Forget all"):
            self.memory().clear(); self.mem_note.setText("Forgotten."); self.refresh_memory()
