"""Groq API basics shared by the agent and its tools."""
from .core import parse_wait, fmt_wait
BASE="https://api.groq.com/openai/v1"

class RateLimited(RuntimeError):
    """Groq's free-plan limit was hit; `wait` is seconds until it resets (or None)."""
    def __init__(self,wait=None):
        self.wait=wait
        super().__init__("Groq rate limit reached. Try again in "+fmt_wait(wait)+".")

def check(r):
    if r.status_code==401: raise RuntimeError("Groq rejected your API key. Open Settings.")
    if r.status_code==429:
        h=r.headers
        wait=next((w for w in (parse_wait(h.get(k)) for k in ("retry-after","x-ratelimit-reset-requests","x-ratelimit-reset-tokens")) if w is not None),None)
        raise RateLimited(wait)
    if not r.ok: raise RuntimeError(f"Groq HTTP {r.status_code}. Check model access and limits.")
