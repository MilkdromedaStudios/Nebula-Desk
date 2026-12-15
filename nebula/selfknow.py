"""Who Nebula is and what it can do: answers about itself, and the changes to
its own settings that the user asks for ("stop following me", "open settings").
Pure functions; the controller applies the results."""
import re
from . import __version__

MAKER = "Milkdromeda Studios"

# Sent to the model only when a request is about Nebula itself.
ABOUT = f"""About you: you are Nebula (Nebula Desk {__version__}, made by {MAKER}), an AI buddy that lives on the user's Windows desktop as a glowing companion next to their cursor, with a search bar on the taskbar. Answer questions about yourself from this, accurately and with personality; never invent features you don't have.
What you can do:
- See the screen when "Screen vision" is on, and read the current app's buttons and menus. Point at things and draw on screen: circles, boxes, arrows, underlines and highlights.
- Find what the user names ("circle the play button", "where's the settings icon?").
- Walk the user through a task one step at a time, waiting while they do each step ("walk me through…").
- Click, type, press keys, scroll and open apps when asked ("click Save", "open Spotify"), and keep going for a few rounds until it's done. Esc stops.
- Search the web and read pages for current facts.
- Voice: hold Ctrl+Alt+V to talk to you; you can read replies aloud. Hold Ctrl+Alt+D to dictate into any app.
- Reminders ("remind me to stretch in 20 minutes"), routines ("every weekday at 9 …"), notes, email drafts, calendar events and Notion pages.
- Memory: "remember …", "what do you remember?", "forget …". Background agents: "agent: research …" works on its own and reports back.
- You're also a pet: the user can pet, feed and play with you in Companion home.
Where things are: Ctrl+Alt+Space opens the search bar from anywhere. The tray icon's menu has Assistant (screen vision, click and type, drawing, read replies aloud, AI provider), Companion (follow my cursor, pet appearance, companion home, show or hide), Hub (agents, routines, reminders, notes, memory) and Help (tour, last reply, updates), then Settings. Settings has pages: Assistant, AI provider, Companion, Voice, Tools and apps, Memory and agents, Search bar, Privacy and updates.
"nebula_settings" is how you're set up right now. When the user asks you to change how you behave, do it yourself with "nebula": a list of {{"set":"follow"|"vision"|"draw"|"read_aloud","on":true|false}}, {{"set":"style","value":"brief"|"balanced"|"detailed"}} or {{"open":"settings"|"hub"|"tour"|"companion"|"updates","page":"settings page or hub tab"}}. follow = tag along next to the mouse; vision = screen vision (the user confirms turning it on). Say in a step what you changed. Never change anything the user didn't ask for."""

SETTINGS_PAGES = ("Assistant", "AI provider", "Companion", "Voice", "Tools and apps", "Memory and agents", "Search bar", "Privacy and updates")
HUB_TABS = ("Agents", "Routines", "Reminders", "Notes", "Memory")
_PAGE_WORDS = (("AI provider", r"provider|api|keys?|models?|groq|openai|ollama"), ("Voice", r"voice|microphone|mic|talk|speech|dictat\w*"),
               ("Companion", r"companion|cursor|pet|follow\w*|motion|look"), ("Memory and agents", r"memory|memories|agents?"),
               ("Search bar", r"search ?bar|taskbar|placement"), ("Privacy and updates", r"privacy|data|updates?"),
               ("Tools and apps", r"tools?|apps?|web|notion|email|calendar"), ("Assistant", r"assistant|vision|screen|draw\w*|click\w*|replies|style"))

_ME = r"(?:you|nebula)"
_MOUSE = r"(?:me|my (?:cursor|mouse|pointer))"
_ABOUT = re.compile(
    r"\b(?:who|what) are you\b|\bwho(?:'s| is) nebula\b|\byour (?:name|version|features?|tools?|abilities|skills|capabilities|commands|hotkeys?|(?:keyboard )?shortcuts?)\b"
    r"|\bwho (?:made|built|created|developed|designed|programmed) " + _ME + r"\b|\bwhat (?:can|could|do) " + _ME + r" do\b|\bwhat are you (?:able|capable|for|good at)\b"
    r"|\bhow (?:do|can|should) i (?:use|talk to|call|summon|reach|turn|switch|make|get|set|change|stop|hide|show|move|customi[sz]e) " + _ME + r"\b"
    r"|\b(?:your|nebula'?s) (?:settings|preferences|options|tray(?: icon| menu)?|menus?)\b|\bfollow(?:ing)? " + _MOUSE + r"\b|\bscreen vision\b"
    r"|\b(?:read|say) (?:your |the )?(?:replies|answers|everything) (?:out loud|aloud)\b|\btalk ?back\b|\bcompanion home\b|\bpet appearance\b"
    r"|\b(?:take|show|give) (?:me )?the tour\b|^(?:help|help me|what's new|whats new|what is new|what's new in nebula)$")

def about_self(prompt):
    """True when the request is about Nebula itself: who it is, what it can do,
    or how to use or change it."""
    s = " ".join(str(prompt).lower().split()).strip(" .!?…")
    return len(s) <= 300 and bool(_ABOUT.search(s))

def _onoff(s):
    if re.search(r"\b(?:turn|switch) off\b|\bdisable\b|\b(?:stop|quit|no more|don't|do not)\b|\boff$", s): return False
    if re.search(r"\b(?:turn|switch) on\b|\benable\b|\bstart\b|\bon$", s): return True
    return None

def _page(s, choices=SETTINGS_PAGES):
    for name, rx in _PAGE_WORDS:
        if name in choices and re.search(r"\b(?:" + rx + r")\b", s): return name
    return None

def self_command(prompt):
    """A plain request to change Nebula itself, handled on this PC without the
    AI: (kind, value). kind is follow / vision / actions / draw / read_aloud
    (value True or False), style ("brief", "balanced" or "detailed"),
    open (("settings", page), ("hub", tab), "tour", "companion", "updates")
    or about ("intro", "abilities", "version", "maker", "help"). Else None."""
    s = " ".join(str(prompt).lower().split()).strip(" .!?…")
    s = re.sub(r"^(?:hey |ok |okay )?(?:nebula[, ]+)?(?:please |can you |could you |would you |will you )?", "", s)
    s = re.sub(r"(?:,? please|,? nebula|,? thanks?(?: you)?)$", "", s).strip(" .!?,")
    if not s or len(s) > 90: return None
    # Following the mouse
    if re.fullmatch(r"(?:follow|come with|stick with|stay (?:with|near|next to|close to)|tag along(?: with)?|hang out (?:with|next to)) " + _MOUSE + r"(?: around)?", s):
        return ("follow", True)
    if re.fullmatch(r"(?:stop|quit|don'?t|do not) (?:following|follow)(?: " + _MOUSE + r")?(?: around)?|(?:go|stay|wait) (?:back )?(?:to|in|on) (?:the |your )?(?:taskbar|search ?bar|bar)", s):
        return ("follow", False)
    if re.fullmatch(r"(?:turn|switch) (?:on|off) follow(?:ing)?(?: " + _MOUSE + r")?(?: mode)?|(?:enable|disable) follow(?:ing)?(?: " + _MOUSE + r")?(?: mode)?|follow(?:ing)?(?: " + _MOUSE + r")? (?:mode )?(?:on|off)", s):
        return ("follow", _onoff(s))
    # Switches
    for kind, rx in (("vision", r"screen vision|vision"), ("actions", r"click(?:ing)? and typ(?:e|ing)|actions"),
                     ("draw", r"drawing(?: on (?:my |the )?screen)?|draw(?:ing)? on (?:my |the )?screen"),
                     ("read_aloud", r"talk ?back|read(?:ing)? (?:replies |answers |everything )?(?:out loud|aloud)|voice replies|spoken replies")):
        if re.fullmatch(r"(?:(?:turn|switch) (?:on|off)|enable|disable) (?:the |your )?(?:" + rx + r")|(?:" + rx + r") (?:on|off)", s):
            return (kind, _onoff(s))
    if re.fullmatch(r"(?:read|say) (?:your |the )?(?:replies|answers|everything) (?:out loud|aloud)(?: from now on)?", s): return ("read_aloud", True)
    if re.fullmatch(r"(?:stop|don'?t|do not) (?:reading|read) (?:your |the )?(?:replies |answers |everything )?(?:out loud|aloud)", s): return ("read_aloud", False)
    # Reply length
    if re.fullmatch(r"(?:be|keep it|keep (?:your )?(?:replies|answers) |answer|reply|talk)\s*(?:more )?(?:brief|briefer|short|shorter|concise|less wordy)(?: from now on)?", s): return ("style", "brief")
    if re.fullmatch(r"(?:be|answer|reply|explain)\s*(?:more )?(?:detailed|thorough|in more detail|longer)(?: from now on)?", s): return ("style", "detailed")
    # Opening Nebula's own windows
    m = re.fullmatch(r"(?:open|show(?: me)?|go to|take me to) (?:your |nebula'?s |the )?(?:(.+?) )?(?:settings|preferences|options)(?: page)?", s)
    if m and (not m.group(1) or _page(m.group(1))): return ("open", ("settings", _page(m.group(1) or "")))
    if re.fullmatch(r"(?:open|show(?: me)?) (?:your |nebula'?s |the )?hub", s): return ("open", ("hub", "Agents"))
    if re.fullmatch(r"(?:take|show|give|start)(?: me)? (?:the |a |your )?tour|tour", s): return ("open", "tour")
    if re.fullmatch(r"(?:open|show(?: me)?) (?:your |the )?companion home|companion home", s): return ("open", "companion")
    if re.fullmatch(r"(?:check for|look for|are there any|any) updates?|update (?:yourself|nebula)", s): return ("open", "updates")
    # Questions about Nebula
    if re.fullmatch(r"(?:who|what) are you|who(?:'s| is) nebula|what(?:'s| is) your name|introduce yourself|tell me about yourself", s): return ("about", "intro")
    if re.fullmatch(r"what (?:can|could) (?:you|nebula) do(?: for me)?|what are you (?:able to do|capable of|good at|for)|what do you do|what are your (?:features|abilities|skills|capabilities|tools)|help|help me|what can i (?:ask|say)(?: you)?", s):
        return ("about", "abilities")
    if re.fullmatch(r"what(?:'s| is) your version|what version (?:are you|is this|of nebula is this)|which version are you", s): return ("about", "version")
    if re.fullmatch(r"who (?:made|built|created|developed|designed|programmed) (?:you|nebula)", s): return ("about", "maker")
    if re.fullmatch(r"(?:what are )?your (?:hotkeys|shortcuts|keyboard shortcuts)|what are the (?:hotkeys|shortcuts)", s): return ("about", "help")
    return None

def about_reply(topic):
    """Nebula's own answer about itself, as a few bubbles."""
    if topic == "version": return (f"I'm Nebula Desk {__version__}. I check for updates on my own; tray → Help → Check for updates looks right now.",)
    if topic == "maker": return (f"I was made by {MAKER}. I'm Nebula Desk {__version__}, your desktop buddy.",)
    if topic == "help":
        return ("Ctrl+Alt+Space opens my search bar from anywhere. Hold Ctrl+Alt+V to talk to me, and hold Ctrl+Alt+D to dictate into any app.",
                "Esc stops whatever I'm doing. Right-click my tray icon for everything else: Assistant, Companion, Hub, Help and Settings.")
    if topic == "abilities":
        return ("I can see your screen when you let me, find what you name, and point at it or circle it. Try “circle the play button”.",
                "Say “walk me through…” and I'll guide you one step at a time. Or ask me to click, type and open apps for you; Esc stops me.",
                "I also search the web, set reminders and routines, take notes, draft emails and events, remember things you tell me, and run background agents.",
                "Hold Ctrl+Alt+V to talk to me, or Ctrl+Alt+D to dictate anywhere. Ask me to change my settings too, like “stop following me”.")
    return (f"I'm Nebula, your desktop buddy from {MAKER}. I tag along next to your cursor, see your screen when you let me, and point the way.",
            "I can circle and point at things, walk you through tasks, click and type for you, and keep reminders, notes and memories. Ask “what can you do?” for more.")

def parse_self(items):
    """Validated changes the model asked to make to Nebula itself."""
    out = []
    for d in (items if isinstance(items, list) else [])[:8]:
        if not isinstance(d, dict): continue
        key = str(d.get("set") or "").strip().lower(); what = str(d.get("open") or "").strip().lower()
        if key in ("follow", "vision", "draw", "read_aloud") and isinstance(d.get("on"), bool):
            out.append(dict(set=key, on=d["on"]))
        elif key == "style" and d.get("value") in ("brief", "balanced", "detailed"):
            out.append(dict(set="style", value=d["value"]))
        elif what in ("settings", "hub", "tour", "companion", "updates"):
            page = str(d.get("page") or "").strip()
            pages = SETTINGS_PAGES if what == "settings" else HUB_TABS if what == "hub" else ()
            page = next((p for p in pages if p.lower() == page.lower()), None) or (_page(page.lower(), pages) if what == "settings" and page else None)
            out.append(dict(open=what, page=page or ("Agents" if what == "hub" else None)))
    return tuple(out[:3])

def describe(change):
    """A short confirmation of one change, for Nebula to say."""
    kind, value = change
    if kind == "follow": return "Okay, I'll follow your cursor around." if value else "Okay, I'll wait in the search bar until you need me."
    if kind == "vision": return "Screen vision is on. I'll look when a request needs it." if value else "Screen vision is off. I won't look at your screen."
    if kind == "actions": return "Okay, I'll click and type when you ask me to. Esc stops me." if value else "Okay, I won't click or type anymore. I'll just point the way."
    if kind == "draw": return "Okay, I'll draw on your screen to show you things." if value else "Okay, no more drawing on your screen."
    if kind == "read_aloud": return "Okay, I'll read my replies aloud." if value else "Okay, I'll only talk back when you talk to me."
    if kind == "style": return {"brief": "Got it, I'll keep it short.", "detailed": "Got it, I'll go into more detail.", "balanced": "Got it."}[value]
    return ""
