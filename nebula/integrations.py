"""Apps Nebula can work with: email drafts, calendar events, notes, Notion,
and tidying files in your own folders. Nothing is ever sent or deleted: an
email opens as a draft for you to send, a calendar event opens in your
calendar for you to save, and file moves wait for your approval (and can be
undone)."""
import datetime as dt, json, os, re, shutil, sys, threading, time, uuid
from pathlib import Path
from urllib.parse import quote, urlencode
from . import settings
from .core import find_when

# ------------------------------------------------------------------ email ---

EMAIL_APPS = (("default", "Default mail app"), ("gmail", "Gmail (web)"), ("outlook", "Outlook.com (web)"))
_EMAIL = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")

def recipients(text):
    """Valid addresses from 'a@x.com, b@y.org'. Names without an address are dropped."""
    out = []
    for part in re.split(r"[,;\s]+", str(text or "")):
        part = part.strip().strip("<>")
        if _EMAIL.match(part) and part not in out: out.append(part)
    return out[:10]

def compose_url(app, to="", subject="", body=""):
    """A link that opens a pre-filled draft. Nothing is sent."""
    to = ",".join(recipients(to)); subject = " ".join(str(subject or "").split())[:300]; body = str(body or "")[:6000]
    if app == "gmail":
        return "https://mail.google.com/mail/?" + urlencode(dict(view="cm", fs="1", to=to, su=subject, body=body), quote_via=quote)
    if app == "outlook":
        return "https://outlook.live.com/mail/0/deeplink/compose?" + urlencode(dict(to=to, subject=subject, body=body), quote_via=quote)
    q = urlencode(dict(subject=subject, body=body.replace("\n", "\r\n")), quote_via=quote)
    return "mailto:" + quote(to, safe="@,") + ("?" + q if q else "")

# --------------------------------------------------------------- calendar ---

CAL_APPS = (("default", "Default calendar app"), ("google", "Google Calendar (web)"), ("outlook", "Outlook.com (web)"))

def parse_time(text, now=None):
    """A datetime from ISO ('2026-12-18T15:00') or words ('friday at 3pm')."""
    now = now or dt.datetime.now(); s = str(text or "").strip()
    if not s: raise ValueError("Give a time for the event.")
    try:
        v = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
        return v.astimezone().replace(tzinfo=None) if v.tzinfo else v
    except ValueError: pass
    found = find_when(s, now)
    if not found or not found["when"]: raise ValueError(f"I couldn't understand the time “{s[:60]}”.")
    return found["when"].replace(tzinfo=None) if found["when"].tzinfo else found["when"]

def _ics_escape(v):
    return str(v or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\n").replace("\n", "\\n")

def _fold(line):
    """RFC 5545: lines over 75 octets continue on the next line after a space."""
    out = []; raw = line.encode("utf-8")
    while len(raw) > 75:
        cut = 75
        while cut > 0 and (raw[cut] & 0xC0) == 0x80: cut -= 1   # don't split a UTF-8 character
        out.append(raw[:cut].decode("utf-8")); raw = b" " + raw[cut:]
    out.append(raw.decode("utf-8")); return "\r\n".join(out)

def ics_event(title, start, end=None, location="", details="", uid=None, stamp=None):
    """An iCalendar file for one event, in local (floating) time so it lands
    at the right hour in any calendar app."""
    end = end if end and end > start else start + dt.timedelta(hours=1)
    stamp = stamp or dt.datetime.now(dt.timezone.utc); f = "%Y%m%dT%H%M%S"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Milkdromeda Studios//Nebula Desk//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             "BEGIN:VEVENT", f"UID:{uid or uuid.uuid4().hex}@nebula-desk", f"DTSTAMP:{stamp.astimezone(dt.timezone.utc):%Y%m%dT%H%M%SZ}",
             f"DTSTART:{start:{f}}", f"DTEND:{end:{f}}", "SUMMARY:" + _ics_escape(" ".join(str(title or "Event").split())[:200])]
    if location: lines.append("LOCATION:" + _ics_escape(str(location)[:200]))
    if details: lines.append("DESCRIPTION:" + _ics_escape(str(details)[:3000]))
    lines += ["END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(_fold(l) for l in lines) + "\r\n"

def calendar_url(app, title, start, end=None, location="", details=""):
    end = end if end and end > start else start + dt.timedelta(hours=1)
    if app == "google":
        f = "%Y%m%dT%H%M%S"
        return "https://calendar.google.com/calendar/render?" + urlencode(dict(action="TEMPLATE", text=title, dates=f"{start:{f}}/{end:{f}}",
                                                                              details=details, location=location), quote_via=quote)
    if app == "outlook":
        return "https://outlook.live.com/calendar/0/deeplink/compose?" + urlencode(dict(subject=title, startdt=start.isoformat(timespec="minutes"),
                                                                                       enddt=end.isoformat(timespec="minutes"), body=details, location=location), quote_via=quote)
    return None

def safe_name(text, default="item", limit=60):
    """A file or folder name that's valid on Windows."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", str(text or "")).strip(" .")
    name = " ".join(name.split())[:limit].strip(" .")
    if not name or name.upper().split(".")[0] in ("CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))):
        return default
    return name

# ------------------------------------------------------------------ notes ---

NOTES = settings.ROOT / "notes.md"
_notes_lock = threading.Lock()

def read_notes(path=None):
    try: return (Path(path) if path else NOTES).read_text(encoding="utf-8")
    except OSError: return ""

def write_notes(text, path=None):
    path = Path(path) if path else NOTES
    with _notes_lock:
        path.parent.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(".tmp"); tmp.write_text(str(text), encoding="utf-8"); tmp.replace(path)

def add_note(text, now=None, path=None):
    text = str(text or "").strip()
    if not text: raise ValueError("The note is empty.")
    now = now or dt.datetime.now(); path = Path(path) if path else NOTES
    with _notes_lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f: f.write(f"## {now:%a %d %b %Y, %H:%M}\n\n{text[:8000]}\n\n")
    return path

# ----------------------------------------------------------------- notion ---

NOTION_API = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"

def notion_id(text):
    """The page ID in a Notion URL or raw ID, formatted with dashes."""
    s = str(text or "").strip().split("?")[0].split("#")[0]
    m = re.search(r"([0-9a-f]{32})$", s.replace("-", "").lower()) or re.search(r"([0-9a-f]{32})", s.replace("-", "").lower())
    if not m: return ""
    h = m.group(1); return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:]}"

def _rich(text): return [{"type": "text", "text": {"content": text}}]

def notion_blocks(content, limit=90):
    """Markdown-ish text -> Notion blocks (headings, bullets, to-dos, paragraphs)."""
    blocks = []
    for raw in str(content or "").replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        if not line.strip(): continue
        kind = "paragraph"; text = line.strip()
        for prefix, k in (("### ", "heading_3"), ("## ", "heading_2"), ("# ", "heading_1"), ("- [ ] ", "to_do"), ("- [x] ", "to_do"),
                          ("- ", "bulleted_list_item"), ("* ", "bulleted_list_item"), ("> ", "quote")):
            if text.lower().startswith(prefix): kind = k; text = text[len(prefix):]; break
        else:
            m = re.match(r"^\d+[.)]\s+(.*)$", text)
            if m: kind = "numbered_list_item"; text = m.group(1)
        for i in range(0, len(text), 1900):
            body = {"rich_text": _rich(text[i:i + 1900])}
            if kind == "to_do": body["checked"] = line.strip().lower().startswith("- [x]")
            blocks.append({"object": "block", "type": kind, kind: body})
            if len(blocks) >= limit: return blocks
    return blocks

def notion_create_page(token, parent, title, content, post=None):
    """Create a page under the user's chosen parent page; returns its URL."""
    import requests
    post = post or requests.post; pid = notion_id(parent)
    if not token: raise RuntimeError("Connect Notion first: Settings → Apps → Notion.")
    if not pid: raise RuntimeError("Choose the Notion page Nebula should add pages under: Settings → Apps → Notion.")
    body = {"parent": {"page_id": pid}, "properties": {"title": {"title": _rich(" ".join(str(title or "Nebula note").split())[:200])}},
            "children": notion_blocks(content)}
    r = post(NOTION_API + "/pages", headers={"Authorization": "Bearer " + token, "Notion-Version": NOTION_VERSION, "Content-Type": "application/json"},
             data=json.dumps(body), timeout=(10, 30))
    if r.status_code in (401, 403): raise RuntimeError("Notion rejected the token, or the page isn't shared with your integration.")
    if r.status_code == 404: raise RuntimeError("Notion can't find that parent page. Share it with your integration (••• → Connections).")
    if not r.ok: raise RuntimeError(f"Notion returned HTTP {r.status_code}.")
    try: return r.json().get("url") or ""
    except ValueError: return ""

# ------------------------------------------------------------------ files ---

KNOWN = dict(desktop="{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}", documents="{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
             downloads="{374DE290-123F-4565-9164-39C4925E467B}", pictures="{33E28130-4E1E-4676-835A-98395C3BC3BB}")

def known_folder(name):
    """A user folder, following OneDrive or other redirection on Windows."""
    if sys.platform == "win32":
        try:
            import ctypes as C, uuid as U
            from ctypes import wintypes as W
            class GUID(C.Structure): _fields_ = [("a", W.DWORD), ("b", W.WORD), ("c", W.WORD), ("d", C.c_ubyte * 8)]
            g = U.UUID(KNOWN[name]); guid = GUID(g.time_low, g.time_mid, g.time_hi_version, (C.c_ubyte * 8).from_buffer_copy(g.bytes[8:]))
            out = C.c_wchar_p()
            if C.windll.shell32.SHGetKnownFolderPath(C.byref(guid), 0, None, C.byref(out)) == 0:
                try: return Path(out.value)
                finally: C.windll.ole32.CoTaskMemFree(out)
        except Exception: pass
    return Path.home() / name.capitalize()

def user_folders():
    """The folders file tools may look in: Desktop, Documents, Downloads, Pictures."""
    out = {}
    for name in KNOWN:
        p = known_folder(name)
        if p.is_dir(): out[name] = p.resolve()
    return out

def workspace():
    """Where background agents save what they make: Documents\\Nebula Agents."""
    docs = known_folder("documents")
    return (docs / "Nebula Agents") if docs.is_dir() else settings.ROOT / "agents"

def _inside(path, root):
    try: Path(path).resolve().relative_to(Path(root).resolve()); return True
    except (ValueError, OSError): return False

def resolve_folder(text, roots):
    """A folder inside one of roots, from 'Desktop', 'Downloads/Invoices' or a
    full path. Returns (path, root). Hidden and system folders are refused."""
    s = str(text or "").strip().strip('"').replace("\\", "/").rstrip("/")
    if not s: raise ValueError("Say which folder.")
    head, _, rest = s.partition("/")
    root = roots.get(head.lower()) if not re.match(r"^[a-zA-Z]:", head) and not s.startswith("/") else None
    path = (root / rest) if root is not None else Path(s)
    for r in roots.values():
        if _inside(path, r):
            rel = Path(path).resolve().relative_to(r)
            if any(p.startswith((".", "$")) or p.lower() in ("appdata", "node_modules") for p in rel.parts):
                raise ValueError("Nebula doesn't look inside hidden or system folders.")
            return Path(path).resolve(), r
    raise ValueError("Nebula can only look in your Desktop, Documents, Downloads and Pictures folders.")

def list_folder(text, roots, limit=200):
    """Names, sizes and dates of what's in a folder: never file contents."""
    path, _ = resolve_folder(text, roots)
    if not path.is_dir(): raise ValueError(f"There's no folder called {text}.")
    rows = []
    for p in sorted(path.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if p.name.startswith((".", "~$")) or p.name.lower() in ("desktop.ini", "thumbs.db"): continue
        try: st = p.stat()
        except OSError: continue
        when = dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d")
        rows.append(f"{p.name}/  (folder, {when})" if p.is_dir() else f"{p.name}  ({max(1, st.st_size // 1024)} KB, {when})")
        if len(rows) >= limit: rows.append("…more not shown"); break
    return f"{path}\n" + ("\n".join(rows) if rows else "(empty)")

MAX_MOVES = 300

def check_moves(moves, roots):
    """Validate proposed moves: [{'from': file, 'to': folder}]. Each file must
    exist in one of the user folders and stay inside that same folder tree;
    files keep their names and nothing is ever overwritten or deleted.
    Returns [(src, dst)] and a list of problems."""
    out = []; problems = []; seen = set()
    for m in (moves if isinstance(moves, list) else [])[:MAX_MOVES]:
        if not isinstance(m, dict): continue
        try:
            src, root = resolve_folder(m.get("from"), roots)
            if not src.is_file(): raise ValueError(f"{m.get('from')} isn't a file.")
            folder = str(m.get("to") or "").strip().replace("\\", "/")
            dest_dir = resolve_folder(folder, roots)[0] if "/" in folder or re.match(r"^[a-zA-Z]:", folder) or folder.lower() in roots \
                else (src.parent / safe_name(folder, "")).resolve()
            if not folder or not _inside(dest_dir, root): raise ValueError(f"{src.name} would leave {root.name}.")
            dst = dest_dir / src.name
            if dst == src: continue
            if dst.exists() or str(dst).lower() in seen: raise ValueError(f"{dst.name} already exists in {dest_dir.name}.")
            seen.add(str(dst).lower()); out.append((str(src), str(dst)))
        except ValueError as e: problems.append(str(e))
    return out, problems

def apply_moves(pairs):
    """Move files; returns (done pairs for undo, errors). Stops nothing on one failure."""
    done = []; errors = []
    for src, dst in pairs:
        try:
            if Path(dst).exists(): raise FileExistsError(f"{Path(dst).name} already exists.")
            Path(dst).parent.mkdir(parents=True, exist_ok=True); shutil.move(src, dst); done.append((src, dst))
        except Exception as e: errors.append(f"{Path(src).name}: {e}")
    return done, errors

def undo_moves(done):
    back = []; errors = []
    for src, dst in reversed(done):
        try:
            if Path(src).exists(): raise FileExistsError(f"{Path(src).name} is back in its old place already.")
            Path(src).parent.mkdir(parents=True, exist_ok=True); shutil.move(dst, src); back.append((src, dst))
            try: Path(dst).parent.rmdir()   # remove folders the move created, if now empty
            except OSError: pass
        except Exception as e: errors.append(f"{Path(dst).name}: {e}")
    return back, errors

def open_path(target):
    """Open a file, folder or link with its default app (the user clicked it)."""
    if sys.platform == "win32": os.startfile(str(target))
    else:
        import webbrowser; webbrowser.open(str(target))
