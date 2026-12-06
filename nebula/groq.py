"""API basics shared by the agent and its tools (Groq by default, or whichever
OpenAI-compatible provider is active), plus a usage meter fed by the
provider's own rate-limit headers."""
import threading
from .core import parse_wait, fmt_wait
BASE="https://api.groq.com/openai/v1"
active={"name":"Groq"}   # display name of the provider in use, for messages

class RateLimited(RuntimeError):
    """The provider's rate limit was hit; `wait` is seconds until it resets (or None)."""
    def __init__(self,wait=None):
        self.wait=wait
        super().__init__(active["name"]+" rate limit reached. Try again in "+fmt_wait(wait)+".")

def _int(v):
    try: return int(float(v))
    except (TypeError,ValueError): return None

class Usage:
    """Requests and tokens per answer, and what Groq says is left
    (x-ratelimit-*: requests per day, tokens per minute) per model."""
    def __init__(self): self.lock=threading.Lock(); self.models={}; self.begin()
    def begin(self):
        with self.lock: self.requests=0; self.tokens=0
    def record(self,r):
        h=getattr(r,"headers",None) or {}
        try: data=r.json() if r.ok else {}
        except Exception: data={}
        model=data.get("model") if isinstance(data,dict) else None
        used=(data.get("usage") or {}).get("total_tokens") if isinstance(data,dict) else None
        counted=isinstance(data,dict) and ("choices" in data or "text" in data) or getattr(r,"status_code",0)==429   # not /models
        with self.lock:
            if counted: self.requests+=1; self.tokens+=_int(used) or 0
            limits={k:_int(h.get("x-ratelimit-"+k)) for k in ("limit-requests","remaining-requests","limit-tokens","remaining-tokens")}
            if model and any(v is not None for v in limits.values()): self.models[model]=limits
    def summary(self):
        with self.lock: r,t=self.requests,self.tokens
        if not r: return ""
        return f"{active['name']}: {r} request{'s' if r!=1 else ''}"+(f" · {t:,} tokens" if t else "")
    def left(self,model):
        """'812 of 1,000 requests left today' for a model, if Groq told us."""
        m=self.models.get(model) or {}
        if m.get("remaining-requests") is None or not m.get("limit-requests"): return ""
        return f"{m['remaining-requests']:,} of {m['limit-requests']:,} requests left today"

usage=Usage()

def api_error(r):
    """(code, message, failed_generation) from an OpenAI-style error body."""
    try: e=r.json().get("error") or {}
    except Exception: e={}
    if not isinstance(e,dict): e={"message":str(e)}
    return str(e.get("code") or e.get("type") or ""), " ".join(str(e.get("message") or "").split())[:200], str(e.get("failed_generation") or "")

def check(r):
    usage.record(r)
    name=active["name"]
    if r.status_code in (401,403): raise RuntimeError(f"{name} rejected your API key. Open Settings → AI provider.")
    if r.status_code==429:
        h=r.headers
        wait=next((w for w in (parse_wait(h.get(k)) for k in ("retry-after","x-ratelimit-reset-requests","x-ratelimit-reset-tokens")) if w is not None),None)
        raise RateLimited(wait)
    if r.status_code==404: raise RuntimeError(f"{name} doesn't have that model (or the server address is wrong). Check Settings → AI provider.")
    if r.status_code in (400,422):
        _,why,_=api_error(r)
        raise RuntimeError(f"{name} couldn't handle that request" + (f": {why}" if why else ".") + " Try again, or rephrase it.")
    if not r.ok: raise RuntimeError(f"{name} HTTP {r.status_code}. Check model access and limits.")
