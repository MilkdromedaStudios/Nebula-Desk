import json, os, re, sys, subprocess
from pathlib import Path
ROOT=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"NebulaDesk"
CONFIG=ROOT/"settings.json"
CURSOR_SIZE=30
DEFAULT=dict(screen=False,ocr=True,actions=True,web=True,controls=True,learn=True,voice=True,voice_send=True,voice_lang="",talk="voice",tts_voice="",tts_rate=0,updates=True,skipped_version="",cursor_path="",trail=True,pet_mode=True,pet_return=True,pet_linger=8,reduce_motion=False,cursor_style="nebula",cursor_fill="#8b5cf6",cursor_outline="#ffffff",size=CURSOR_SIZE,speed=900,width=280,mode="auto",offset=None,startup=False,prev_searchbox=None,provider="groq",providers=[],
             guide=True,draw=True,autopilot=3,screens="focus",reply_style="balanced",dictation=True,dictate_polish=False,
             pet_home="cursor",memory=True,memory_auto=True,email_app="default",calendar_app="default",notion_parent="",tour_seen="",
             agent_notify=True,usage_warn=True,vision_asked=False,defaults=2)
DEFAULTS_VERSION=2   # bump when a default changes and existing installs should get it once
CHOICES=dict(screens=("focus","all"),reply_style=("brief","balanced","detailed"),pet_home=("bar","cursor"),
             email_app=("default","gmail","outlook"),calendar_app=("default","google","outlook"))
def load():
    try:
        d=json.loads(CONFIG.read_text(encoding="utf-8"))
        if not isinstance(d,dict): return DEFAULT.copy()
        c=DEFAULT|d
        if "cursor_style" not in d and not d.get("cursor_path") and d.get("size")==38:
            c["size"]=CURSOR_SIZE   # migrate the original built-in cursor default
        old=d.get("defaults") if isinstance(d.get("defaults"),int) and not isinstance(d.get("defaults"),bool) else 1
        if old<2: c["pet_home"]="cursor"   # 0.13: the companion follows the mouse, for everyone, once
        c["defaults"]=DEFAULTS_VERSION
        for k,lo,hi in (("size",20,100),("speed",150,2500),("width",150,500),("pet_linger",0,120)):
            c[k]=max(lo,min(hi,int(c[k])))
        if c["mode"] not in ("auto","manual","floating"): c["mode"]="auto"
        if c["offset"] is not None: c["offset"]=int(c["offset"])
        for k in ("screen","ocr","startup","actions","updates","trail","pet_mode","pet_return","reduce_motion","web","controls","learn","voice","voice_send",
                  "guide","draw","dictation","dictate_polish","memory","memory_auto","agent_notify","usage_warn","vision_asked"): c[k]=c[k] is True
        c["autopilot"]=max(0,min(6,int(c["autopilot"]))) if isinstance(c["autopilot"],(int,float)) and not isinstance(c["autopilot"],bool) else DEFAULT["autopilot"]
        for k,ok in CHOICES.items():
            if c[k] not in ok: c[k]=DEFAULT[k]
        for k,n in (("notion_parent",300),("tour_seen",20)):
            if not isinstance(c[k],str) or len(c[k])>n: c[k]=""
        if not isinstance(c["skipped_version"],str): c["skipped_version"]=""
        if not isinstance(c["prev_searchbox"],int) or isinstance(c["prev_searchbox"],bool): c["prev_searchbox"]=None
        if not isinstance(c["cursor_path"],str): c["cursor_path"]=""
        if not isinstance(c["voice_lang"],str) or len(c["voice_lang"])>3: c["voice_lang"]=""
        if c["talk"] not in ("off","voice","always"): c["talk"]="voice"
        if not isinstance(c["tts_voice"],str): c["tts_voice"]=""
        if c["cursor_style"] not in ("nebula","white","black","custom"): c["cursor_style"]="nebula"
        for k in ("cursor_fill","cursor_outline"):
            if not isinstance(c[k],str) or not re.fullmatch(r"#[0-9a-fA-F]{6}",c[k]): c[k]=DEFAULT[k]
        if not isinstance(c["provider"],str) or not re.fullmatch(r"[a-z0-9-]{1,40}",c["provider"]): c["provider"]="groq"
        if not isinstance(c["providers"],list): c["providers"]=[]
        c["tts_rate"]=max(-5,min(5,int(c["tts_rate"]))) if isinstance(c["tts_rate"],(int,float)) and not isinstance(c["tts_rate"],bool) else 0
        return c
    except (OSError,ValueError,TypeError): return DEFAULT.copy()
def save(c):
    ROOT.mkdir(parents=True,exist_ok=True)
    t=CONFIG.with_suffix(".tmp"); t.write_text(json.dumps(c,indent=2),encoding="utf-8"); t.replace(CONFIG)
KEYFILE=ROOT/"groq.key"

def _keyfile(pid):
    return KEYFILE if pid=="groq" else ROOT/"keys"/f"{pid}.key"
def _account(pid):
    return "groq" if pid=="groq" else f"api:{pid}"
def _pid(pid):
    if not re.fullmatch(r"[a-z0-9-]{1,40}",pid or ""): raise ValueError("bad provider id")
    return pid

def _dpapi(data,protect):
    """Windows DPAPI: encrypt/decrypt bytes for the current Windows user only."""
    import ctypes as C
    from ctypes import wintypes as W
    class BLOB(C.Structure): _fields_=[("cbData",W.DWORD),("pbData",C.POINTER(C.c_char))]
    buf=C.create_string_buffer(data,len(data)); inp=BLOB(len(data),C.cast(buf,C.POINTER(C.c_char))); out=BLOB()
    fn=C.windll.crypt32.CryptProtectData if protect else C.windll.crypt32.CryptUnprotectData
    entropy=b"NebulaDesk"; eb=C.create_string_buffer(entropy,len(entropy)); ent=BLOB(len(entropy),C.cast(eb,C.POINTER(C.c_char)))
    if protect: ok=fn(C.byref(inp),"Nebula Desk Groq key",C.byref(ent),None,None,0x1,C.byref(out))
    else: ok=fn(C.byref(inp),None,C.byref(ent),None,None,0x1,C.byref(out))
    if not ok: raise OSError("Windows could not "+("protect" if protect else "read")+" the saved key")
    try: return C.string_at(out.pbData,out.cbData)
    finally: C.windll.kernel32.LocalFree(out.pbData)

def get_key(pid="groq"):
    """Saved API key for a provider: DPAPI file first, then Windows Credential Manager."""
    pid=_pid(pid); f=_keyfile(pid)
    try:
        if sys.platform=="win32" and f.exists():
            k=_dpapi(f.read_bytes(),False).decode("utf-8")
            if k: return k
    except Exception: pass
    try:
        import keyring
        return keyring.get_password("NebulaDesk",_account(pid)) or ""
    except Exception: return ""

def set_key(value,pid="groq"):
    """Persist the key so it survives restarts and updates. Raises only if no
    store worked at all."""
    value=(value or "").strip(); stored=False; err=None; pid=_pid(pid); f=_keyfile(pid)
    if sys.platform=="win32":
        try:
            f.parent.mkdir(parents=True,exist_ok=True)
            if value:
                t=f.with_suffix(".tmp"); t.write_bytes(_dpapi(value.encode("utf-8"),True)); t.replace(f)
            elif f.exists(): f.unlink()
            stored=True
        except Exception as e: err=e
    try:
        import keyring
        if value: keyring.set_password("NebulaDesk",_account(pid),value)
        else:
            try: keyring.delete_password("NebulaDesk",_account(pid))
            except Exception: pass
        stored=True
    except Exception as e: err=err or e
    if not stored: raise RuntimeError(f"Couldn't save the API key: {err}")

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
