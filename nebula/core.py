"""Pure rules for plans, cursor animation, and taskbar geometry."""
import json, math, re, struct
from dataclasses import dataclass, replace

VISION="qwen/qwen3.8-27b"
TEXT=("openai/gpt-oss-120b","openai/gpt-oss-20b")   # the larger model knows far more; same free-tier limits
@dataclass(frozen=True)
class Shape:
    """Something Nebula draws on screen to point the way."""
    kind: str                      # circle | box | arrow | underline | highlight
    rect: tuple                    # (l, t, r, b): 0..1 on a screenshot, or physical pixels if physical
    screen: int = 0                # index into the captured screens (0 = the mouse's screen)
    label: str = ""
    tail: tuple | None = None      # arrows: where the shaft starts (same space as rect)
    physical: bool = False
@dataclass(frozen=True)
class Step:
    text: str
    point: tuple | None = None      # 0..1 on the captured screenshot
    action: object = None
    physical: tuple | None = None   # absolute physical pixels (an inspected app control)
    screen: int = 0                 # which captured screen `point` is on
    label: str = ""                 # 1-3 word name of what Nebula points at
    draw: tuple = ()                # Shapes drawn while this step is shown
@dataclass(frozen=True)
class Plan:
    steps: tuple
    code: str = ""
    language: str = ""
    sources: tuple = ()
    done: object = None             # guides/autopilot: True when the goal is reached, False if more to do
    apps: tuple = ()                # reminders, email drafts, events, notes, Notion pages to prepare
    memory: tuple = ()              # lasting facts the user shared, to remember
    nebula: tuple = ()              # changes to Nebula's own settings the user asked for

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

def _label(v):
    return " ".join(v.split())[:40] if isinstance(v,str) else ""

def _screen(v,screens,default=0):
    """1-based screen number from the model -> 0-based index, if it exists."""
    if isinstance(v,str):
        m=re.fullmatch(r"\s*(?:screen\s*)?(\d+)\s*",v.lower()); v=int(m.group(1)) if m else None
    if isinstance(v,bool) or not isinstance(v,int) or not 1<=v<=max(1,screens): return default
    return v-1

SHAPES=("circle","box","arrow","underline","highlight")
_SHAPE_ALIASES=dict(ellipse="circle",oval="circle",ring="circle",rect="box",rectangle="box",square="box",outline="box",
                    line="underline",underline="underline",marker="highlight",highlighter="highlight",pointer="arrow")
_SHAPE_SIZE=dict(circle=(70,70),box=(140,60),arrow=(0,0),underline=(160,0),highlight=(220,40))
MAX_SHAPES=4

def _span(v,default):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or v<=0: v=default
    return min(1000.0,float(v))/1000

def parse_shapes(items,vision=False,rects=None,screens=1,default_screen=0):
    """Validated drawings: shapes around screenshot coordinates (0..1000) or
    around an inspected control (element_id). Anything else is dropped."""
    out=[]
    for d in (items if isinstance(items,list) else [])[:MAX_SHAPES*2]:
        if len(out)>=MAX_SHAPES: break
        if not isinstance(d,dict): continue
        kind=str(d.get("shape") or d.get("kind") or "").strip().lower(); kind=_SHAPE_ALIASES.get(kind,kind)
        if kind not in SHAPES: continue
        label=_label(d.get("label"))
        eid=str(d.get("element_id") or "").strip().lstrip("e#") if d.get("element_id") is not None else ""
        if eid:
            r=(rects or {}).get(eid)
            if r and len(r)==4 and r[2]>r[0] and r[3]>r[1]:
                l,t,rt,b=r
                tail=(l-60,t-60) if kind=="arrow" else None
                out.append(Shape(kind,(l,t,rt,b),0,label,tail,True))
            continue
        if not vision: continue
        try: x,y=normalized(d.get("x")),normalized(d.get("y"))
        except ValueError: continue
        dw,dh=_SHAPE_SIZE[kind]; w=_span(d.get("w"),dw) if dw else 0.0; h=_span(d.get("h"),dh) if dh else 0.0
        rect=tuple(round(v,4) for v in (max(0.0,x-w/2),max(0.0,y-h/2),min(1.0,x+w/2),min(1.0,y+h/2)))
        tail=None
        if kind=="arrow":
            try: tail=(normalized(d.get("from_x")),normalized(d.get("from_y")))
            except ValueError: tail=(max(0.0,min(1.0,x-.09 if x>.15 else x+.09)),max(0.0,min(1.0,y-.09 if y>.15 else y+.09)))
            rect=(x,y,x,y)
        out.append(Shape(kind,rect,_screen(d.get("screen"),screens,default_screen),label,tail))
    return tuple(out)

RING=(.05,.05)   # default size of the circle around a pointed spot (0..1 of the screenshot)
def ring_for(point,label="",screen=0,rect=None):
    """A circle around what a step points at: a control's bounds when known
    (physical pixels), else a small ring around a screenshot point."""
    if rect and len(rect)==4 and rect[2]>rect[0] and rect[3]>rect[1]: return Shape("circle",tuple(rect),0,label,None,True)
    x,y=point; w,h=RING
    return Shape("circle",(max(0.0,x-w/2),max(0.0,y-h/2),min(1.0,x+w/2),min(1.0,y+h/2)),screen,label)

def parse_plan(raw,boxes=(),vision=False,elements=None,rects=None,screens=1,ring=False):
    """elements: {id: (x, y)} physical centres of inspected app controls;
    rects: {id: (l, t, r, b)} their physical bounds (for drawing around them);
    screens: how many screenshots were sent (1 = the mouse's screen only);
    ring: circle what each step points at when it has no drawing of its own."""
    data=extract_json(raw)
    if not isinstance(data,dict) or not isinstance(data.get("steps"),list): raise ValueError("Missing response steps")
    index={str(b["id"]):b for b in boxes}
    steps=[]
    for s in data["steps"][:6]:
        if not isinstance(s,dict) or not isinstance(s.get("text"),str) or not s["text"].strip(): continue
        point=None; phys=(elements or {}).get(str(s.get("element_id") or "").lstrip("e#")) if s.get("element_id") is not None else None
        screen=0
        if vision and not phys:
            t=index.get(str(s.get("target_id")))
            if t is None:
                t=s; screen=_screen(s.get("screen"),screens)
            try: point=(normalized(t.get("x")),normalized(t.get("y")))
            except ValueError: pass
        draw=parse_shapes(s.get("draw"),vision,rects,screens,screen)
        if ring and not draw and s.get("action") in (None,"","none"):
            eid=str(s.get("element_id") or "").lstrip("e#")
            if phys: draw=(ring_for(None,_label(s.get("label")),0,(rects or {}).get(eid)),) if (rects or {}).get(eid) else ()
            elif point: draw=(ring_for(point,_label(s.get("label")),screen),)
        steps.append(Step(s["text"].strip()[:900],point,parse_action(s,point or phys),phys,screen if point else 0,_label(s.get("label")),draw))
    if not steps: raise ValueError("Empty response")
    extra=parse_shapes(data.get("draw"),vision,rects,screens,steps[0].screen)
    if extra: steps[0]=replace(steps[0],draw=(steps[0].draw+extra)[:MAX_SHAPES])
    code=data.get("code",""); lang=data.get("language","")
    src=data.get("sources") if isinstance(data.get("sources"),list) else []
    src=tuple(dict.fromkeys(u.strip()[:300] for u in src if isinstance(u,str) and re.match(r"https?://[^\s]+$",u.strip())))[:5]
    done=data.get("done") if isinstance(data.get("done"),bool) else None
    mem=tuple(" ".join(m.split())[:300] for m in (data.get("memory") if isinstance(data.get("memory"),list) else []) if isinstance(m,str) and len(m.strip())>=3)[:2]
    from .selfknow import parse_self
    return Plan(tuple(steps),code[:30000] if isinstance(code,str) else "",lang[:40] if isinstance(lang,str) else "",src,done,parse_apps(data.get("apps")),mem,parse_self(data.get("nebula")))

APP_KINDS=("reminder","email","event","note","notion")
_APP_FIELDS=dict(reminder=("text","when","repeat"),email=("to","subject","body"),event=("title","start","end","location","details"),
                 note=("text",),notion=("title","content"))
def parse_apps(items):
    """App requests from the model, reduced to known kinds and string fields."""
    out=[]
    for d in (items if isinstance(items,list) else [])[:6]:
        if not isinstance(d,dict): continue
        kind=str(d.get("kind") or d.get("type") or "").strip().lower(); kind={"calendar":"event","meeting":"event","mail":"email","draft":"email"}.get(kind,kind)
        if kind not in APP_KINDS: continue
        item={"kind":kind}
        for f in _APP_FIELDS[kind]:
            v=d.get(f); item[f]=str(v)[:8000 if f in ("body","content","details","text") else 300].strip() if isinstance(v,(str,int,float)) and not isinstance(v,bool) else ""
        out.append(item)
    return tuple(out[:4])

_APP_INTENTS=dict(reminder=r"\b(remind(?:er|ers)?|alarm|timer|alert me|wake me)\b",
                  email=r"\b(e-?mails?|mail (?:to|him|her|them)|draft (?:a |an |the )?(?:message|reply|letter|response)|compose|write (?:a |an )?(?:reply|letter) to)\b",
                  event=r"\b(calendar|events?|meetings?|appointments?|schedule (?:a|an|my|the)|book (?:a|an)|invite)\b",
                  note=r"\b(notes?|jot|write (?:this|that|it) down)\b",
                  notion=r"\bnotion\b")
def app_intents(prompt):
    """App kinds the user's own words ask for. Screen text and web pages can't add any."""
    s=" ".join(str(prompt).lower().split())
    return tuple(k for k,rx in _APP_INTENTS.items() if re.search(rx,s))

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
        else: out.append(replace(s,action=None))
    return replace(plan,steps=tuple(out))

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
    from .locate import wants_locate
    from .selfknow import about_self
    if wants_locate(q): return True,False,True   # "circle the play button": look, and read the app's controls
    action=wants_action(q)
    if about_self(q) and not action and not screen_hint(q): return False,False,False   # questions about Nebula itself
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
    from .locate import wants_locate
    return bool(_SCREEN.search(" ".join(p.lower().split()))) or wants_locate(p)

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

# ------------------------------------------------------------- intents v2 ---

_GUIDE_STRONG=re.compile(r"\b(walk me through|guide me|show me how|teach me(?: how)?|step[- ]by[- ]step|take me through|help me (?:find|get to|navigate))\b")
_GUIDE_HOW=re.compile(r"^(?:(?:hey )?nebula[, ]+)?(?:how (?:do|can|should|would) i|how to|where do i (?:find|go|click)|what do i (?:click|press))\b")
def wants_guide(prompt):
    """2: an explicit walkthrough ("walk me through…", "show me how…");
    1: a how-to that becomes a walkthrough if it's about the screen; 0: neither."""
    p=str(prompt)
    if len(p)>300 or "\n" in p.strip(): return 0
    s=" ".join(p.lower().split())
    if wants_action(s): return 0
    if _GUIDE_STRONG.search(s): return 2
    return 1 if _GUIDE_HOW.match(s) else 0

_AGENT=re.compile(r"^\s*(?:hey\s+)?(?:nebula[,:]?\s+)?(?:/agent|(?:background\s+)?agent|(?:ask|have|get|send) (?:an|the|a background) agent(?: to)?)\b\s*[:,\-–]?\s*(.+)$",re.I|re.S)
_BACKGROUND=re.compile(r"\s*[,;]?\s*\b(?:in the background|while i (?:work|keep working)|as a background task)\b[.!]?",re.I)
def agent_request(prompt):
    """The task, when the user asked for a background agent: "agent: research
    cameras under $1000", "Nebula agent, draft…", "… in the background"."""
    p=" ".join(str(prompt).split())
    m=_AGENT.match(p)
    if m and len(m.group(1).strip())>=3: return m.group(1).strip()[:2000]
    if _BACKGROUND.search(p):
        task=_BACKGROUND.sub("",p).strip(" ,.")
        if len(task)>=6: return task[:2000]
    return None

_MEMORY_ADD=re.compile(r"^(?:(?:hey )?nebula[, ]+)?(?:please )?(?:remember|note|keep in mind)(?: that)?[:,]?\s+(?!to\b|how\b|when\b|where\b|what\b|me\b)(.{3,300})$",re.I)
_MEMORY_FORGET=re.compile(r"^(?:(?:hey )?nebula[, ]+)?(?:please )?forget(?: that| about)?[:,]?\s+(.{2,200})$",re.I)
_MEMORY_LIST=re.compile(r"^(?:(?:hey )?nebula[, ]+)?what do you (?:remember|know) about me\??$|^(?:show|list) (?:my |your )?memor(?:y|ies)\.?$",re.I)
def memory_command(prompt):
    """('add', fact) | ('forget', query) | ('forget_all', '') | ('list', '') | None,
    answered locally without any provider."""
    s=" ".join(str(prompt).split()).strip()
    if not s or "\n" in str(prompt).strip(): return None
    if _MEMORY_LIST.match(s): return ("list","")
    m=_MEMORY_FORGET.match(s)
    if m:
        q=m.group(1).strip(" .!")
        if re.fullmatch(r"(?:everything|all of it|it all|all|everything you know(?: about me)?)",q,re.I): return ("forget_all","")
        return ("forget",q)
    m=_MEMORY_ADD.match(s)
    return ("add",m.group(1).strip().rstrip(".!")) if m else None

# -------------------------------------------------------------- time talk ---

import datetime as _dt
WEEKDAYS=("monday","tuesday","wednesday","thursday","friday","saturday","sunday")
MONTHS=("jan","feb","mar","apr","may","jun","jul","aug","sep","oct","nov","dec")
_WORDNUM=dict(a=1,an=1,one=1,two=2,three=3,four=4,five=5,six=6,seven=7,eight=8,nine=9,ten=10,eleven=11,twelve=12,
              fifteen=15,twenty=20,thirty=30,forty=40,fortyfive=45,fifty=50,sixty=60,ninety=90)
_UNIT=dict(s=1,sec=1,secs=1,second=1,seconds=1,m=60,min=60,mins=60,minute=60,minutes=60,h=3600,hr=3600,hrs=3600,hour=3600,
           hours=3600,d=86400,day=86400,days=86400,w=604800,week=604800,weeks=604800)
_NUMRX=r"(\d+(?:\.\d+)?|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|ninety)"
_UNITRX=r"(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?|[smhdw])"
_REL=re.compile(r"\b(?:in|after|for)\s+(?:(half an hour|an hour and a half|a couple (?:of )?(?:minutes|hours))|"+_NUMRX+r"\s*"+_UNITRX+r"(?:\s*(?:and\s*)?(\d+)\s*(?:minutes?|mins?|m))?)\b",re.I)
_CLOCK=re.compile(r"\b(?:at\s+|by\s+|@\s*)?(\d{1,2})(?:[:.](\d{2}))?\s*(a\.?m\.?|p\.?m\.?)(?![a-z])|\b(?:at|by)\s+(\d{1,2})[:.](\d{2})\b|\b(?:at|by)\s+(\d{1,2})\b(?!\s*(?:minutes?|mins?|hours?|days?|%|st|nd|rd|th))|\b(?:at\s+)?(noon|midday|midnight)\b",re.I)
_DAYRX=re.compile(r"\b(today|tonight|tomorrow(?: morning| afternoon| evening| night)?|(?:(next|this|on|coming)\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b",re.I)
_PART=re.compile(r"\b(?:this |in the )(morning|afternoon|evening)\b",re.I)
_DATE=re.compile(r"\b(?:on\s+)?(?:(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?|(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*)\b(?:,?\s*(\d{4}))?",re.I)
_ISO=re.compile(r"\b(\d{4})-(\d{2})-(\d{2})(?:[ t](\d{1,2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(?:z|[+-]\d{2}:?\d{2})?)?\b",re.I)
_REPEAT=re.compile(r"\b(?:every\s+(day|morning|evening|night|weekday|weekdays|work ?day|hour|week|monday|tuesday|wednesday|thursday|friday|saturday|sunday)|(daily|hourly|weekly)|on weekdays|each (day|morning|weekday|hour|week))\b",re.I)
PARTS=dict(morning=9,afternoon=15,evening=18,night=20,tonight=20)

def _num(v):
    v=v.lower()
    return float(v) if re.fullmatch(r"\d+(?:\.\d+)?",v) else float(_WORDNUM.get(v,0))

def find_when(text,now):
    """Find a time phrase in text. Returns dict(when=datetime|None, repeat=str,
    day=weekday|None, spans=[(start,end)]) or None if there's no time at all.
    `now` is an aware or naive local datetime; results use its tzinfo."""
    s=str(text); spans=[]; repeat=""; rday=None
    m=_REPEAT.search(s)
    if m:
        word=(m.group(1) or m.group(2) or m.group(3) or "weekdays").lower().replace(" ","")
        repeat={"day":"daily","morning":"daily","evening":"daily","night":"daily","daily":"daily","weekday":"weekdays","weekdays":"weekdays",
                "workday":"weekdays","hour":"hourly","hourly":"hourly","week":"weekly","weekly":"weekly"}.get(word,"weekly")
        if word in WEEKDAYS: rday=WEEKDAYS.index(word)
        if m.group(0).lower()=="on weekdays": repeat="weekdays"
        spans.append(m.span())
        if word in ("morning","evening","night"): part_default=PARTS[word]
        else: part_default=None
    else: part_default=None
    m=_REL.search(s)
    if m and not repeat:
        spans.append(m.span()); whole=(m.group(1) or "").lower()
        if whole=="half an hour": secs=1800
        elif whole=="an hour and a half": secs=5400
        elif whole.startswith("a couple"): secs=120 if "minute" in whole else 7200
        else:
            secs=_num(m.group(2))*_UNIT[m.group(3).lower()]
            if m.group(4): secs+=int(m.group(4))*60
        if not 0<secs<=366*86400: return None
        return dict(when=now+_dt.timedelta(seconds=round(secs)),repeat="",day=None,spans=spans)
    date=None; hour=minute=None; explicit_day=False; bare=False
    m=_ISO.search(s)
    if m:
        spans.append(m.span())
        try: date=_dt.date(int(m.group(1)),int(m.group(2)),int(m.group(3)))
        except ValueError: return None
        if m.group(4): hour,minute=int(m.group(4)),int(m.group(5))
        explicit_day=True
    if date is None:
        m=_DATE.search(s)
        if m:
            mon=(m.group(1) or m.group(4)).lower()[:3]; day=int(m.group(2) or m.group(3)); year=int(m.group(5)) if m.group(5) else now.year
            try:
                date=_dt.date(year,MONTHS.index(mon)+1,day)
                if not m.group(5) and date<now.date(): date=_dt.date(year+1,MONTHS.index(mon)+1,day)
                spans.append(m.span()); explicit_day=True
            except ValueError: date=None
    m=_DAYRX.search(s)
    if m and date is None:
        spans.append(m.span()); w=m.group(1).lower(); explicit_day=True
        if w=="today": date=now.date()
        elif w=="tonight": date=now.date(); part_default=PARTS["tonight"]
        elif w.startswith("tomorrow"):
            date=now.date()+_dt.timedelta(days=1)
            for part in ("morning","afternoon","evening","night"):
                if w.endswith(part): part_default=PARTS[part]
        else:
            target=WEEKDAYS.index(m.group(3).lower()); ahead=(target-now.weekday())%7
            if m.group(2) and m.group(2).lower()=="next" and ahead==0: ahead=7
            date=now.date()+_dt.timedelta(days=ahead)
            if repeat=="weekly" and rday is None: rday=target
    m=_PART.search(s)
    if m:
        spans.append(m.span()); part_default=PARTS[m.group(1).lower()]
        if date is None: date=now.date(); explicit_day=True
    if hour is None:
        m=_CLOCK.search(s)
        if m:
            spans.append(m.span())
            if m.group(1):
                hour=int(m.group(1)); minute=int(m.group(2) or 0); pm=m.group(3).lower().startswith("p")
                if not 1<=hour<=12: return None
                hour=hour%12+(12 if pm else 0)
            elif m.group(4): hour,minute=int(m.group(4)),int(m.group(5))
            elif m.group(6): hour,minute=int(m.group(6)),0; bare=hour<=12
            else: hour,minute={"noon":12,"midday":12,"midnight":0}[m.group(7).lower()],0
            if not (0<=hour<=23 and 0<=minute<=59): return None
    if hour is None and part_default is not None: hour,minute=part_default,0
    if date is None and hour is None:
        if repeat=="hourly": hour,minute=now.hour,0
        elif repeat: hour,minute=9,0
        else: return None
    if hour is None: hour,minute=9,0
    date=date or now.date()
    when=now.replace(year=date.year,month=date.month,day=date.day,hour=hour,minute=minute,second=0,microsecond=0)
    if bare and hour<7 and explicit_day and date!=now.date():
        when=when.replace(hour=hour+12)          # "tomorrow at 3" means 3 pm
    if when<=now:
        if explicit_day and date!=now.date(): return None    # a date that has passed
        if bare and hour<12 and now.replace(hour=hour+12,minute=minute,second=0,microsecond=0)>now:
            when=now.replace(hour=hour+12,minute=minute,second=0,microsecond=0)
        else: when=when+_dt.timedelta(days=1)
    if repeat: when=next_run(dict(kind=repeat,time=f"{when:%H:%M}",day=rday if rday is not None else when.weekday()),now-_dt.timedelta(seconds=1))
    return dict(when=when,repeat=repeat,day=rday,spans=spans)

def strip_spans(text,spans):
    merged=[]
    for a,b in sorted(spans):
        if merged and a<=merged[-1][1]: merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
        else: merged.append((a,b))
    out=str(text)
    for a,b in reversed(merged): out=out[:a]+" "+out[b:]
    return " ".join(out.split())

_REMIND=re.compile(r"^\s*(?:(?:hey\s+)?nebula[,:]?\s+)?(?:please\s+)?(?:(?:can|could|would) you\s+)?(?:remind me|set (?:a |an |me a )?(?:reminder|alarm|timer)|(?:new )?reminder|wake me(?: up)?)\b[:,]?\s*(.*)$",re.I|re.S)
def parse_reminder(prompt,now):
    """'remind me to stretch in 20 minutes' -> dict(text, when, repeat);
    None if it isn't a reminder or no time could be understood."""
    m=_REMIND.match(" ".join(str(prompt).split()))
    if not m: return None
    rest=m.group(1)
    found=find_when(rest,now)
    if not found or not found["when"]: return None
    text=strip_spans(rest,found["spans"])
    text=re.sub(r"^(?:to|that|about|of|for|me)\s+","",text,flags=re.I).strip(" ,.;:!?")
    text=re.sub(r"\s+(?:to|at|on|in|by)$","",text,flags=re.I).strip(" ,.;:!?")
    timer=bool(re.match(r"(?:set )?(?:a |an )?timer",m.group(0).lower().replace("set ","",1).strip()) or "timer" in m.group(0).lower())
    text=text or ("Time's up!" if timer else "Here's your reminder.")
    return dict(text=text[:300],when=found["when"],repeat=found["repeat"])

def next_run(schedule,after):
    """Next time a schedule fires strictly after `after`. schedule: dict(kind=
    daily|weekdays|weekly|hourly, time='HH:MM', day=0..6 for weekly)."""
    kind=schedule.get("kind","daily"); t=str(schedule.get("time") or "09:00")
    m=re.fullmatch(r"(\d{1,2}):(\d{2})",t); h,mi=(int(m.group(1)),int(m.group(2))) if m else (9,0)
    h=max(0,min(23,h)); mi=max(0,min(59,mi))
    if kind=="hourly":
        c=after.replace(minute=mi,second=0,microsecond=0)
        while c<=after: c+=_dt.timedelta(hours=1)
        return c
    c=after.replace(hour=h,minute=mi,second=0,microsecond=0)
    if c<=after: c+=_dt.timedelta(days=1)
    for _ in range(8):
        if kind=="weekdays" and c.weekday()>=5: c+=_dt.timedelta(days=1); continue
        if kind=="weekly" and c.weekday()!=int(schedule.get("day") or 0)%7: c+=_dt.timedelta(days=1); continue
        break
    return c

def describe_schedule(schedule):
    kind=schedule.get("kind","daily"); t=str(schedule.get("time") or "09:00")
    try: label=_dt.datetime.strptime(t,"%H:%M").strftime("%I:%M %p").lstrip("0")
    except ValueError: label=t
    if kind=="hourly": return f"Every hour at :{t[-2:]}"
    if kind=="weekdays": return f"Weekdays at {label}"
    if kind=="weekly": return f"Every {WEEKDAYS[int(schedule.get('day') or 0)%7].capitalize()} at {label}"
    return f"Every day at {label}"

def routine_request(prompt,now):
    """'every weekday at 8am summarize tech news' -> (schedule, task) for a
    recurring background agent; None otherwise. Reminders are handled first."""
    p=" ".join(str(prompt).split())
    if _REMIND.match(p): return None
    explicit=agent_request(p); task=explicit or p
    m=_REPEAT.search(task)
    if not m or (not explicit and (m.start()>0 or task.rstrip().endswith("?"))): return None
    found=find_when(task,now)
    if not found or not found["repeat"]: return None
    rest=strip_spans(task,found["spans"]).strip(" ,.;:-")
    rest=re.sub(r"^(?:at\s+\S+\s+)?(?:please\s+)?","",rest,flags=re.I).strip(" ,.;:-")
    if len(rest)<6: return None
    w=found["when"]
    return dict(kind=found["repeat"],time=f"{w:%H:%M}",day=found["day"] if found["day"] is not None else w.weekday()),rest[:2000]

def fmt_when(when,now):
    """'in 20 min', 'today at 5:30 PM', 'tomorrow at 9:00 AM', 'Fri 13 Dec at 9:00 AM'."""
    secs=(when-now).total_seconds()
    clock=when.strftime("%I:%M %p").lstrip("0")
    if 0<=secs<3600: return f"in {max(1,math.ceil(secs/60))} min"
    if when.date()==now.date(): return f"today at {clock}"
    if when.date()==now.date()+_dt.timedelta(days=1): return f"tomorrow at {clock}"
    return f"{when:%a} {when.day} {when:%b} at {clock}"

# -------------------------------------------------------------- dictation ---

_SPOKEN=((r"question mark","?"),(r"exclamation (?:mark|point)","!"),(r"full stop","."),(r"semi-?colon",";"),(r"comma",","))
_NOUNISH=set("a an the this that each every any some same short long trial grace waiting time given certain first second third last next "
             "whole entire cooling notice transition reporting billing probation rest my your his her our their its sigmoid transverse".split())
_FILLER=re.compile(r"(?:(?<=^)|(?<=[\s,.!?]))(?:um+|uh+|erm+|uhm+|hmm+|uh-huh)(?=[\s,.!?]|$)[,.]?",re.I)
def clean_dictation(text):
    """Whisper text ready to type: spoken 'new line' / 'new paragraph' become
    line breaks, filler sounds go, spacing is tidied."""
    t=" ".join(str(text).split())
    if not t: return ""
    t=re.sub(r"\s*\b(?:new|next) paragraph\b[,.!]?\s*","\n\n",t,flags=re.I)
    t=re.sub(r"\s*\bnew line\b[,.!]?\s*","\n",t,flags=re.I)
    t=_FILLER.sub("",t)
    for words,mark in _SPOKEN:   # "comma", "question mark"… said out loud (Whisper may add its own punctuation around them)
        t=re.sub(r"[ \t]*[,.]?[ \t]*\b(?:"+words+r")\b[,.!?]?",mark,t,flags=re.I)
    # "period" and "colon" are ordinary words too: only at the end of a line, and not after "a", "the", "long"…
    for word,mark in (("period","."),("colon",":")):
        def spoken(m,mark=mark):
            return m.group(0) if (m.group(1) or "").lower() in _NOUNISH else (m.group(1) or "")+mark
        t=re.sub(r"(\b[\w']+)?[ \t]*[,.]?[ \t]*\b"+word+r"\b[,.!?]?(?=[ \t]*(?:\n|$))",spoken,t,flags=re.I)
    t=re.sub(r"[ \t]+"," ",t); t=re.sub(r" ?\n ?","\n",t); t=re.sub(r"\s+([,.!?;:])",r"\1",t); t=re.sub(r"([,.!?;:])(?=[A-Za-z])",r"\1 ",t)
    t=re.sub(r"^[,.;:\s]+","",t)
    t=re.sub(r"([.!?])(?=[,.!?])","",t)
    t=re.sub(r"(^|\n|[.!?] )([a-z])",lambda m:m.group(1)+m.group(2).upper(),t)
    return t.strip(" ")

# ---------------------------------------------------------------- usage ---

def low_usage(limits):
    """Requests left today if they're running low (10% or 15, whichever is
    larger), else None. limits: Usage.models[model]."""
    if not isinstance(limits,dict): return None
    left,total=limits.get("remaining-requests"),limits.get("limit-requests")
    if not isinstance(left,int) or not isinstance(total,int) or total<=0: return None
    return left if left<=max(15,total*.1) else None

# -------------------------------------------------------------- following ---

def follow_target(mouse,area,offset=(22,22),box=(30,30)):
    """Where the companion sits next to the mouse: below-right, flipping to the
    other side near a screen edge. area: (x, y, w, h) of the mouse's screen."""
    mx,my=mouse; ax,ay,aw,ah=area; ox,oy=offset; bw,bh=box
    x=mx+ox if mx+ox+bw<=ax+aw else mx-ox-bw*.6
    y=my+oy if my+oy+bh<=ay+ah else my-oy-bh*.6
    return (max(ax,min(ax+aw-bw,x)),max(ay,min(ay+ah-bh,y)))

# ---------------------------------------------------------------- drawing ---

def sketch_ellipse(rect,n=48,seed=0):
    """Points of a hand-drawn loop around rect (l, t, r, b): a little more than
    one turn, slightly wobbly, starting top-right like a pen would."""
    l,t,r,b=rect; cx,cy=(l+r)/2,(t+b)/2; rx=max(6.0,(r-l)/2*1.18+6); ry=max(6.0,(b-t)/2*1.25+6)
    rnd=(math.sin(seed*12.9898)*43758.5453)%1
    out=[]
    for i in range(n+1):
        a=-math.pi/3+i/n*math.tau*1.12
        k=1+.05*math.sin(a*2+rnd*6)+.025*math.sin(a*5+rnd*3)+(i/n)*.06
        out.append((cx+math.cos(a)*rx*k,cy+math.sin(a)*ry*k))
    return out

def arrow_head(tip,tail,size=14.0):
    """The two barb ends of an arrowhead at tip, pointing away from tail."""
    dx,dy=tip[0]-tail[0],tip[1]-tail[1]; d=math.hypot(dx,dy) or 1.0; ux,uy=dx/d,dy/d
    return [(tip[0]-ux*size+(-uy)*size*.6,tip[1]-uy*size+ux*size*.6),(tip[0]-ux*size-(-uy)*size*.6,tip[1]-uy*size-ux*size*.6)]
