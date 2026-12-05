"""Pure rules for plans, cursor animation, and taskbar geometry."""
import json, math, struct
from dataclasses import dataclass

VISION="qwen/qwen3.8-27b"
TEXT=("openai/gpt-oss-20b","openai/gpt-oss-120b")
@dataclass(frozen=True)
class Step:
    text: str
    point: tuple | None = None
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
        steps.append(Step(s["text"].strip()[:900],point))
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

def search_mode(width):
    return "compact" if width<128 else "inline"
