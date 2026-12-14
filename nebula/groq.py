"""API basics shared by the agent and its tools (Groq by default, or whichever
OpenAI-compatible provider is active), plus a usage meter fed by the
provider's own rate-limit headers."""
import threading, math
from contextlib import contextmanager
from .core import parse_wait, fmt_wait
BASE="https://api.groq.com/openai/v1"
active={"name":"Groq"}   # display name of the provider in use, for messages

class RateLimited(RuntimeError):
    """The provider's rate limit was hit; `wait` is seconds until it resets (or None)."""
    def __init__(self,wait=None):
        self.wait=wait
        super().__init__(active["name"]+" rate limit reached. Try again in "+fmt_wait(wait)+".")

class RequestCancelled(RuntimeError):
    pass

_retry=threading.local()

@contextmanager
def retry_scope(cancel, notify, attempts=3):
    """A worker-local budget. Retry only the exact failed API call, not tools
    already completed or any desktop action. notify(seconds,attempt); zero
    means resuming. Event.wait allows immediate cancellation."""
    previous=getattr(_retry,"state",None)
    _retry.state=dict(cancel=cancel,notify=notify,remaining=attempts,attempt=0)
    try: yield
    finally: _retry.state=previous

def request_with_retry(fn,*args,**kwargs):
    state=getattr(_retry,"state",None)
    while True:
        if state and state["cancel"].is_set(): raise RequestCancelled("Stopped.")
        response=fn(*args,**kwargs)
        if state and state["cancel"].is_set(): raise RequestCancelled("Stopped.")
        if response.status_code!=429 or not state or state["remaining"]<=0: return response
        try: check(response)
        except RateLimited as e:
            state["remaining"]-=1; state["attempt"]+=1
            wait=e.wait
            if wait is None or not math.isfinite(wait): wait=60*2**(state["attempt"]-1)
            # Honor longer server resets, but do not leave a job waiting for days.
            if wait>86400: raise
            wait=max(1.0,wait)+.35
            state["notify"](wait,state["attempt"])
            if state["cancel"].wait(wait): raise RequestCancelled("Stopped.")
            state["notify"](0,state["attempt"])

def _int(v):
    try: return int(float(v))
    except (TypeError,ValueError): return None

_sink=threading.local()

@contextmanager
def usage_scope(sink):
    """Count this thread's requests into `sink` (a dict with requests/tokens)
    instead of the current answer's meter: background agents keep their own tally."""
    previous=getattr(_sink,"value",None); _sink.value=sink
    try: yield sink
    finally: _sink.value=previous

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
        sink=getattr(_sink,"value",None)
        with self.lock:
            if counted and sink is not None: sink["requests"]=sink.get("requests",0)+1; sink["tokens"]=sink.get("tokens",0)+(_int(used) or 0)
            elif counted: self.requests+=1; self.tokens+=_int(used) or 0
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
