"""Pure rules for plans, cursor animation, and taskbar geometry."""
import json, math, re, struct
from dataclasses import dataclass

VISION="qwen/qwen3.8-27b"
TEXT=("openai/gpt-oss-20b","openai/gpt-oss-120b")
@dataclass(frozen=True)
class Step:
    text: str
    point: tuple | None = None
    action: object = None
@dataclass(frozen=True)
class Plan:
    steps: tuple
    code: str = ""
    language: str = ""

def choose_model(available,vision):
    return next((m for m in ((VISION,) if vision else (*TEXT,VISION)) if m in available),None)

def normalized(v):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=1000:
        raise ValueError("Invalid coordinate")
    return v/1000

def parse_plan(raw,boxes=(),vision=False):
    if not isinstance(raw,str) or len(raw)>100000: raise ValueError("Invalid response")
    raw=raw.strip()
    fence=chr(96)*3
    if raw.startswith(fence) and raw.endswith(fence): raw=raw.split("\n",1)[-1][:-3].strip()
    data=json.loads(raw)
    if not isinstance(data,dict) or not isinstance(data.get("steps"),list): raise ValueError("Missing response steps")
    index={str(b["id"]):b for b in boxes}
    steps=[]
    for s in data["steps"][:6]:
        if not isinstance(s,dict) or not isinstance(s.get("text"),str) or not s["text"].strip(): continue
        point=None
        if vision:
            t=index.get(str(s.get("target_id")),s)
            try: point=(normalized(t.get("x")),normalized(t.get("y")))
            except ValueError: pass
        steps.append(Step(s["text"].strip()[:900],point,parse_action(s,point)))
    if not steps: raise ValueError("Empty response")
    code=data.get("code",""); lang=data.get("language","")
    return Plan(tuple(steps),code[:30000] if isinstance(code,str) else "",lang[:40] if isinstance(lang,str) else "")

def duration(distance,speed):
    return round(max(240,min(2400,distance/max(150,speed)*1000)))

def screen_point(p,rect):
    x,y,w,h=rect
    return round(x+p[0]*max(0,w-1)),round(y+p[1]*max(0,h-1))

def inside(a,b):
    return a[0]>=b[0] and a[1]>=b[1] and a[2]<=b[2] and a[3]<=b[3] and a[2]>a[0] and a[3]>a[1]

def valid_search(rect,bar):
    if not rect or not bar or not inside(rect,bar): return False
    w,h=rect[2]-rect[0],rect[3]-rect[1]
    return 28<=w<=1200 and 20<=h<=200 and w>=h*.65

def riff(data):
    pos=0
    while pos+8<=len(data):
        tag,n=struct.unpack_from("<4sI",data,pos); start=pos+8
        if start+n>len(data): raise ValueError("Truncated cursor")
        yield tag,data[start:start+n]
        pos=start+n+(n&1)

def ani_frames(data):
    if len(data)<12 or data[:4]!=b"RIFF" or data[8:12]!=b"ACON": raise ValueError("Not an ANI cursor")
    end=struct.unpack_from("<I",data,4)[0]+8
    if end>len(data): raise ValueError("Truncated ANI")
    frames=[]; seq=[]; rates=[]; default=6
    for tag,p in riff(data[12:end]):
        if tag==b"anih" and len(p)>=36: default=struct.unpack_from("<9I",p)[7] or 6
        elif tag in (b"rate",b"seq "):
            vals=[n[0] for n in struct.iter_unpack("<I",p[:len(p)//4*4])]
            if tag==b"rate": rates=vals
            else: seq=vals
        elif tag==b"LIST" and p[:4]==b"fram": frames.extend(v for t,v in riff(p[4:]) if t==b"icon")
    order=seq or list(range(len(frames)))
    if not frames or len(frames)>512 or len(order)>1024 or any(i>=len(frames) for i in order): raise ValueError("Invalid ANI frames")
    return [(frames[i],max(16,min(10000,round((rates[j] if j<len(rates) and rates[j] else default)*1000/60)))) for j,i in enumerate(order)]

def logical_cover(rect,origin,dpr):
    """Outward-round physical edges to cover native control at fractional DPI."""
    if dpr<=0: raise ValueError("Invalid display scale")
    x,y=origin
    l=x+math.floor((rect[0]-x)/dpr); t=y+math.floor((rect[1]-y)/dpr)
    r=x+math.ceil((rect[2]-x)/dpr); b=y+math.ceil((rect[3]-y)/dpr)
    return l,t,max(1,r-l),max(1,b-t)

def pill_height(h):
    """Visible height of the adopted search pill inside a taskbar slot of
    height h: slim and centred, like the native box, never touching the
    screen edge."""
    if h<=30: return max(1,h-2)
    return int(min(34,max(26,round(h*.68))))

def covers(rect,monitor,slack=2):
    """True if rect spans the whole monitor (a full-screen overlay)."""
    if not rect or not monitor: return False
    return rect[0]<=monitor[0]+slack and rect[1]<=monitor[1]+slack and rect[2]>=monitor[2]-slack and rect[3]>=monitor[3]-slack

def search_mode(width):
    return "compact" if width<128 else "inline"

# ---------------------------------------------------------------- taskbar ---

def shift_rect(rect,old_origin,new_origin):
    """Move a rect captured relative to the taskbar so it follows the taskbar
    while it slides (auto-hide) or after it is moved."""
    dx,dy=new_origin[0]-old_origin[0],new_origin[1]-old_origin[1]
    return rect[0]+dx,rect[1]+dy,rect[2]+dx,rect[3]+dy

def intersect(a,b):
    l,t,r,bt=max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3])
    return (l,t,r,bt) if r>l and bt>t else None

def visible_fraction(rect,monitor):
    """0..1 share of rect area that lies on the monitor."""
    if not rect or not monitor: return 1.0
    i=intersect(rect,monitor)
    area=max(1,(rect[2]-rect[0])*(rect[3]-rect[1]))
    return 0.0 if not i else (i[2]-i[0])*(i[3]-i[1])/area

def physical_point(p,rect,dpr):
    """Map a 0..1 point on a captured monitor to physical (SendInput) pixels.
    Qt keeps a screen's native origin and scales only its size."""
    x,y,w,h=rect
    return round(x+p[0]*max(0,w*dpr-1)),round(y+p[1]*max(0,h*dpr-1))

# --------------------------------------------------------------- actions ---

@dataclass(frozen=True)
class Action:
    kind: str
    value: object = None

POINTER_ACTIONS=("click","double_click","right_click","scroll")
ACTIONS=POINTER_ACTIONS+("type","key","launch","wait")
MAX_ACTIONS=6
MAX_TYPED=2000
_ACT=r"(click|double[- ]?click|right[- ]?click|tap|press|hit|type|write|enter|fill|paste|select|scroll|open|launch|start|run|close|submit|toggle|check|uncheck|do it|go ahead)"
_ASKING=r"^(how|where|what|why|which|when|who|is|are|does|do|should|could i|can i|will)\b"
def wants_action(prompt):
    """True only when the user explicitly asks Nebula to act (click/type/...).
    Questions like 'where do I click?' stay point-and-explain."""
    if not isinstance(prompt,str): return False
    s=" ".join(prompt.lower().split())
    if not re.search(r"\b"+_ACT+r"\b",s): return False
    if re.match(_ASKING,s) and not re.search(r"\b(for me|you)\b",s): return False
    if re.match(r"^(how (do|can|should|would) i|how to|where (do|can|should) i|what do i)\b",s): return False
    return True

KEYS=dict(enter=0x0D,return_=0x0D,tab=0x09,escape=0x1B,esc=0x1B,backspace=0x08,delete=0x2E,del_=0x2E,space=0x20,
          up=0x26,down=0x28,left=0x25,right=0x27,home=0x24,end=0x23,pageup=0x21,pagedown=0x22,insert=0x2D,
          ctrl=0x11,control=0x11,shift=0x10,alt=0x12,**{f"f{i}":0x6F+i for i in range(1,13)})
MODS=(0x11,0x10,0x12)
def parse_keys(combo):
    """'ctrl+shift+t' -> [VK...]. Windows-key combos are refused."""
    if not isinstance(combo,str) or not 0<len(combo)<=40: raise ValueError("Invalid key")
    out=[]
    for part in combo.lower().replace(" ","").split("+"):
        if part in ("win","windows","meta","super","cmd","lwin","rwin"): raise ValueError("Windows key is not allowed")
        if part in ("return","del"): part+="_"
        if part in KEYS: vk=KEYS[part]
        elif len(part)==1 and part.isalnum(): vk=ord(part.upper())
        else: raise ValueError("Unknown key "+part)
        out.append(vk)
    if not out or all(v in MODS for v in out): raise ValueError("Invalid key")
    return out

def parse_action(s,point):
    kind=s.get("action")
    if not isinstance(kind,str): return None
    kind=kind.strip().lower().replace("-","_").replace(" ","_")
    if kind not in ACTIONS: return None
    v=s.get("value")
    if kind in ("click","double_click","right_click"): return Action(kind) if point else None
    if kind=="scroll":
        try: n=int(v)
        except (TypeError,ValueError): n=-3
        return Action(kind,max(-15,min(15,n or -3)))
    if kind=="type": return Action(kind,v[:MAX_TYPED]) if isinstance(v,str) and v else None
    if kind=="key":
        try: parse_keys(v); return Action(kind,v.lower())
        except ValueError: return None
    if kind=="launch": return Action(kind,v.strip()[:120]) if isinstance(v,str) and v.strip() else None
    if kind=="wait":
        try: return Action(kind,max(100,min(3000,int(v))))
        except (TypeError,ValueError): return Action(kind,600)

def allowed_actions(plan,allow):
    """Drop every action unless the user explicitly asked, and cap volume."""
    out=[]; n=0
    for s in plan.steps:
        if s.action and allow and n<MAX_ACTIONS: out.append(s); n+=1
        else: out.append(Step(s.text,s.point))
    return Plan(tuple(out),plan.code,plan.language)

# ----------------------------------------------------------- smart search ---

QUESTION=("how","what","why","where","when","who","which","whats","what's","can","could","should","would","is","are",
          "do","does","explain","help","tell","write","make","create","summarize","summarise","translate","fix",
          "draft","generate","describe","compare","show","teach","give","find","list","plan","rewrite","click",
          "type","press","fill","scroll","select","please","hey","hi","hello")
OPEN=("open","launch","start","run")
SETTINGS=(("Wi-Fi","ms-settings:network-wifi","wifi wireless internet network"),
          ("Bluetooth & devices","ms-settings:bluetooth","bluetooth devices headphones mouse"),
          ("Display","ms-settings:display","display screen resolution brightness scale monitor"),
          ("Night light","ms-settings:nightlight","night light blue light"),
          ("Sound","ms-settings:sound","sound audio volume speaker microphone"),
          ("Notifications","ms-settings:notifications","notifications alerts"),
          ("Focus","ms-settings:focus","focus do not disturb"),
          ("Power & battery","ms-settings:powersleep","power battery sleep"),
          ("Storage","ms-settings:storagesense","storage disk space"),
          ("Taskbar","ms-settings:taskbar","taskbar search auto hide"),
          ("Personalization","ms-settings:personalization","personalization theme colors"),
          ("Background","ms-settings:personalization-background","background wallpaper"),
          ("Colors & dark mode","ms-settings:colors","colors dark mode light mode accent"),
          ("Installed apps","ms-settings:appsfeatures","apps uninstall installed programs"),
          ("Default apps","ms-settings:defaultapps","default apps browser"),
          ("Startup apps","ms-settings:startupapps","startup apps"),
          ("Mouse","ms-settings:mousetouchpad","mouse cursor pointer"),
          ("Keyboard","ms-settings:keyboard","keyboard typing"),
          ("Date & time","ms-settings:dateandtime","date time clock timezone"),
          ("Language & region","ms-settings:regionlanguage","language region"),
          ("Windows Update","ms-settings:windowsupdate","update windows update upgrade"),
          ("Privacy & security","ms-settings:privacy","privacy security permissions"),
          ("Accounts","ms-settings:yourinfo","account profile user"),
          ("Printers & scanners","ms-settings:printers","printer scanner print"),
          ("VPN","ms-settings:network-vpn","vpn"),
          ("About this PC","ms-settings:about","about pc system specs"))

def match_score(query,name):
    """0..100: how well a typed query matches a name (prefix > word > initials > substring > fuzzy)."""
    q=" ".join(str(query).lower().split()); n=str(name).lower()
    if not q or not n: return 0
    if n==q: return 100
    if n.startswith(q): return 94-min(10,(len(n)-len(q))//4)
    words=[w for w in re.split(r"[\s\-_.()&]+",n) if w]
    if any(w.startswith(q) for w in words): return 80-min(8,(len(n)-len(q))//6)
    if len(q)>=2 and "".join(w[0] for w in words).startswith(q.replace(" ","")): return 72
    if q in n: return 62
    i=gap=0
    for ch in n:
        if i<len(q) and ch==q[i]: i+=1
        elif i: gap+=1
    if i==len(q) and len(q)>=3: return max(15,45-gap*2)
    return 0

_CALC=re.compile(r"^[\d\s.+\-*/%^()x×÷,]+$")
def calc(query):
    """Safe arithmetic for the search bar. Returns a display string or None."""
    import ast,operator as o
    s=query.strip().rstrip("=").replace("×","*").replace("÷","/").replace("^","**").replace(",","")
    s=re.sub(r"(?<=\d)\s*x\s*(?=\d)","*",s)
    if not s or not _CALC.match(s) or not re.search(r"\d\s*[-+*/%]",s) or len(s)>120: return None
    ops={ast.Add:o.add,ast.Sub:o.sub,ast.Mult:o.mul,ast.Div:o.truediv,ast.Mod:o.mod,ast.Pow:o.pow,ast.USub:o.neg,ast.UAdd:o.pos}
    def ev(n):
        if isinstance(n,ast.Expression): return ev(n.body)
        if isinstance(n,ast.Constant) and type(n.value) in (int,float): return n.value
        if isinstance(n,ast.BinOp) and type(n.op) in ops:
            a,b=ev(n.left),ev(n.right)
            if isinstance(n.op,ast.Pow) and (abs(b)>64 or abs(a)>1e6): raise ValueError
            return ops[type(n.op)](a,b)
        if isinstance(n,ast.UnaryOp) and type(n.op) in ops: return ops[type(n.op)](ev(n.operand))
        raise ValueError
    try: v=ev(ast.parse(s,mode="eval"))
    except Exception: return None
    if isinstance(v,float):
        if not math.isfinite(v): return None
        v=round(v,10)
        if v.is_integer() and abs(v)<1e15: v=int(v)
    return f"{v:,}" if isinstance(v,int) else f"{v:,.10g}"

def classify(query):
    """'calc', 'ask' (talk to Nebula) or 'search' (find apps/settings)."""
    q=" ".join(query.lower().split())
    if not q: return "search"
    if calc(q) is not None: return "calc"
    words=q.split()
    if q.endswith("?") or words[0].strip("?,.!") in QUESTION or len(words)>=4: return "ask"
    return "search"

@dataclass(frozen=True)
class Result:
    kind: str       # ask | app | setting | calc | web | windows
    title: str
    subtitle: str
    payload: object = None
    score: int = 0

def search_results(query,apps=(),limit=7):
    """Rank what the smart bar offers. apps: iterable of (name, launch_id)."""
    q=" ".join(str(query).split())
    if not q: return []
    kind=classify(q); out=[]
    target=q
    low=q.lower()
    for w in OPEN:
        if low.startswith(w+" ") and len(low)>len(w)+1: target=q[len(w)+1:]; break
    app_hits=sorted(((match_score(target,n),n,i) for n,i in apps),key=lambda t:(-t[0],len(t[1])))
    app_hits=[Result("app",n,"App",i,s) for s,n,i in app_hits if s>=40][:4]
    set_hits=[]
    for name,uri,words in SETTINGS:
        s=max(match_score(target,name),max((match_score(target,w) for w in words.split()),default=0)-8)
        if any(len(w)>=4 and w in words.split() for w in re.findall(r"[a-z-]+",low)): s=max(s,58)
        if s>=55: set_hits.append(Result("setting",name,"Settings",uri,s))
    set_hits=sorted(set_hits,key=lambda r:-r.score)[:2]
    ask=Result("ask",q,"Ask Nebula",q,0)
    web=Result("web",q,"Search the web",q,0)
    win=Result("windows",q,"Search files & more in Windows",q,0)
    explicit_open=target is not q and app_hits and app_hits[0].score>=72
    if kind=="calc": out=[Result("calc","= "+calc(q),q,calc(q),100),ask]
    elif explicit_open: out=[app_hits[0],ask,*app_hits[1:],*set_hits]
    elif kind=="ask": out=[ask,*[a for a in app_hits[:2] if a.score>=60],*set_hits[:1],web]
    elif app_hits and app_hits[0].score>=60: out=[*app_hits,*set_hits,ask,win,web]
    elif set_hits and set_hits[0].score>=60: out=[*set_hits,*app_hits,ask,win,web]
    else: out=[ask,*app_hits,*set_hits,win,web]
    return out[:limit]

# ------------------------------------------------------------- animation ---

def ease_in_out(t):
    t=max(0.0,min(1.0,t))
    return 4*t*t*t if t<.5 else 1-(-2*t+2)**3/2

def ease_out_back(t,s=1.70158):
    t=max(0.0,min(1.0,t))-1
    return 1+(s+1)*t*t*t+s*t*t

def ease_in(t):
    t=max(0.0,min(1.0,t)); return t*t*t

def arc_control(p0,p2,bend=.22):
    """Control point for a curved flight that bulges upward (screen y-)."""
    mx,my=(p0[0]+p2[0])/2,(p0[1]+p2[1])/2
    dx,dy=p2[0]-p0[0],p2[1]-p0[1]; d=math.hypot(dx,dy)
    if d<1: return (mx,my)
    nx,ny=-dy/d,dx/d
    if ny>0 or (ny==0 and nx>0): nx,ny=-nx,-ny
    k=min(d*bend,180)
    return (mx+nx*k,my+ny*k)

def bezier(p0,p1,p2,t):
    a=(1-t)*(1-t); b=2*(1-t)*t; c=t*t
    return (a*p0[0]+b*p1[0]+c*p2[0],a*p0[1]+b*p1[1]+c*p2[1])

# ------------------------------------------------------------ rate limits ---

def parse_wait(value):
    """Seconds from a Retry-After / Groq reset value: '12', '7.6s', '2m59.5s', '1h2m'."""
    if value is None: return None
    s=str(value).strip().lower()
    try: return max(0.0,float(s))
    except ValueError: pass
    parts=re.findall(r"(\d+(?:\.\d+)?)\s*(ms|h|m|s)",s)
    if not parts or "".join(n+u for n,u in parts)!=s.replace(" ",""): return None
    mult=dict(h=3600,m=60,s=1,ms=.001)
    return sum(float(n)*mult[u] for n,u in parts)

def fmt_wait(seconds):
    if seconds is None: return "a little while"
    s=max(1,math.ceil(seconds))
    if s<60: return f"{s}s"
    if s<3600: return f"{math.ceil(s/60)} min"
    h,m=divmod(math.ceil(s/60),60)
    return f"{h} h {m} min" if m else f"{h} h"

# ---------------------------------------------------------------- updates ---

def parse_version(tag):
    m=re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)",str(tag).strip())
    return tuple(int(x) for x in m.groups()) if m else None

@dataclass(frozen=True)
class Update:
    version: str
    installer: str
    checksums: str
    page: str
    notes: str = ""

def pick_update(releases,current,skipped=""):
    """Newest published release (pre-releases count: Nebula ships them) that is
    newer than `current` and carries the Windows installer."""
    cur=parse_version(current) or (0,0,0); best=None
    for r in releases if isinstance(releases,list) else []:
        if not isinstance(r,dict) or r.get("draft"): continue
        v=parse_version(r.get("tag_name",""))
        if not v or v<=cur or (best and v<=best[0]): continue
        assets={a.get("name"):a.get("browser_download_url") for a in r.get("assets") or [] if isinstance(a,dict)}
        setup=assets.get("NebulaDesk-Setup-x64.exe"); sums=assets.get("SHA256SUMS.txt")
        if not (setup and sums and str(setup).startswith("https://github.com/")): continue
        best=(v,Update("%d.%d.%d"%v,setup,sums,str(r.get("html_url") or ""),str(r.get("body") or "")[:4000]))
    if not best or best[1].version==str(skipped).lstrip("v"): return None
    return best[1]

def checksum_for(sums_text,name):
    for line in str(sums_text).splitlines():
        parts=line.strip().split()
        if len(parts)==2 and parts[1].lstrip("*")==name and re.fullmatch(r"[0-9a-fA-F]{64}",parts[0]): return parts[0].lower()
    return None
