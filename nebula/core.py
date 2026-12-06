"""Pure rules for plans, cursor animation, and taskbar geometry."""
import json, math, re, struct
from dataclasses import dataclass

VISION="qwen/qwen3.8-27b"
TEXT=("openai/gpt-oss-20b","openai/gpt-oss-120b")
@dataclass(frozen=True)
class Step:
    text: str
    point: tuple | None = None      # 0..1 on the captured screenshot
    action: object = None
    physical: tuple | None = None   # absolute physical pixels (an inspected app control)
@dataclass(frozen=True)
class Plan:
    steps: tuple
    code: str = ""
    language: str = ""
    sources: tuple = ()

def choose_model(available,vision):
    return next((m for m in ((VISION,) if vision else (*TEXT,VISION)) if m in available),None)

def normalized(v):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<=v<=1000:
        raise ValueError("Invalid coordinate")
    return v/1000

def extract_json(raw):
    """The JSON object in a model reply, tolerating code fences and prose."""
    if not isinstance(raw,str) or len(raw)>100000: raise ValueError("Invalid response")
    raw=raw.strip(); fence=chr(96)*3
    if raw.startswith(fence) and raw.endswith(fence): raw=raw.split("\n",1)[-1][:-3].strip()
    try: return json.loads(raw)
    except ValueError:
        a,b=raw.find("{"),raw.rfind("}")
        if a<0 or b<=a: raise
        return json.loads(raw[a:b+1])

def parse_plan(raw,boxes=(),vision=False,elements=None):
    """elements: {id: (x, y)} physical centres of inspected app controls."""
    data=extract_json(raw)
    if not isinstance(data,dict) or not isinstance(data.get("steps"),list): raise ValueError("Missing response steps")
    index={str(b["id"]):b for b in boxes}
    steps=[]
    for s in data["steps"][:6]:
        if not isinstance(s,dict) or not isinstance(s.get("text"),str) or not s["text"].strip(): continue
        point=None; phys=(elements or {}).get(str(s.get("element_id") or "").lstrip("e#")) if s.get("element_id") is not None else None
        if vision and not phys:
            t=index.get(str(s.get("target_id")),s)
            try: point=(normalized(t.get("x")),normalized(t.get("y")))
            except ValueError: pass
        steps.append(Step(s["text"].strip()[:900],point,parse_action(s,point or phys),phys))
    if not steps: raise ValueError("Empty response")
    code=data.get("code",""); lang=data.get("language","")
    src=data.get("sources") if isinstance(data.get("sources"),list) else []
    src=tuple(dict.fromkeys(u.strip()[:300] for u in src if isinstance(u,str) and re.match(r"https?://[^\s]+$",u.strip())))[:5]
    return Plan(tuple(steps),code[:30000] if isinstance(code,str) else "",lang[:40] if isinstance(lang,str) else "",src)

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
_ACT=r"(click|double[- ]?click|right[- ]?click|tap|press|hit|type|write|enter|fill|paste|select|scroll|open|launch|start|run|close|submit|toggle|check|uncheck|do it|go ahead|turn (on|off)|switch (on|off|to)|enable|disable|change|set|go to|navigate|save|copy|undo|redo|zoom (in|out)|maximi[sz]e|minimi[sz]e|rename)"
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
        else: out.append(Step(s.text,s.point,None,s.physical))
    return Plan(tuple(out),plan.code,plan.language,plan.sources)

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

def smalltalk_reply(prompt):
    """Exact short social messages, answered without any network or screen access."""
    q=" ".join(str(prompt).lower().strip().split()).strip(" .!?…")
    if re.fullmatch(r"(hi+|hello+|hey+|hiya|yo|good morning|good afternoon|good evening)( (nebula|there))?",q):
        return "Hi! Good to see you. What can I help with?"
    if q in ("thanks","thank you","thanks nebula","thank you nebula","thx"):
        return "You're welcome!"
    if q in ("how are you","how are you nebula","how's it going","how are you doing"):
        return "I'm ready to help, and happy to hang out with you!"
    if q in ("bye","goodbye","see you","good night"):
        return "See you later!"
    return None

def request_policy(prompt,history=()):
    """Return (screen decision, web allowed, app controls allowed).
    None screen decision means a text-only router can resolve a follow-up.
    Screen contents never authorize a web search.
    """
    q=" ".join(str(prompt).lower().split())
    if smalltalk_reply(q): return False,False,False
    action=wants_action(q)
    direct=bool(re.search(r"\b(my screen|on (?:my|the) (?:screen|monitor|display)|screenshot|what am i looking at|which button|click here|show me where|point (?:to|at)|look at (?:my|the|this)|(?:this|that|these|those) (?:window|page|screen|error|warning|popup|dialog|button|icon|menu|tab|app|file|folder|image|picture|chart|graph|table|document|spreadsheet))\b",q))
    ambiguous=bool(re.search(r"^(?:what(?:'s| is| does)|how|why|is|can|could|explain|fix|read|summari[sz]e|translate|describe)\b.{0,100}\b(?:this|that|it|here|the other one)\b",q))
    supplied="\n" in str(prompt).strip() and len(str(prompt))>80
    if supplied and not direct: ambiguous=False
    screen=bool(direct or action) if direct or action else None if ambiguous else False
    explicit_web=bool(re.search(r"\b(search (?:the )?(?:web|internet|online)|look (?:it|this|that|up|.+) up|look up|browse|google|online sources|find (?:a |the )?(?:website|sources|links|news)|https?://)\b",q))
    fresh=bool(re.search(r"\b(latest|current(?:ly)?|today(?:'s)?|right now|news|weather|price|prices|benchmark|rankings?|release date|202[6-9])\b",q))
    howto=bool(re.search(r"\b(how (?:do|can|should) i|how to)\b",q)) and bool(re.search(r"\b(in|on|using|with)\b",q))
    web=explicit_web or (screen is False and (fresh or howto))
    return screen,web,bool(direct or action or ambiguous)

def classify(query):
    """'calc', 'ask' (talk to Nebula) or 'search' (find apps/settings)."""
    q=" ".join(query.lower().split())
    if not q: return "search"
    if smalltalk_reply(q): return "ask"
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
    s=max(1,math.ceil(seconds-1e-3))   # monotonic()+n-monotonic() can be n+1e-9 on Windows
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

# ------------------------------------------------------------------ tools ---

def logical_point(phys,screens):
    """Physical pixel -> Qt logical global point. screens: (x, y, w, h, dpr)
    with Qt's native origin and logical size."""
    px,py=phys
    for x,y,w,h,dpr in screens:
        if x<=px<x+w*dpr and y<=py<y+h*dpr: return round(x+(px-x)/dpr),round(y+(py-y)/dpr)
    return round(px),round(py)

def element_lines(elements):
    """Compact listing of inspected controls for the model."""
    return "\n".join(f"e{e['id']} {e['type']} \"{e['name']}\"" + (f" [{e['state']}]" if e.get("state") else "") for e in elements)

_WORD=re.compile(r"[a-z0-9]+")
_STOP=set("a an the to of in on for and or my me i it is be how do does can could please with from this that what where".split())
def words(text):
    return {w for w in _WORD.findall(str(text).lower()) if w not in _STOP and (len(w)>1 or w.isdigit())}

MAX_SKILLS=200
def upsert_skill(skills,app,task,how,now):
    """Add or refresh a learned skill. Returns the new list (newest first)."""
    app=str(app or "").strip().lower()[:60]; task=" ".join(str(task or "").split())[:160]; how=" ".join(str(how or "").split())[:700]
    if not task or not how: raise ValueError("A skill needs a task and the steps.")
    key=(app," ".join(sorted(words(task))))
    rest=[s for s in skills if (s.get("app",""),' '.join(sorted(words(s.get("task",""))))) != key]
    return ([dict(app=app,task=task,how=how,updated=int(now))]+rest)[:MAX_SKILLS]

def relevant_skills(skills,prompt,app="",n=3):
    """Learned skills most likely to help with this prompt in this app."""
    want=words(prompt); app=str(app or "").lower(); scored=[]
    for s in skills:
        if not isinstance(s,dict) or not s.get("task") or not s.get("how"): continue
        overlap=len(want & words(s["task"]+" "+s.get("app","")))
        if not overlap: continue
        score=overlap/ max(1,len(words(s["task"]))) + (1.0 if app and s.get("app")==app else 0)
        if score>=.5: scored.append((score,s.get("updated",0),s))
    scored.sort(key=lambda t:(t[0],t[1]),reverse=True)
    return [dict(app=s["app"],task=s["task"],how=s["how"]) for _,_,s in scored[:n]]

def blocked_ip(ip):
    """Never let the model reach this PC, the LAN or other internal addresses."""
    import ipaddress
    a=ipaddress.ip_address(ip)
    if a.version==6 and a.ipv4_mapped: a=a.ipv4_mapped
    return a.is_private or a.is_loopback or a.is_link_local or a.is_multicast or a.is_reserved or a.is_unspecified

def check_url(url):
    """Normalise a URL the model wants to read; raises for anything unsafe."""
    from urllib.parse import urlsplit
    u=urlsplit(str(url).strip())
    if u.scheme not in ("http","https") or not u.hostname: raise ValueError("Only http(s) web pages can be read.")
    if u.username or u.password: raise ValueError("URLs with credentials are not allowed.")
    host=u.hostname.lower()
    if host=="localhost" or host.endswith((".local",".lan",".internal",".home",".corp")) or "." not in host.strip("[]"):
        raise ValueError("Local and intranet addresses are not allowed.")
    return u.geturl(),host

from html.parser import HTMLParser
class _Text(HTMLParser):
    SKIP={"script","style","noscript","svg","nav","footer","header","form","iframe","template","button","aside"}
    BLOCK={"p","div","br","li","tr","h1","h2","h3","h4","h5","h6","section","article","pre","table","ul","ol","dd","dt"}
    def __init__(self):
        super().__init__(convert_charrefs=True); self.out=[]; self.skip=0; self.title=""; self.in_title=False
    def handle_starttag(self,tag,attrs):
        if tag in self.SKIP: self.skip+=1
        elif tag=="title": self.in_title=True
        if tag in self.BLOCK: self.out.append("\n")
    def handle_endtag(self,tag):
        if tag in self.SKIP and self.skip: self.skip-=1
        elif tag=="title": self.in_title=False
        if tag in self.BLOCK: self.out.append("\n")
    def handle_data(self,data):
        if self.in_title: self.title+=data
        elif not self.skip: self.out.append(data)

def html_text(html,limit=6000):
    """(title, readable text) of an HTML page."""
    p=_Text()
    try: p.feed(html); p.close()
    except Exception: pass
    lines=(" ".join(l.split()) for l in "".join(p.out).splitlines())
    text="\n".join(l for l in lines if len(l)>1)
    return " ".join(p.title.split())[:200],text[:limit]

def parse_ddg(html,n=6):
    """Results from DuckDuckGo's HTML endpoint: [(title, url, snippet)]."""
    from urllib.parse import parse_qs, unquote, urlsplit
    out=[]
    for m in re.finditer(r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>(.*?)(?=<a[^>]+class="result__a"|$)',html,re.S):
        href,title,rest=m.groups()
        if "uddg=" in href: href=unquote(parse_qs(urlsplit(href).query).get("uddg",[href])[0])
        if href.startswith("//"): href="https:"+href
        if not href.startswith("http") or "duckduckgo.com/y.js" in href: continue
        sn=re.search(r'class="result__snippet"[^>]*>(.*?)</a>',rest,re.S)
        clean=lambda t:" ".join(html_text(t)[1].split())
        out.append((clean(title)[:160],href[:300],clean(sn.group(1))[:300] if sn else ""))
        if len(out)>=n: break
    return out

# ---------------------------------------------------------- screen routing ---

_SCREEN=re.compile(r"\b(on (my|the) (screen|display|monitor)|my screen|screenshot|what am i looking at|what('s| is) (on|in) (here|this|front)"
                   r"|(this|that|these|those) (window|page|screen|error|warning|message|popup|pop-up|dialog|button|icon|menu|tab|app|program|site|website"
                   r"|file|folder|code|text|image|picture|photo|chart|graph|table|diagram|email|form|setting|field|video|game|document|spreadsheet|slide)s?"
                   r"|where (is|are|do i|can i|should i)|which button|point (to|at)|show me where|look at|see (this|that|here|it)|read (this|that|it|me)"
                   r"|(fix|explain|summari[sz]e|translate|describe) (this|that|it|these)\b|\b(in|on|up|over|from|click|tap) here\b|\bhere\s*\?)")

def screen_hint(prompt):
    """Definite references to what's on screen: no need to ask the router.
    Long or multi-line prompts (pasted code, text) always go to the router."""
    p=str(prompt)
    if len(p)>160 or "\n" in p.strip(): return False
    return bool(_SCREEN.search(" ".join(p.lower().split())))

ROUTER_MODELS=("openai/gpt-oss-20b","openai/gpt-oss-120b")
ROUTER_SYSTEM="""Decide whether answering the user's request needs a screenshot of their screen. Reply with JSON only: {"screen": true} or {"screen": false}.
true: the request is about something currently visible or open (this window, an error showing, a button, "here", what's on screen), asks where something is, or asks to operate something on screen.
false: greetings, small talk, general knowledge, facts, rankings, news, definitions, maths, writing, coding help with the code given in the request, opening an app by name, or anything answerable without seeing the screen. If uncertain, answer false; do not inspect a screen just in case.
If previous turns were about the screen and this request continues that thread, answer true."""

def parse_route(raw):
    """Only an explicit true permits capture; invalid replies fail closed."""
    try: v=extract_json(raw).get("screen")
    except (ValueError,AttributeError): return False
    return v is True

# ------------------------------------------------------------------ voice ---

def pcm_rms(chunk):
    """Loudness of 16-bit little-endian mono PCM."""
    n=len(chunk)//2
    if not n: return 0.0
    s=struct.unpack("<%dh"%n,chunk[:n*2])
    return math.sqrt(sum(v*v for v in s)/n)

def wav_bytes(pcm,rate=16000,channels=1):
    import io, wave
    out=io.BytesIO()
    with wave.open(out,"wb") as w:
        w.setnchannels(channels); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    return out.getvalue()

class VoiceGate:
    """Decides when the user has started and finished speaking.
    feed(rms, seconds) -> 'waiting' | 'speaking' | 'done' | 'silent'
    'silent' means nobody spoke before the timeout."""
    def __init__(self,calibrate=.3,start=.15,end=1.2,no_speech=7.0,limit=30.0,floor_min=180.0):
        self.calibrate,self.start_after,self.end_after=calibrate,start,end
        self.no_speech,self.limit,self.floor_min=no_speech,limit,floor_min
        self.t=0.0; self.floor=None; self.samples=[]; self.loud=0.0; self.quiet=0.0; self.spoke=False; self.state="waiting"
    @property
    def threshold(self): return max(self.floor_min*2.5,(self.floor or self.floor_min)*3.0)
    def level(self,rms):
        """0..1 for the UI meter."""
        return max(0.0,min(1.0,(rms-(self.floor or 0))/max(1.0,self.threshold*4)))
    def feed(self,rms,dt):
        if self.state in ("done","silent"): return self.state
        self.t+=dt
        if self.t<=self.calibrate:
            self.samples.append(rms); self.floor=max(self.floor_min,sorted(self.samples)[len(self.samples)//2]); return self.state
        loud=rms>=self.threshold
        if not self.spoke:
            self.loud=self.loud+dt if loud else 0.0
            if self.loud>=self.start_after: self.spoke=True; self.state="speaking"
            elif self.t>=self.no_speech: self.state="silent"
        else:
            self.quiet=0.0 if rms>=self.threshold*.6 else self.quiet+dt
            if self.quiet>=self.end_after: self.state="done"
        if self.t>=self.limit: self.state="done" if self.spoke else "silent"
        return self.state

# ------------------------------------------------------------- today/date ---

def today_context(now=None):
    """What the model needs so it doesn't assume its training year."""
    import datetime as dt, time as _t
    now=now or dt.datetime.now().astimezone()
    tz=now.tzname() or (_t.tzname[0] if _t.tzname else "")
    return dict(date=f"{now:%A} {now.day} {now:%B %Y}",time=f"{now:%H:%M}",timezone=tz,year=now.year)

# ------------------------------------------------------------ voice reply ---

def speakable(text,limit=600):
    """Text as it should be read aloud: no URLs, markdown, code or ids."""
    t=re.sub(r"```.*?```"," ",str(text),flags=re.S)
    t=re.sub(r"https?://\S+|www\.\S+"," ",t)
    t=re.sub(r"`([^`]*)`",r"\1",t)
    t=re.sub(r"[*_#>|~]+"," ",t)
    t=re.sub(r"\be\d+\b"," ",t)
    t=t.replace("→"," then ").replace("•"," ").replace("…","...")
    t=re.sub(r"\(\s*\)|\[\s*\]","",t)
    t=" ".join(t.split()); t=re.sub(r"\s+([.,;:!?])",r"\1",t)
    if len(t)>limit: t=t[:limit].rsplit(" ",1)[0]+"..."
    return t
