"""Supported Win32 window APIs; UIA discovery is best effort, no shell injection."""
import ctypes as C
from ctypes import wintypes as W
import sys
from .core import valid_search
if sys.platform=="win32":
    u=C.windll.user32; k=C.windll.kernel32
    u.FindWindowW.argtypes=[W.LPCWSTR,W.LPCWSTR]; u.FindWindowW.restype=W.HWND
    u.GetWindowRect.argtypes=[W.HWND,C.POINTER(W.RECT)]; u.GetWindowRect.restype=W.BOOL
    u.GetForegroundWindow.restype=W.HWND
    u.GetWindowThreadProcessId.argtypes=[W.HWND,C.POINTER(W.DWORD)]; u.GetWindowThreadProcessId.restype=W.DWORD
    k.OpenProcess.argtypes=[W.DWORD,W.BOOL,W.DWORD]; k.OpenProcess.restype=W.HANDLE
    k.QueryFullProcessImageNameW.argtypes=[W.HANDLE,W.DWORD,W.LPWSTR,C.POINTER(W.DWORD)]; k.QueryFullProcessImageNameW.restype=W.BOOL
    k.CloseHandle.argtypes=[W.HANDLE]
    u.RegisterHotKey.argtypes=[W.HWND,C.c_int,W.UINT,W.UINT]; u.RegisterHotKey.restype=W.BOOL
    u.UnregisterHotKey.argtypes=[W.HWND,C.c_int]
    u.SetWindowPos.argtypes=[W.HWND,W.HWND,C.c_int,C.c_int,C.c_int,C.c_int,W.UINT]; u.SetWindowPos.restype=W.BOOL
def keep_above(hwnd):
    # HWND_TOPMOST + SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE.
    # No key hooks or input injection.
    if sys.platform=="win32": u.SetWindowPos(hwnd,W.HWND(-1),0,0,0,0,0x0013)
def taskbar():
    if sys.platform!="win32": return None
    h=u.FindWindowW("Shell_TrayWnd",None); r=W.RECT()
    return (r.left,r.top,r.right,r.bottom) if h and u.GetWindowRect(h,C.byref(r)) else None
def search_rect():
    if sys.platform!="win32": return None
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
def shell_search_active():
    if sys.platform!="win32": return False
    h=u.GetForegroundWindow(); pid=W.DWORD()
    if not h or not u.GetWindowThreadProcessId(h,C.byref(pid)): return False
    ph=k.OpenProcess(0x1000,False,pid.value)
    if not ph: return False
    try:
        buf=C.create_unicode_buffer(2048); n=W.DWORD(len(buf))
        if not k.QueryFullProcessImageNameW(ph,0,buf,C.byref(n)): return False
        name=buf.value.rsplit("\\",1)[-1].lower()
        return name in ("startmenuexperiencehost.exe","searchhost.exe","searchapp.exe","searchui.exe")
    finally: k.CloseHandle(ph)
def register(hwnd):
    return bool(u.RegisterHotKey(int(hwnd),0x4E42,0x0002|0x0004|0x4000,0x20))
def unregister(hwnd):
    u.UnregisterHotKey(int(hwnd),0x4E42)
