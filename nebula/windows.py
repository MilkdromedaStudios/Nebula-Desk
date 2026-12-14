"""Win32 glue: documented user32/shell32/dwm APIs only, no Explorer injection.

Input injection (SendInput) is used only for actions the user explicitly asked
for in a prompt, or when they pick "Search in Windows" in the smart bar.
"""
import ctypes as C
from ctypes import wintypes as W
import json, os, re, subprocess, sys, time
from pathlib import Path
from .core import valid_search, covers
WIN=sys.platform=="win32"
if WIN:
    u=C.windll.user32; k=C.windll.kernel32; sh=C.windll.shell32
    u.FindWindowW.argtypes=[W.LPCWSTR,W.LPCWSTR]; u.FindWindowW.restype=W.HWND
    u.GetWindowRect.argtypes=[W.HWND,C.POINTER(W.RECT)]; u.GetWindowRect.restype=W.BOOL
    u.GetForegroundWindow.restype=W.HWND
    u.SetForegroundWindow.argtypes=[W.HWND]; u.SetForegroundWindow.restype=W.BOOL
    u.IsWindow.argtypes=[W.HWND]; u.IsWindow.restype=W.BOOL
    u.GetWindowThreadProcessId.argtypes=[W.HWND,C.POINTER(W.DWORD)]; u.GetWindowThreadProcessId.restype=W.DWORD
    k.OpenProcess.argtypes=[W.DWORD,W.BOOL,W.DWORD]; k.OpenProcess.restype=W.HANDLE
    k.QueryFullProcessImageNameW.argtypes=[W.HANDLE,W.DWORD,W.LPWSTR,C.POINTER(W.DWORD)]; k.QueryFullProcessImageNameW.restype=W.BOOL
    k.CloseHandle.argtypes=[W.HANDLE]
    u.RegisterHotKey.argtypes=[W.HWND,C.c_int,W.UINT,W.UINT]; u.RegisterHotKey.restype=W.BOOL
    u.UnregisterHotKey.argtypes=[W.HWND,C.c_int]
    u.SetWindowPos.argtypes=[W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT]; u.SetWindowPos.restype=W.BOOL
    u.GetWindowTextW.argtypes=[W.HWND,W.LPWSTR,C.c_int]; u.GetWindowTextW.restype=C.c_int
    u.GetWindowLongW.argtypes=[W.HWND,C.c_int]; u.GetWindowLongW.restype=C.c_long
    u.MonitorFromRect.argtypes=[C.POINTER(W.RECT),W.DWORD]; u.MonitorFromRect.restype=W.HANDLE
    u.GetCursorPos.argtypes=[C.POINTER(W.POINT)]; u.GetCursorPos.restype=W.BOOL
    u.SetCursorPos.argtypes=[C.c_int,C.c_int]; u.SetCursorPos.restype=W.BOOL
    u.GetAsyncKeyState.argtypes=[C.c_int]; u.GetAsyncKeyState.restype=C.c_short
    u.SendMessageTimeoutW.argtypes=[W.HWND,W.UINT,W.WPARAM,W.LPCWSTR,W.UINT,W.UINT,C.POINTER(C.c_size_t)]
    u.SendMessageTimeoutW.restype=C.c_size_t

class MONITORINFO(C.Structure):
    _fields_=[("cbSize",W.DWORD),("rcMonitor",W.RECT),("rcWork",W.RECT),("dwFlags",W.DWORD)]
class APPBARDATA(C.Structure):
    _fields_=[("cbSize",W.DWORD),("hWnd",W.HWND),("uCallbackMessage",W.UINT),("uEdge",W.UINT),("rc",W.RECT),("lParam",W.LPARAM)]
class MOUSEINPUT(C.Structure):
    _fields_=[("dx",W.LONG),("dy",W.LONG),("mouseData",W.DWORD),("dwFlags",W.DWORD),("time",W.DWORD),("dwExtraInfo",C.c_size_t)]
class KEYBDINPUT(C.Structure):
    _fields_=[("wVk",W.WORD),("wScan",W.WORD),("dwFlags",W.DWORD),("time",W.DWORD),("dwExtraInfo",C.c_size_t)]
class HARDWAREINPUT(C.Structure):
    _fields_=[("uMsg",W.DWORD),("wParamL",W.WORD),("wParamH",W.WORD)]
class _INPUTUNION(C.Union):
    _fields_=[("mi",MOUSEINPUT),("ki",KEYBDINPUT),("hi",HARDWAREINPUT)]
class INPUT(C.Structure):
    _fields_=[("type",W.DWORD),("u",_INPUTUNION)]
if WIN:
    u.GetMonitorInfoW.argtypes=[W.HANDLE,C.POINTER(MONITORINFO)]; u.GetMonitorInfoW.restype=W.BOOL
    sh.SHAppBarMessage.argtypes=[W.DWORD,C.POINTER(APPBARDATA)]; sh.SHAppBarMessage.restype=C.c_size_t
    u.SendInput.argtypes=[W.UINT,C.POINTER(INPUT),C.c_int]; u.SendInput.restype=W.UINT
TAG=0x4E42
NO_WINDOW=0x08000000

# ----------------------------------------------------------- taskbar state ---

def keep_above(hwnd):
    # HWND_TOPMOST + SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE.
    if WIN: u.SetWindowPos(hwnd,W.HWND(-1),0,0,0,0,0x0013)
def taskbar():
    if not WIN: return None
    h=u.FindWindowW("Shell_TrayWnd",None); r=W.RECT()
    return (r.left,r.top,r.right,r.bottom) if h and u.GetWindowRect(h,C.byref(r)) else None
def monitor_for(rect):
    """Physical bounds of the monitor holding rect (the taskbar's monitor)."""
    if not WIN or not rect: return None
    r=W.RECT(*rect); m=u.MonitorFromRect(C.byref(r),2); info=MONITORINFO(); info.cbSize=C.sizeof(MONITORINFO)
    if not m or not u.GetMonitorInfoW(m,C.byref(info)): return None
    b=info.rcMonitor; return (b.left,b.top,b.right,b.bottom)
def autohide():
    if not WIN: return False
    d=APPBARDATA(); d.cbSize=C.sizeof(APPBARDATA)
    return bool(sh.SHAppBarMessage(4,C.byref(d))&1)   # ABM_GETSTATE & ABS_AUTOHIDE
def search_rect():
    if not WIN: return None
    import uiautomation as auto
    bounds=taskbar()
    if not bounds: return None
    candidates=[]
    # UIA worker threads must initialize COM independently.
    with auto.UIAutomationInitializerInThread():
        bar=auto.ControlFromHandle(u.FindWindowW("Shell_TrayWnd",None))
        queue=[(bar,0)]; count=0
        while queue and count<350:
            ctrl,depth=queue.pop(0); count+=1
            try:
                aid=(ctrl.AutomationId or "").lower(); name=(ctrl.Name or "").lower()
                if "search" in aid or name in ("search","search box","type here to search","search button"):
                    r=ctrl.BoundingRectangle; rect=(r.left,r.top,r.right,r.bottom)
                    if valid_search(rect,bounds): candidates.append(rect)
                if depth<8: queue.extend((c,depth+1) for c in ctrl.GetChildren()[:100])
            except Exception: continue
    return max(candidates,key=lambda r:(r[2]-r[0])*(r[3]-r[1]),default=None)

def _exe(hwnd):
    pid=W.DWORD()
    if not hwnd or not u.GetWindowThreadProcessId(hwnd,C.byref(pid)): return "",0
    ph=k.OpenProcess(0x1000,False,pid.value)
    if not ph: return "",pid.value
    try:
        buf=C.create_unicode_buffer(2048); n=W.DWORD(len(buf))
        return (buf.value.rsplit("\\",1)[-1].lower() if k.QueryFullProcessImageNameW(ph,0,buf,C.byref(n)) else ""),pid.value
    finally: k.CloseHandle(ph)
def shell_search_active():
    if not WIN: return False
    return _exe(u.GetForegroundWindow())[0] in ("startmenuexperiencehost.exe","searchhost.exe","searchapp.exe","searchui.exe")
# Screenshot tools whose full-screen, topmost overlay Nebula must stay under.
CAPTURE_APPS=("snippingtool.exe","screenclippinghost.exe","screensketch.exe","gamebar.exe","sharex.exe","greenshot.exe",
              "lightshot.exe","snagit32.exe","snagitcapture.exe","flameshot.exe","picpick.exe")
def capture_overlay():
    """True while a screenshot overlay (Win+Shift+S, Print Screen, ShareX...)
    covers the screen. The tool's editor window doesn't count: only a
    full-screen window that is topmost or has no title bar."""
    if not WIN: return False
    h=u.GetForegroundWindow()
    if not h or _exe(h)[0] not in CAPTURE_APPS: return False
    if not (u.GetWindowLongW(h,-20)&0x8 or not u.GetWindowLongW(h,-16)&0xC00000): return False
    r=W.RECT()
    if not u.GetWindowRect(h,C.byref(r)): return False
    rect=(r.left,r.top,r.right,r.bottom); return covers(rect,monitor_for(rect))
def foreground_raw():
    return int(u.GetForegroundWindow() or 0) if WIN else 0
def foreground():
    """Foreground HWND if it belongs to another process, else None."""
    if not WIN: return None
    h=u.GetForegroundWindow(); pid=W.DWORD()
    if not h or not u.GetWindowThreadProcessId(h,C.byref(pid)) or pid.value==os.getpid(): return None
    return int(h)
def activate(hwnd):
    if WIN and hwnd and u.IsWindow(hwnd): u.SetForegroundWindow(hwnd); time.sleep(.12)

HOTKEY_ASK,HOTKEY_VOICE,HOTKEY_DICTATE=0x4E42,0x4E43,0x4E44
VK_V,VK_D,VK_CONTROL,VK_MENU,VK_SHIFT,VK_LBUTTON,VK_RETURN=0x56,0x44,0x11,0x12,0x10,0x01,0x0D
def register(hwnd,ident=HOTKEY_ASK,vk=0x20):
    """Ctrl+Alt+<vk>, no auto-repeat. Space = ask, V = voice, D = dictate."""
    return bool(u.RegisterHotKey(int(hwnd),ident,0x0002|0x0004|0x4000,vk))
def unregister(hwnd,ident=HOTKEY_ASK):
    u.UnregisterHotKey(int(hwnd),ident)

# ------------------------------------------------------------- appearance ---

def _reg(path,name,default=None):
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,path) as key: return winreg.QueryValueEx(key,name)[0]
    except (ImportError,OSError): return default
def system_dark():
    """Taskbar follows the *system* theme, not the app theme."""
    return _reg(r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize","SystemUsesLightTheme",0)==0
def accent():
    """Windows accent colour as #rrggbb, if set."""
    v=_reg(r"Software\Microsoft\Windows\DWM","AccentColor")
    return None if v is None else "#%02x%02x%02x"%(v&255,(v>>8)&255,(v>>16)&255)
def windows11():
    return WIN and sys.getwindowsversion().build>=22000

SEARCH_KEY=r"Software\Microsoft\Windows\CurrentVersion\Search"
def searchbox_mode():
    """0 hidden, 1 icon, 2 search box, 3 icon + label (Settings → Taskbar → Search)."""
    return _reg(SEARCH_KEY,"SearchboxTaskbarMode")
def set_searchbox_mode(value):
    """Same per-user value the Windows Settings page writes; then ask the
    taskbar to re-read its settings."""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,SEARCH_KEY) as key:
        winreg.SetValueEx(key,"SearchboxTaskbarMode",0,winreg.REG_DWORD,int(value))
    out=C.c_size_t()
    u.SendMessageTimeoutW(W.HWND(0xFFFF),0x001A,0,"TraySettings",0x0002,1500,C.byref(out))

# ------------------------------------------------------------------ input ---

def _send(*items):
    arr=(INPUT*len(items))(*items)
    if u.SendInput(len(items),arr,C.sizeof(INPUT))!=len(items): raise RuntimeError("Windows blocked the input (an elevated window may be focused).")
def _mouse(flags,data=0):
    return INPUT(0,_INPUTUNION(mi=MOUSEINPUT(0,0,data&0xFFFFFFFF,flags,0,TAG)))
EXTENDED={0x21,0x22,0x23,0x24,0x25,0x26,0x27,0x28,0x2D,0x2E}
def _key(vk,up=False,scan=0,unicode=False):
    flags=(0x0002 if up else 0)|(0x0004 if unicode else 0)|(0x0001 if vk in EXTENDED and not unicode else 0)
    return INPUT(1,_INPUTUNION(ki=KEYBDINPUT(0 if unicode else vk,scan,flags,0,TAG)))
def cursor_pos():
    if not WIN: return (0,0)
    p=W.POINT(); u.GetCursorPos(C.byref(p)); return (p.x,p.y)
def escape_down():
    return WIN and bool(u.GetAsyncKeyState(0x1B)&0x8000)
def key_down(vk):
    """Is this key (or mouse button) physically held right now? Polled, never hooked."""
    return WIN and bool(u.GetAsyncKeyState(int(vk))&0x8000)
def mouse_down():
    return key_down(VK_LBUTTON)
def wait_keys_up(vks=(VK_CONTROL,VK_MENU,VK_SHIFT),timeout=2.0):
    """Before typing, let held modifiers go, so text isn't read as Ctrl/Alt shortcuts."""
    end=time.time()+timeout
    while WIN and any(key_down(v) for v in vks) and time.time()<end: time.sleep(.03)
    return not any(key_down(v) for v in vks)
def _hop(x,y,events):
    """Last resort: put the pointer on the target for one input burst and give
    it straight back (~20 ms), measured from where the user's mouse is *now*."""
    old=cursor_pos(); u.SetCursorPos(int(x),int(y))
    try: _send(*events); time.sleep(.015)
    finally: u.SetCursorPos(*old)

def _uia_target(x,y):
    import uiautomation as auto
    ctrl=auto.ControlFromPoint(int(x),int(y))
    if ctrl is None or getattr(ctrl,"ProcessId",0)==os.getpid(): return None
    return ctrl

def _uia_click(x,y):
    """Click without touching the mouse: focus editable fields, otherwise use the
    element's own Invoke / Toggle / Select / Expand / default action."""
    import uiautomation as auto
    with auto.UIAutomationInitializerInThread():
        ctrl=_uia_target(x,y)
        for _ in range(4):
            if ctrl is None: return False
            try:
                if not ctrl.IsEnabled: return False
                kind=ctrl.ControlTypeName
                if kind in ("EditControl","DocumentControl","ComboBoxControl"):
                    ctrl.SetFocus(); return True
                for get,act in (("GetInvokePattern","Invoke"),("GetTogglePattern","Toggle"),("GetSelectionItemPattern","Select")):
                    pat=getattr(ctrl,get)()
                    if pat: getattr(pat,act)(); return True
                pat=ctrl.GetExpandCollapsePattern()
                if pat:
                    (pat.Collapse if pat.ExpandCollapseState==auto.ExpandCollapseState.Expanded else pat.Expand)(); return True
                pat=ctrl.GetLegacyIAccessiblePattern()
                if pat and pat.DefaultAction: pat.DoDefaultAction(); return True
            except Exception: return False
            ctrl=ctrl.GetParentControl()
    return False

def click(x,y,kind="click"):
    """Physical-pixel click that leaves the user's mouse alone where possible.
    Returns 'uia' (no pointer used) or 'hop' (pointer borrowed for ~20 ms)."""
    if kind=="click":
        try:
            if _uia_click(x,y): return "uia"
        except Exception: pass
    down,up=(0x0008,0x0010) if kind=="right_click" else (0x0002,0x0004)
    events=[_mouse(down),_mouse(up)]*(2 if kind=="double_click" else 1)
    _hop(x,y,events); return "hop"

def scroll(x,y,notches):
    try:
        import uiautomation as auto
        with auto.UIAutomationInitializerInThread():
            ctrl=_uia_target(x,y)
            for _ in range(8):
                if ctrl is None: break
                pat=ctrl.GetScrollPattern()
                if pat and pat.VerticallyScrollable:
                    step=auto.ScrollAmount.SmallDecrement if notches>0 else auto.ScrollAmount.SmallIncrement
                    for _ in range(abs(int(notches))*3): pat.Scroll(auto.ScrollAmount.NoAmount,step)
                    return "uia"
                ctrl=ctrl.GetParentControl()
    except Exception: pass
    _hop(x,y,[_mouse(0x0800,120*int(notches))]); return "hop"

def type_text(text,stop=lambda:False,target=None):
    """Unicode typing into the focused window, in small bursts. If focus moves
    to another window mid-way (the user clicked elsewhere), stop rather than
    typing into the wrong place."""
    target=target or (int(u.GetForegroundWindow() or 0) if WIN else None)
    chunk=[]
    def flush():
        if not chunk: return
        if target and int(u.GetForegroundWindow() or 0)!=target:
            raise RuntimeError("You switched windows, so I stopped typing there.")
        _send(*chunk); chunk.clear(); time.sleep(.012)
    for ch in text.replace("\r\n","\n").replace("\r","\n"):
        if stop(): break
        if ch=="\n": chunk+= [_key(0x0D),_key(0x0D,True)]
        elif ch=="\t": chunk+= [_key(0x09),_key(0x09,True)]
        else:
            units=ch.encode("utf-16-le")
            for i in range(0,len(units),2):
                cu=int.from_bytes(units[i:i+2],"little"); chunk+=[_key(0,scan=cu,unicode=True),_key(0,True,scan=cu,unicode=True)]
        if len(chunk)>=48: flush()
    flush()
def press(vks):
    """Press a combo (modifiers first) and release in reverse."""
    _send(*[_key(v) for v in vks],*[_key(v,True) for v in reversed(vks)])
def open_native_search(query):
    """Open Windows' own Search and hand it the query (user-initiated)."""
    press([0x5B]); time.sleep(.5); type_text(query)

# ------------------------------------------------------------------- apps ---

def start_menu_links():
    roots=[Path(os.environ.get("APPDATA",""))/"Microsoft/Windows/Start Menu/Programs",
           Path(os.environ.get("PROGRAMDATA",""))/"Microsoft/Windows/Start Menu/Programs"]
    out={}
    for root in roots:
        if not root.is_dir(): continue
        for p in root.rglob("*.lnk"):
            n=p.stem
            if re.search(r"\b(uninstall|readme|help|documentation|license|website)\b",n,re.I): continue
            out.setdefault(n.lower(),(n,str(p)))
    return out
def start_apps():
    """[(name, launch id)] from Get-StartApps (Win32 + Store apps); .lnk scan as fallback."""
    links=start_menu_links()
    try:
        cmd="[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"
        r=subprocess.run(["powershell","-NoProfile","-NonInteractive","-Command",cmd],capture_output=True,timeout=25,creationflags=NO_WINDOW)
        data=json.loads(r.stdout.decode("utf-8","replace") or "[]")
        data=[data] if isinstance(data,dict) else data
        apps={}
        for d in data:
            n,i=str(d.get("Name") or "").strip(),str(d.get("AppID") or "").strip()
            if n and i and not re.search(r"\b(uninstall|readme)\b",n,re.I): apps.setdefault(n.lower(),(n,i))
        if apps: return sorted(apps.values())
    except Exception: pass
    return sorted(links.values())
def launch(app_id):
    if re.match(r"^[a-zA-Z]:\\",app_id): os.startfile(app_id)
    else: subprocess.Popen(["explorer.exe","shell:AppsFolder\\"+app_id],creationflags=NO_WINDOW)
def open_uri(uri):
    os.startfile(uri)

# ------------------------------------------------------- app inspection ---

INTERACTIVE={"ButtonControl":"Button","SplitButtonControl":"Button","MenuItemControl":"MenuItem","MenuBarControl":"MenuBar",
             "TabItemControl":"Tab","ListItemControl":"ListItem","TreeItemControl":"TreeItem","CheckBoxControl":"CheckBox",
             "RadioButtonControl":"Radio","ComboBoxControl":"ComboBox","EditControl":"Edit","HyperlinkControl":"Link",
             "SliderControl":"Slider","SpinnerControl":"Spinner","DataItemControl":"Row","DocumentControl":"Document",
             "HeaderItemControl":"Header","ToolBarControl":"Toolbar"}

def window_info(hwnd):
    """(exe name, window title) of an app window."""
    if not WIN or not hwnd: return "",""
    buf=C.create_unicode_buffer(300); u.GetWindowTextW(W.HWND(hwnd),buf,300)
    return _exe(W.HWND(hwnd))[0].removesuffix(".exe"),buf.value

def ui_elements(hwnd,limit=120,budget=2.5,max_depth=14):
    """Operable controls of an app window via UI Automation: names, types and
    physical bounds. Reads labels only, never field contents or passwords."""
    if not WIN or not hwnd: return []
    import uiautomation as auto
    out=[]; t0=time.monotonic()
    with auto.UIAutomationInitializerInThread():
        root=auto.ControlFromHandle(hwnd)
        if root is None: return []
        for c,_ in auto.WalkControl(root,includeTop=False,maxDepth=max_depth):
            if len(out)>=limit or time.monotonic()-t0>budget: break
            try:
                kind=INTERACTIVE.get(c.ControlTypeName)
                if not kind or c.IsOffscreen: continue
                r=c.BoundingRectangle
                if r.width()<4 or r.height()<4: continue
                name=" ".join((c.Name or c.AutomationId or c.HelpText or "").split())[:80]
                if not name and kind not in ("Edit","Document","ComboBox"): continue
                state=[] if c.IsEnabled else ["disabled"]
                if kind in ("CheckBox","Radio","Tab","ListItem","TreeItem"):
                    try:
                        tp=c.GetTogglePattern() if kind=="CheckBox" else None
                        if tp: state.append("on" if tp.ToggleState==1 else "off")
                        sp=c.GetSelectionItemPattern() if kind!="CheckBox" else None
                        if sp and sp.IsSelected: state.append("selected")
                    except Exception: pass
                out.append(dict(id=len(out)+1,type=kind,name=name,state=",".join(state),
                                center=((r.left+r.right)//2,(r.top+r.bottom)//2),rect=(r.left,r.top,r.right,r.bottom)))
            except Exception: continue
    return out

# UI Automation control type ids for find_controls (ControlTypeProperty values).
CONTROL_TYPES={50000:"Button",50031:"Button",50011:"MenuItem",50010:"MenuBar",50019:"Tab",50007:"ListItem",50024:"TreeItem",
               50002:"CheckBox",50013:"Radio",50003:"ComboBox",50004:"Edit",50005:"Link",50015:"Slider",50016:"Spinner",
               50029:"Row",50035:"Header",50006:"Image",50021:"Toolbar"}
BROWSERS=("chrome","msedge","firefox","brave","opera","vivaldi","arc","zen","librewolf","waterfox","floorp","thorium","iexplore")

def find_controls(hwnd,limit=600,timeout=3.0):
    """Every visible, named control of an app window, in one UI Automation
    query rather than a walk, so controls deep inside web pages (a video
    player's buttons) are found too. Reads names only, never field contents.
    Falls back to walking the tree if the query isn't possible."""
    if not WIN or not hwnd: return []
    import uiautomation as auto
    with auto.UIAutomationInitializerInThread():
        try:
            found=_find_all(auto,hwnd,limit,timeout)
            if found is not None: return found
        except Exception: pass
    return ui_elements(hwnd,limit=min(limit,200),budget=timeout,max_depth=40)

def _find_all(auto,hwnd,limit,timeout):
    client=auto._AutomationClient.instance(); uia=client.IUIAutomation
    root=auto.ControlFromHandle(hwnd)
    if root is None: return None
    win=W.RECT(); u.GetWindowRect(W.HWND(hwnd),C.byref(win))
    cond=None
    for t in CONTROL_TYPES:
        c=uia.CreatePropertyCondition(30003,t)                                # ControlType
        cond=c if cond is None else uia.CreateOrCondition(cond,c)
    cond=uia.CreateAndCondition(cond,uia.CreatePropertyCondition(30022,False))   # IsOffscreen = false
    req=uia.CreateCacheRequest()
    for pid in (30005,30003,30001,30010,30011):   # Name, ControlType, BoundingRectangle, IsEnabled, AutomationId
        req.AddProperty(pid)
    old=None
    try:   # don't let a hung app hold Nebula up for UI Automation's default 20 s
        u2=uia.QueryInterface(client.UIAutomationCore.IUIAutomation2); old=(u2.TransactionTimeout,u2.ConnectionTimeout)
        u2.TransactionTimeout=int(timeout*1000); u2.ConnectionTimeout=2000
    except Exception: u2=None
    try: found=root.Element.FindAllBuildCache(4,cond,req)                  # TreeScope_Descendants
    finally:
        if u2 is not None and old:
            try: u2.TransactionTimeout,u2.ConnectionTimeout=old
            except Exception: pass
    if not found: return []
    out=[]
    for i in range(min(found.Length,4000)):
        if len(out)>=limit: break
        try:
            e=found.GetElement(i)
            kind=CONTROL_TYPES.get(e.CachedControlType)
            r=e.CachedBoundingRectangle; l,t,rt,b=r.left,r.top,r.right,r.bottom
            if not kind or rt-l<4 or b-t<4: continue
            if rt<=win.left or l>=win.right or b<=win.top or t>=win.bottom: continue   # scrolled out of the window
            name=" ".join((e.CachedName or e.CachedAutomationId or "").split())[:80]
            if not name and kind not in ("Edit","ComboBox"): continue
            out.append(dict(id=len(out)+1,type=kind,name=name,state="" if e.CachedIsEnabled else "disabled",
                            center=((l+rt)//2,(t+b)//2),rect=(l,t,rt,b)))
        except Exception: continue
    return out

# -------------------------------------------------------------- microphone ---

class _WAVEFORMATEX(C.Structure):
    _fields_=[("wFormatTag",W.WORD),("nChannels",W.WORD),("nSamplesPerSec",W.DWORD),("nAvgBytesPerSec",W.DWORD),
              ("nBlockAlign",W.WORD),("wBitsPerSample",W.WORD),("cbSize",W.WORD)]
class _WAVEHDR(C.Structure):
    _fields_=[("lpData",C.c_void_p),("dwBufferLength",W.DWORD),("dwBytesRecorded",W.DWORD),("dwUser",C.c_size_t),
              ("dwFlags",W.DWORD),("dwLoops",W.DWORD),("lpNext",C.c_void_p),("reserved",C.c_size_t)]

MIC_ERRORS={2:"No microphone was found.",4:"The microphone is in use by another app.",
            6:"Windows didn't let Nebula use the microphone. Check Settings → Privacy & security → Microphone."}

class Microphone:
    """Default microphone as 16 kHz mono 16-bit PCM through winmm, polled in
    100 ms chunks. Records only between start() and stop()."""
    RATE=16000; CHUNK=3200; BUFFERS=8
    def __init__(self):
        if not WIN: raise RuntimeError("Voice input needs Windows.")
        self.wm=C.WinDLL("winmm"); self.h=W.HANDLE(); self.hdrs=[]; self.bufs=[]; self.next=0; self.open=False
    def _ok(self,code,what):
        if code: raise RuntimeError(MIC_ERRORS.get(code,f"The microphone failed ({what}, error {code})."))
    def start(self):
        f=_WAVEFORMATEX(1,1,self.RATE,self.RATE*2,2,16,0); wm=self.wm; size=C.sizeof(_WAVEHDR)
        self._ok(wm.waveInOpen(C.byref(self.h),W.UINT(0xFFFFFFFF),C.byref(f),C.c_size_t(0),C.c_size_t(0),W.DWORD(0)),"open")
        self.open=True
        for _ in range(self.BUFFERS):
            b=C.create_string_buffer(self.CHUNK); h=_WAVEHDR(C.cast(b,C.c_void_p),self.CHUNK,0,0,0,0,None,0)
            self._ok(wm.waveInPrepareHeader(self.h,C.byref(h),size),"prepare"); self._ok(wm.waveInAddBuffer(self.h,C.byref(h),size),"queue")
            self.bufs.append(b); self.hdrs.append(h)
        self._ok(wm.waveInStart(self.h),"start")
    def read(self):
        """Completed chunks since the last call, in order."""
        out=[]; size=C.sizeof(_WAVEHDR)
        for _ in range(self.BUFFERS):
            h=self.hdrs[self.next]
            if not h.dwFlags & 1: break      # WHDR_DONE
            out.append(C.string_at(h.lpData,h.dwBytesRecorded)); h.dwFlags&=~1; h.dwBytesRecorded=0
            self.wm.waveInAddBuffer(self.h,C.byref(h),size); self.next=(self.next+1)%self.BUFFERS
        return out
    def stop(self):
        if not self.open: return
        self.open=False; size=C.sizeof(_WAVEHDR)
        try:
            self.wm.waveInReset(self.h)
            for h in self.hdrs: self.wm.waveInUnprepareHeader(self.h,C.byref(h),size)
        finally: self.wm.waveInClose(self.h)

# ------------------------------------------------------------ voice reply ---

class WavePlayer:
    """Plays mono float samples through winmm's waveOut on the default output.
    stop() cuts playback off at once; close() releases the device."""
    def __init__(self,rate):
        if not WIN: raise RuntimeError("Speech playback needs Windows.")
        self.wm=C.WinDLL("winmm"); self.rate=int(rate); self.h=W.HANDLE(); self.open=False; self.hdr=None; self.buf=None
    def _open(self):
        if self.open: return
        f=_WAVEFORMATEX(1,1,self.rate,self.rate*2,2,16,0)
        code=self.wm.waveOutOpen(C.byref(self.h),W.UINT(0xFFFFFFFF),C.byref(f),C.c_size_t(0),C.c_size_t(0),W.DWORD(0))
        if code: raise RuntimeError(f"Nebula couldn't open your speakers (error {code}).")
        self.open=True
    def play(self,samples):
        import numpy as np
        self._release(); self._open()
        data=(np.clip(samples,-1,1)*32767).astype("<i2").tobytes()
        if not data: return
        size=C.sizeof(_WAVEHDR); self.buf=C.create_string_buffer(data,len(data))
        self.hdr=_WAVEHDR(C.cast(self.buf,C.c_void_p),len(data),0,0,0,0,None,0)
        self.wm.waveOutPrepareHeader(self.h,C.byref(self.hdr),size); self.wm.waveOutWrite(self.h,C.byref(self.hdr),size)
    def playing(self):
        h=self.hdr
        return bool(h is not None and not h.dwFlags & 1)    # WHDR_DONE
    def _release(self):
        if self.hdr is not None and self.open:
            self.wm.waveOutUnprepareHeader(self.h,C.byref(self.hdr),C.sizeof(_WAVEHDR))
        self.hdr=None; self.buf=None
    def stop(self):
        if self.open: self.wm.waveOutReset(self.h)
        self._release()
    def close(self):
        """Let go of the device between replies, so a newly plugged-in headset is used next time."""
        self.stop()
        if self.open: self.wm.waveOutClose(self.h); self.open=False


class Speaker:
    """Windows' built-in text-to-speech (SAPI): offline, free, no API quota."""
    def __init__(self): self.v=None; self.ok=WIN
    def _voice(self):
        if self.v is None:
            import comtypes.client
            self.v=comtypes.client.CreateObject("SAPI.SpVoice",dynamic=True)
        return self.v
    def voices(self):
        if not WIN: return []
        try:
            tokens=self._voice().GetVoices(); return [tokens.Item(i).GetDescription() for i in range(tokens.Count)]
        except Exception: return []
    def speak(self,text,voice="",rate=0):
        """Speak asynchronously, replacing anything already being said."""
        if not WIN or not text: return
        try:
            v=self._voice()
            if voice:
                tokens=v.GetVoices()
                for i in range(tokens.Count):
                    if tokens.Item(i).GetDescription()==voice: v.Voice=tokens.Item(i); break
            v.Rate=max(-10,min(10,int(rate))); v.Speak(text,1|2|16)   # async | purge | plain text
        except Exception: self.ok=False
    def speaking(self):
        if not WIN or self.v is None: return False
        try: return self.v.Status.RunningState==2
        except Exception: return False
    def stop(self):
        if WIN and self.v is not None:
            try: self.v.Speak("",1|2)
            except Exception: pass
