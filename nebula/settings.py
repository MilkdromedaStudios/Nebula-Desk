import json, os, sys, subprocess
from pathlib import Path
ROOT=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"NebulaDesk"
CONFIG=ROOT/"settings.json"
DEFAULT=dict(screen=False,ocr=True,actions=True,cursor_path="",size=38,speed=900,width=280,mode="auto",offset=None,startup=False,prev_searchbox=None)
def load():
    try:
        d=json.loads(CONFIG.read_text(encoding="utf-8"))
        if not isinstance(d,dict): return DEFAULT.copy()
        c=DEFAULT|d
        for k,lo,hi in (("size",20,100),("speed",150,2500),("width",150,500)):
            c[k]=max(lo,min(hi,int(c[k])))
        if c["mode"] not in ("auto","manual","floating"): c["mode"]="auto"
        if c["offset"] is not None: c["offset"]=int(c["offset"])
        for k in ("screen","ocr","startup","actions"): c[k]=c[k] is True
        if not isinstance(c["prev_searchbox"],int) or isinstance(c["prev_searchbox"],bool): c["prev_searchbox"]=None
        if not isinstance(c["cursor_path"],str): c["cursor_path"]=""
        return c
    except (OSError,ValueError,TypeError): return DEFAULT.copy()
def save(c):
    ROOT.mkdir(parents=True,exist_ok=True)
    t=CONFIG.with_suffix(".tmp"); t.write_text(json.dumps(c,indent=2),encoding="utf-8"); t.replace(CONFIG)
def get_key():
    try:
        import keyring
        return keyring.get_password("NebulaDesk","groq") or ""
    except Exception: return ""
def set_key(value):
    import keyring
    if value: keyring.set_password("NebulaDesk","groq",value)
    else:
        try: keyring.delete_password("NebulaDesk","groq")
        except keyring.errors.PasswordDeleteError: pass
def startup(enabled):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Run",0,winreg.KEY_SET_VALUE) as k:
        if enabled:
            exe=Path(sys.executable)
            if not getattr(sys,"frozen",False) and exe.with_name("pythonw.exe").exists(): exe=exe.with_name("pythonw.exe")
            args=[str(exe)] if getattr(sys,"frozen",False) else [str(exe),str(Path(__file__).resolve().parents[1]/"main.py")]
            winreg.SetValueEx(k,"NebulaDesk",0,winreg.REG_SZ,subprocess.list2cmdline(args))
        else:
            try: winreg.DeleteValue(k,"NebulaDesk")
            except FileNotFoundError: pass
