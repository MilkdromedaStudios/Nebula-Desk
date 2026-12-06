"""AI providers: Groq by default, plus presets for other OpenAI-compatible APIs
and local servers, and the user's own custom endpoints. Each profile has its
own key (saved like the Groq key) and model choice; one is active at a time."""
import ipaddress, re
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Preset:
    id: str
    name: str
    base: str
    keys: str = ""                 # where to get a key
    hint: str = ""                 # key placeholder
    needs_key: bool = True
    local: bool = False
    custom: bool = False
    suggest: tuple = ()            # regexes, in order of preference, to pick a model from /models
    stt: tuple = ()                # speech-to-text models, best first
    max_param: str = "max_tokens"  # name of the output-limit parameter
    note: str = ""


PRESETS = (
    Preset("groq", "Groq", "https://api.groq.com/openai/v1", "https://console.groq.com/keys", "gsk_…",
           stt=("whisper-large-v3-turbo", "whisper-large-v3"), max_param="max_completion_tokens",
           note="Free plan. Nebula picks the models for you."),
    Preset("openai", "OpenAI", "https://api.openai.com/v1", "https://platform.openai.com/api-keys", "sk-…",
           suggest=(r"^gpt-5(\.\d+)?-mini$", r"^gpt-5(\.\d+)?$", r"^gpt-4\.1-mini$", r"^gpt-4o-mini$"),
           stt=("gpt-4o-mini-transcribe", "whisper-1"), max_param="max_completion_tokens"),
    Preset("gemini", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "https://aistudio.google.com/apikey", "AIza…",
           suggest=(r"gemini-[\d.]+-flash$", r"gemini-.*flash")),
    Preset("anthropic", "Anthropic Claude", "https://api.anthropic.com/v1", "https://console.anthropic.com/settings/keys", "sk-ant-…",
           suggest=(r"^claude-sonnet", r"^claude-haiku", r"^claude-")),
    Preset("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", "https://openrouter.ai/keys", "sk-or-…",
           suggest=(r"^openai/gpt-oss-120b$",), note="Hundreds of models; pick one below."),
    Preset("mistral", "Mistral", "https://api.mistral.ai/v1", "https://console.mistral.ai/api-keys", "",
           suggest=(r"^mistral-medium-latest$", r"^mistral-small-latest$", r"^mistral-large-latest$")),
    Preset("deepseek", "DeepSeek", "https://api.deepseek.com/v1", "https://platform.deepseek.com/api_keys", "sk-…",
           suggest=(r"^deepseek-chat$",), note="Text only: screen vision uses on-device text detection."),
    Preset("xai", "xAI Grok", "https://api.x.ai/v1", "https://console.x.ai", "xai-…", suggest=(r"^grok-.*mini", r"^grok-")),
    Preset("cerebras", "Cerebras", "https://api.cerebras.ai/v1", "https://cloud.cerebras.ai", "csk-…", suggest=(r"gpt-oss-120b", r"llama")),
    Preset("together", "Together AI", "https://api.together.xyz/v1", "https://api.together.ai/settings/api-keys", "",
           suggest=(r"gpt-oss-120b", r"(?i)llama.*instruct")),
    Preset("ollama", "Ollama (this PC)", "http://localhost:11434/v1", "https://ollama.com/download", "", needs_key=False, local=True,
           suggest=(r"^(?!.*embed).*",), note="Runs models on your own PC: free and private, but needs a capable GPU."),
    Preset("lmstudio", "LM Studio (this PC)", "http://localhost:1234/v1", "https://lmstudio.ai", "", needs_key=False, local=True,
           suggest=(r"^(?!.*embed).*",), note="Start the server in LM Studio's Developer tab first."),
)
BY_ID = {p.id: p for p in PRESETS}
CUSTOM = Preset("custom", "Custom", "", needs_key=False, custom=True, note="Any OpenAI-compatible API.")


def preset(pid):
    return BY_ID.get(pid, CUSTOM)


def check_base(url):
    """A usable API base URL: https, or http only for this PC or the local
    network (so keys never cross the internet in the clear)."""
    url = (url or "").strip().rstrip("/")
    try: u = urlsplit(url)
    except ValueError: raise ValueError("That isn't a valid web address.")
    if u.scheme not in ("http", "https") or not u.hostname: raise ValueError("Use an address like https://api.example.com/v1")
    if u.username or u.password: raise ValueError("Put the key in the API key field, not in the address.")
    if u.scheme == "http":
        host = u.hostname
        try: ok = host == "localhost" or ipaddress.ip_address(host).is_private or ipaddress.ip_address(host).is_loopback
        except ValueError: ok = host.endswith(".local") or host.endswith(".lan")
        if not ok: raise ValueError("Use https:// for servers on the internet, so your key isn't sent unencrypted.")
    return url


@dataclass
class Profile:
    """One entry in Settings → AI provider."""
    id: str
    preset: str
    name: str = ""
    base: str = ""
    model: str = ""            # "" = pick automatically
    vision: str = ""           # "" = same model, "none" = never send screenshots
    extra: dict = field(default_factory=dict)

    @property
    def kind(self): return preset(self.preset)
    @property
    def url(self): return (self.base or self.kind.base).rstrip("/")
    @property
    def label(self): return self.name or self.kind.name
    def to_dict(self): return dict(id=self.id, preset=self.preset, name=self.name, base=self.base, model=self.model, vision=self.vision)


@dataclass
class Api:
    """A profile plus its key: what requests are made with."""
    profile: Profile
    key: str = ""
    @property
    def base(self): return self.profile.url
    @property
    def name(self): return self.profile.label
    @property
    def groq(self): return self.profile.preset == "groq" and not self.profile.base
    def headers(self): return {"Authorization": "Bearer " + self.key} if self.key else {}
    def ready(self): return bool(self.key) or not self.profile.kind.needs_key and bool(self.base)


def defaults():
    return [Profile(p.id, p.id) for p in PRESETS]


def load(raw):
    """Profiles from settings: every preset once, then the user's custom ones."""
    saved = {}
    for d in raw if isinstance(raw, list) else []:
        if not isinstance(d, dict) or not re.fullmatch(r"[a-z0-9-]{1,40}", str(d.get("id", ""))): continue
        f = {k: d.get(k) if isinstance(d.get(k), str) else "" for k in ("preset", "name", "base", "model", "vision")}
        saved[d["id"]] = Profile(d["id"], f["preset"] if f["preset"] in BY_ID else "custom", f["name"][:60], f["base"][:300], f["model"][:200], f["vision"][:200])
    out = []
    for p in PRESETS:
        s = saved.pop(p.id, None)
        out.append(Profile(p.id, p.id, "", s.base if s and p.local else "", s.model if s else "", s.vision if s else ""))
    out += [s for s in saved.values() if s.preset == "custom" and s.base]
    return out


def new_custom_id(profiles):
    n = 1
    while any(p.id == f"custom-{n}" for p in profiles): n += 1
    return f"custom-{n}"


NOT_CHAT = re.compile(r"(?i)whisper|embed|tts|dall-e|moderation|transcribe|realtime|audio|image|guard|rerank|playai|orpheus|search-preview")

def chat_models(ids):
    """Models worth offering for chat, minus speech, embedding and image ones."""
    return sorted(m for m in ids if not NOT_CHAT.search(m))


def suggest(profile, available):
    """The model to use when none is chosen: Groq's own picks, else the preset's
    preferences against what the provider lists (newest name first)."""
    for rx in profile.kind.suggest:
        hits = sorted((m for m in chat_models(available) if re.search(rx, m)), reverse=True)
        if hits: return hits[0]
    return None


def as_api(x):
    """An Api from an Api or a bare Groq key (older callers)."""
    return x if isinstance(x, Api) else Api(Profile("groq", "groq"), str(x or ""))
