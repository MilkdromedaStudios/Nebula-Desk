<p align="center"><img src="assets/nebula.png" width="96" alt="Nebula Desk icon"></p>

# Nebula Desk

**A second cursor for your Windows desktop.**  
Milkdromeda Studios · v0.13.1 · Windows 10/11 x64

Nebula is a tray-first AI desktop buddy. It tags along next to your mouse with its own animated cursor, adopts the taskbar Search box as a smart search bar, sees your screens when you allow it, and points the way: it walks you through tasks one step at a time, draws on your screen, and can click and type for you, but only when you ask. Hold a key to talk to it or to dictate into any app. It remembers what you tell it, reminds you, and runs background agents that research, write and organize while you keep working.

**What's new in 0.12:** step-by-step walkthroughs that wait for you · drawing on screen · every monitor · autopilot until it's done · hold-to-talk and dictation · memory · reminders, notes and routines · background agents · email, calendar and Notion drafts · a hub for all of it · a companion that follows your cursor.

**0.12.1:** finds what you name on screen, icons included ("circle the play button") · answers with Groq's larger model by default · every build is checked with Microsoft Defender before release.

**0.13:** follows your cursor by default · knows who it is and what it can do, and changes its own settings when you ask ("stop following me", "open voice settings") · circles whatever it points at · tray menu and Settings sorted into categories, with a settings search.

**0.13.1:** a new guided tour and a **Meet Nebula** window that shows everything Nebula can do, by category, with examples to try.

<p align="center"><img src="docs/preview-search.png" width="640" alt="Smart search bar"></p>

## Downloads

Download the latest version from [GitHub Releases](https://github.com/MilkdromedaStudios/Nebula-Desk/releases). Once installed, Nebula updates itself (see Updates below):

- `NebulaDesk-Setup-x64.exe` installs for the current user only, with an optional desktop shortcut and an option to start when you sign in.
- `NebulaDesk-Portable-x64.zip`: extract it and run `NebulaDesk.exe`.

### If Windows or your browser warns you

Nebula Desk isn't code-signed yet, so Windows doesn't know who published it:

- **"Windows protected your PC"** (SmartScreen): choose **More info**, then **Run anyway**.
- **Your browser says the download may be harmful:** open its downloads list and choose **Keep**.
- **An antivirus calls it a virus:** that's a false positive. Every release is built in the open by GitHub Actions from this repository and is scanned with Microsoft Defender before it's published, including everything a real install puts on disk. In Windows Security, go to Protection history and choose **Allow** (or restore it from your antivirus's quarantine). Please also [open an issue](https://github.com/MilkdromedaStudios/Nebula-Desk/issues) saying which antivirus and what it said.

`SHA256SUMS.txt` lists the checksum of each download.

## Quick start

1. Install [Python 3.12 x64](https://www.python.org/downloads/windows/).
2. Run `setup.bat` once. For later launches, double-click `run.vbs` (no console).
3. Right-click the Nebula tray icon → Settings and paste a [Groq API key](https://console.groq.com/keys).
4. Click the Nebula search box on the taskbar or press **Ctrl+Alt+Space**. After the tour, Nebula asks once whether it may see your screen (Screen vision): say yes for screen-aware pointing. Change it any time from Tray → **Assistant**.
5. First launch plays a guided tour of about a minute and a half. Nebula introduces itself, opens its **Meet Nebula** window and circles each thing it can do, background agents included. **Next ›** speeds it up; Esc or **Skip the tour** ends it. Tray → **Help** → **Take the tour** replays it, and **Help** → **What can Nebula do?** opens the window any time. Click an example in it to try it straight away.

<p align="center"><img src="docs/preview-tour.png" width="640" alt="The tour: Nebula circles the Background agents card of its Meet Nebula window and explains it"></p>

| Shortcut | What it does |
| --- | --- |
| **Ctrl+Alt+Space** | Ask Nebula (focus the search bar) |
| **Hold Ctrl+Alt+V** | Talk to Nebula; let go to send. A quick tap listens until you pause |
| **Hold Ctrl+Alt+D** | Dictate: what you say is typed into the app you're in |
| **Esc** | Stop an action, a walkthrough, autopilot, listening or speech |

## Smart search bar

Nebula adopts the taskbar Search box in place. It doesn't add a second bar beside it:

- **Exact fit.** Windows UI Automation finds the native Search box. Nebula sits on its exact bounds, takes its pill shape on Windows 11 and follows the taskbar's light or dark theme.
- **Auto-hide aware.** The bar is anchored to the taskbar, not the screen, so it slides away and back with an auto-hiding taskbar and is clipped to the taskbar's monitor. While you're typing, it stays visible. Floating and manual bars move up out of the taskbar's way.
- **One box, several results.** As you type, a Start-style flyout ranks results:

| You type | Best match |
| --- | --- |
| `notep`, `vsc`, `open edge` | Open the app (all Start apps, including Store apps) |
| `bluetooth`, `wallpaper` | The matching Settings page |
| `12*(3+4)` | Instant answer; Enter copies it |
| `how do I…?`, `explain this`, `click Save` | Ask Nebula |
| anything | Search files in Windows, or search the web |

Use ↑/↓ and Enter to choose a result, or Esc to close. When Search is an icon, Nebula becomes a sparkle button that opens the same flyout. Settings → *Windows Search style* → **Use search box** switches Windows to the full box, the same per-user setting as Windows Settings → Taskbar → Search.

The Win key still opens normal Start search, and Nebula steps aside while Start is open. No Explorer injection and no keyboard hooks.

## Your companion

Nebula is a little expressive cursor pet by default. The sparkle in the search bar briefly shows a face and then returns to the sparkle, and the flying default cursor blinks, smiles, and looks curious or thoughtful. Left-click the tray icon (or right-click → **♥ Companion home…**) to open a small tray-anchored popover, rename it, pet it, feed it Stardust, or play a short desktop flight. Click outside or press Escape to dismiss. After a reply disappears, the companion stays on screen for eight seconds by default. In Settings → Companion, adjust the delay (0–120 seconds) or turn Return to taskbar off to keep it outside. Use Come out / Send home in the popover for manual control. Care is local and never sends a prompt to an AI provider. Completed AI tasks give 10 XP and 3 Stardust; every 50 XP is a level. Comet (level 5), Nova (15), and Celestial (30) unlock automatic cosmetic colors. There is no decay, obligation, payment or functionality gate. Progress is saved in `%LOCALAPPDATA%\NebulaDesk\companion.json`. Turn **Pet appearance** off in the tray to restore the regular cursor. Imported skins and non-default cursor styles remain unchanged. Reduce motion still works.

**Follows your cursor.** By default Nebula sits beside your mouse, tagging along as you move, so it's right there when you ask. It's click-through, so it never gets in the way, and it flips sides near screen edges. When a task is done it comes back to your cursor. To have it wait in the search bar instead, say "stop following me", untick Tray → **Companion** → **Follow my cursor**, or choose Settings → Companion → **Where Nebula waits** → *In the search bar*. ("Follow me" brings it back.) Return to taskbar and Stay out for apply when it waits in the search bar.

## Nebula's cursor

When Nebula waits in the search bar, it pops out of the bar's sparkle with a burst and flies to what it wants to show you, along curved paths with a comet trail (turn it off in Settings → Companion → Flight trail). It leans into turns, squashes as it lands, floats while it talks and ripples when it clicks. When the task is done, it spirals back into the bar and disappears, and the bar glows to show it's home.

**Its look.** Nebula points with a classic desktop arrow in a 30 px box, including its shadow. In Settings → Companion, the preview reflects your size, style, colors, or the first frame of your own image. Choose *Nebula*, *Classic white*, *Classic black*, or *Custom colors*. Use **Default** to restore the 30 px size. Cursor images can be PNG, GIF, WebP, ICO, CUR or ANI.

**Reduce motion.** Turn this on in Settings → Companion for instant pointer movement and fully displayed replies. Animated cursor images hold on their first frame.

If the provider's limit is reached (Groq's free plan, for example), Nebula says so and flies home to rest. The search bar then shows a countdown until the limit resets.

## Knows itself

Ask Nebula about itself and it knows: "who are you?", "what can you do?", "what are your shortcuts?", "which version are you?". Those simple questions are answered on your PC straight away, even before you've added an API key. Deeper ones ("how do I make you read replies aloud?") go to your AI provider along with a short manual of Nebula's features, menus and settings, and how it's set up right now, so the answer is accurate.

It can also change its own settings when you ask:

| Say | What happens |
| --- | --- |
| "follow me", "stop following me" | Tags along next to your mouse, or waits in the search bar |
| "turn on screen vision" | Asks you to confirm, then turns it on |
| "turn off click and type", "turn on drawing" | Flips that switch |
| "read your replies out loud", "turn off talk back" | Reads every reply aloud, or only when you talk to it |
| "be brief", "be more detailed" | Changes the reply style |
| "open voice settings", "open the hub", "take the tour", "check for updates" | Opens it |

Nebula confirms each change, and the tray menu updates to match. It never turns on screen vision without asking you.

## Walkthroughs that wait for you

Ask "walk me through turning on dark mode" or "show me how to add a printer", and Nebula guides you one step at a time. It flies to what to click, circles it, and says what to do. Then it waits. When you've clicked (or pressed Enter), it looks at the screen again and shows the next step, until it says you're done. If a step didn't work, it notices on the next look and helps you get back on track.

- "How do I…" questions about something on screen become walkthroughs automatically; questions that don't need the screen get a normal answer.
- Nebula never clicks for you during a walkthrough; you do each step. Clicks on Nebula's own bubble or search bar don't count.
- Esc or Tray → Stop ends it. It also ends after 15 steps or three idle minutes. Turn walkthroughs off in Settings → Assistant → **Walk me through it**.

## Draws on your screen

While it explains, Nebula can draw like a teacher with a pen: a loop around a button, a box around a section, an arrow pointing the way, an underline, or a marker highlight, with a short label. Drawings are sketched in, see-through to your clicks, never captured in Nebula's own screenshots, and fade when the step ends. Whatever Nebula points at gets circled, and it adds boxes, arrows, underlines and highlights to make things obvious. Ask "circle the setting I need" or "highlight where the error is". Turn it off in Settings → Assistant → **Draw on my screen**, from Tray → **Assistant**, or by saying "turn off drawing".

## Finds what you name

Ask "circle the play button", "where's the settings icon?", "highlight the search box" or "draw an arrow to Subscribe" and Nebula finds it and draws around it:

1. **The app's own controls first.** Nebula reads the names of the controls in the app you're using through Windows UI Automation, deep inside web pages too, so a video player's ▶ button is found by its name ("Play (k)"). It knows what apps call their icons: a gear might be named *Preferences*, a ✕ *Close*, ⋮ *More options*. When one control clearly fits, Nebula shows it instantly, with no request to your AI provider.
2. **Then by looking.** If no control fits, for example in a game, Nebula asks the vision model just where that one thing is, then takes a second, zoomed-in look to pin it down. That's two small requests.
3. **Otherwise it explains.** If it still can't find it, Nebula answers normally with the app's controls in hand, and tells you what it sees and where the thing usually is.

Finding something always looks at your screen, even with no screen words in the request. "Click the play button" also reads the controls first, so it clicks the right one.

## Every monitor

Settings → Assistant → **Look at** → *All my screens* lets Nebula see every monitor (the one under your mouse first), so it can point, draw and click across screens. The default, *Screen under my mouse*, sends less data per request. If a provider's model only accepts one image, Nebula notices and keeps just your mouse's screen.

## Click and type, only when asked

<p align="center"><img src="docs/preview-cursor.png" width="560" alt="Nebula cursor"></p>

- Nebula acts only when your prompt asks it to, for example "click Save", "type my address into this box" or "open Notepad and type hello". Questions such as "where do I click?" only get pointing and explaining. Code and the model's instructions both enforce this.
- It takes at most 6 actions per request, paced so you can watch each one. Allowed actions are click, double-click, right-click, scroll, type, key combinations (never the Windows key), launching a Start app, and a short wait.
- **Your mouse stays yours.** Clicks and scrolling go through Windows UI Automation: Nebula invokes, toggles, selects or focuses the element directly, so you can keep moving your mouse. Only when an element doesn't support that does Nebula borrow the pointer for about 20 ms and put it straight back. Typing stops if you switch to another window, so it never types into the wrong place.
- Clicking needs Screen vision, or Read app controls (see Tools). Press **Esc** or choose Tray → **Stop** to end an action sequence straight away. You can turn the feature off in Settings or from the tray.
- **Keeps going until it's done.** For tasks that take more than one look ("open Notepad, turn on word wrap and type my shopping list"), Nebula acts, looks at the result, and continues, for up to 3 more rounds by default (Settings → Assistant → **Keep going until it's done**, 0–6). Each round shows "Round 2", "Round 3"… in the bubble. Rounds only continue while Nebula is actually acting, and Esc stops it at any point.

## Talk to Nebula

**Hold Ctrl+Alt+V** from anywhere, say what you want, and let go: Nebula comes to your mouse with a live waveform while it listens. Or tap the shortcut (or click the mic at the right of the search bar) and Nebula listens until you pause for about a second. Tap again to finish early, or press Esc to cancel. It then transcribes what you said with Groq's Whisper (`whisper-large-v3-turbo`) using your existing key, and handles it exactly as if you'd typed it and pressed Enter: "open Spotify" opens it, and "what's the best coding agent by benchmark?" asks Nebula.

- The microphone is only open while the mic button is lit. Nebula never listens in the background.
- If nobody speaks within about 7 seconds, nothing is uploaded, and Nebula suggests checking the microphone.
- Settings → Voice has three options. **Send when I stop talking** can be turned off so your words wait in the bar for you to edit first. **Language** can be set if auto-detect mishears you. Voice can also be turned off completely.

### Dictation

**Hold Ctrl+Alt+D** in any app (email, chat, a document, a form) and speak; when you let go, Nebula types what you said where your cursor is. It removes "um" and "uh", and understands "comma", "question mark", "exclamation mark", "new line", "new paragraph", and "period" at the end of a sentence. Turn on Settings → Voice → **Polish my dictation** to fix grammar and punctuation with your AI provider first (one small request). If you switch windows before it types, your words go to the clipboard instead. Dictated text is never sent to the assistant, only transcribed.

### Talk back

When you talk to Nebula, it answers out loud too. Each bubble stays up until Nebula has finished saying it. Esc stops it talking. Settings → Voice → **Talk back** can be set to *When I talk to it* (the default), *Always* or *Off*.

**Natural voice.** For a voice that sounds like a person rather than a classic Windows voice, go to Settings → Voice → **Natural voice** → **Download**. It's a one-time 255 MB download from Hugging Face. The voice is [Supertonic 2](https://huggingface.co/Supertone/supertonic-2) by Supertone, and it runs entirely on your PC: free, offline, and none of your Groq limit. A typical reply is ready in well under a second, and speech starts after the first sentence. There are ten voices to choose from (*Natural · Woman 1–5*, *Man 1–5*), plus the speaking speed and a Test button. Speaking English, Spanish, Portuguese, French or Korean? Set Settings → Voice → Language and Nebula speaks with the right accent. The voice loads when you press the mic and frees its memory (about 300 MB) after five idle minutes. Until it's downloaded, or if it ever fails, Nebula uses a built-in Windows voice. Pick a Windows voice in the Voice list to keep using one.

## Remembers you

Say "remember that my team is called Atlas" or "remember I prefer metric units" and Nebula keeps it, then uses it when it's relevant. "What do you remember about me?" lists it, and "forget my team" removes it. With Settings → Memory and agents → **Pick things up as we talk** on, Nebula can also save a lasting fact you mention in passing. Memory refuses passwords, PINs and card numbers, and stays on this PC in `%LOCALAPPDATA%\NebulaDesk\memory.json`. Recent conversation (six turns, kept for 12 hours) carries over a restart, so follow-ups still make sense. Manage everything in the hub's Memory tab.

## Reminders, notes and routines

- **Reminders:** "remind me to stretch in 20 minutes", "remind me to call mum tomorrow at 6pm", "remind me every weekday at 9 to check email". Nebula pops out, says it and shows a notification when it's time. These are understood on this PC, with no request to your provider.
- **Notes:** "note: buy batteries" or "jot that down" adds to your notes, which you can edit in the hub.
- **Routines** are background agents on a schedule: "every weekday at 8am summarize tech news", "every Monday at 9 plan my week from my notes". Hourly, daily, weekday and weekly schedules are supported. A routine missed while your PC was off runs once if it's under 12 hours late, otherwise it waits for next time.

Reminders and routines run while Nebula is running.

## Background agents

Start a sentence with "agent:" ("agent: compare the three quietest dishwashers under $800"), add "in the background", or choose **Run as a background agent** in the search flyout. An agent works on its own while you keep using your PC: it searches the web, reads pages, writes reports and drafts, prepares calendar events, email drafts and reminders, saves notes, creates Notion pages, and can tidy a folder. Up to three run at once; more wait in a queue. When one finishes, Nebula tells you with a short summary.

- Everything an agent makes goes to `Documents\Nebula Agents\<date> <task>`, with a `report.md`.
- Agents never send, buy, post or delete anything, and never run code. Files that Windows could run get `.txt` added.
- **Organizing files** only proposes moves within Desktop, Documents, Downloads and Pictures. Nothing moves until you press **Approve moves** in the hub. Files keep their names, nothing is overwritten, and **Undo moves** puts them back.
- Each agent's requests and tokens are counted separately from your own answers.

## The hub

Tray → **Hub** opens the hub on the tab you pick (Agents and routines, Reminders, Notes or Memory): start agents and see their progress, results, files and drafts; add, pause, run or remove routines; set and remove reminders; edit your notes; review what Nebula remembers.

## Apps: email, calendar, notes and Notion

Ask "draft an email to sam@example.com about Friday's demo", "put lunch with Ana on my calendar Friday at 1", or "save this to Notion". Nebula prepares it and opens it for you; it never sends anything itself.

- **Email** opens a filled-in draft in your mail app, Gmail or Outlook.com (Settings → Tools and apps). You review it and press Send.
- **Calendar** events open in your default calendar app (an .ics file, for Outlook or Windows Calendar), or as a filled-in event in Google Calendar or Outlook.com.
- **Notion:** create an internal integration at notion.so/my-integrations, share a page with it, then paste its token and the page's link in Settings → Tools and apps. Nebula and agents add new pages inside that page. The token is encrypted like your API keys.
- Nebula only prepares the kinds of things your own words asked for. Text on screen or on a web page can't make it draft an email or add an event.

## Making your Groq limit last

Nebula keeps the number of Groq requests and tokens per answer low:

- **Each answer shows its cost.** Tray → Help → Last reply ends with something like "Groq: 2 requests · 3,100 tokens". When Groq reports it, the tray tooltip and Settings → AI provider → Usage show how many requests you have left today. Steps you see on screen aren't requests: an answer with six steps is still one request.
- **Free web search first.** Nebula searches DuckDuckGo first, then Groq's own browser search, then Wikipedia. Groq's search runs a second model over whole web pages, which is the biggest single use of your limit, so it's only a fallback.
- **Less to send.** The screenshot is 1280 px instead of 1920 px, which roughly halves its cost. Search results, pages, app control lists, OCR text and earlier turns are all trimmed. Nebula is told each tool call costs you, and makes at most 2 calls per round and 3 rounds.
- **Less reserved.** gpt-oss models run with low reasoning effort. Each answer reserves 1,500 output tokens, or 4,096 when you ask for code, instead of 4,096 every time. Groq counts reserved tokens against your per-minute limit.
- **Earlier changes still apply.** The screen is only looked at when it's needed, the model list is cached, and voice replies never touch Groq.
- **Finding things for free.** When the app's controls name what you asked for, Nebula shows it without any request. Finding by looking costs one or two small requests.
- **Only the instructions it needs.** Instructions for drawing, walkthroughs, autopilot, apps, memory and spoken replies are added to a request only when that request uses them. Memory, reminders, routines and starting agents are handled on this PC with no request at all.
- **A heads-up before you run out.** When your provider reports that today's requests are nearly used up, Nebula tells you once a day (Settings → Memory and agents → **Usage heads-up**).

## Knows what day it is

Every request includes today's date and time. Nebula knows it's 2026, not the year its training data stops, and treats "latest", "best", ranking, news and price questions as things to look up rather than answer from memory.

## Screen vision, only when it's needed

With Screen vision on, Nebula first decides whether the request needs the screen, before taking any screenshot. Greetings are answered locally with no provider, web, OCR or app-control calls. General questions do not include the active app's title or screenshot. A small, fast model (gpt-oss-20b) then decides whether your request is actually about what's on screen. A question like "What is the best coding agent by benchmark?" is answered without the screenshot: no OCR runs, no image is uploaded, and the faster text model answers. "What's this error?" or "where's the Save button?" uses the screenshot as before. Obvious references to the screen ("on my screen", "this window", "click here") and requests to find or draw on something ("circle the play button") skip the check. If the check fails, Nebula answers without capturing. Web tools are offered only when a lookup or current information is relevant, never just because the screen contains text.

## Tools: web search, app controls and learning

Nebula decides for itself when a tool would help, and shows what it's doing in its thinking bubble ("Searching the web for…", "Reading support.microsoft.com…", "Looking at Notepad's controls…"). Each tool can be turned off in Settings → Tools and apps.

- **Search the web.** Nebula looks things up when it isn't sure, when the answer may have changed recently, or when it doesn't know how to use some software. It uses Groq's built-in browser search with your existing key, with DuckDuckGo and Wikipedia as fallbacks, and can read a page it found. The pages it relied on are listed under "Sources" in Tray → Help → Last reply. It never opens addresses on your PC or local network.
- **Read app controls.** Nebula can list the buttons, menus, tabs and fields of the app you're using through Windows UI Automation. That lets it point at, and when you ask, click the right control even with Screen vision off. It reads labels only, never what's typed in fields.
- **Learn from what works.** Once Nebula has had to research or inspect to work out how to do something, it saves a short how-to, such as "Notepad: turn on word wrap → Format menu → Word Wrap". The how-to is saved only if the task then finishes without an error. Next time a similar request comes up in that app, Nebula starts from its note. The notes stay on this PC in `%LOCALAPPDATA%\NebulaDesk\skills.json`, and Settings → Tools and apps → Forget all clears them.

Web pages, search results and control labels count as information only. They can't tell Nebula to do anything, and they never unlock clicking or typing you didn't ask for.

## AI providers

Nebula uses Groq by default, because its free plan is enough for everyday use. You can switch to another provider, or to your own server, in Settings → **AI provider**. Each one keeps its own API key and model, so switching back and forth costs nothing. Switch any time from **Tray → Assistant → AI provider**, which lists the providers you've set up.

- **Presets:** Groq, OpenAI, Google Gemini, Anthropic Claude, OpenRouter, Mistral, DeepSeek, xAI Grok, Cerebras, Together AI, plus Ollama and LM Studio running on your own PC. Pick one, paste its key (each preset links to where you get one) and you're done. *Automatic* picks a sensible model from your account. Press **Load** to choose a specific one.
- **Custom:** press **＋** to add any OpenAI-compatible API: give it a name, its address (usually ending in `/v1`), an optional key and a model. Addresses must use `https://`, except servers on this PC or your local network, so a key is never sent unencrypted over the internet.
- **Models on Groq:** answers use `openai/gpt-oss-120b` (it knows far more than the 20b model and has the same free-plan limits), with `gpt-oss-20b` as the fallback and for quick checks.
- **Screen model:** when Nebula looks at your screen, it uses the same model, a separate vision model you pick, or *None (text only)*. With *None*, it reads the screen with on-device text detection instead. If a model turns out not to accept screenshots, tools or JSON mode, Nebula notices, retries without them and remembers.
- **Voice input** needs a provider that can transcribe speech (Groq or OpenAI). With another provider active, Nebula uses your saved Groq or OpenAI key just for transcription.
- Web search uses DuckDuckGo and Wikipedia with every provider. Groq's built-in browser search is only available with Groq.

## API keys and updates

- API keys are encrypted for your Windows account (DPAPI) and stored in `%LOCALAPPDATA%\NebulaDesk`, with a copy in Windows Credential Manager. Each provider's key is kept separately, and all of them survive restarts and updates.
- Nebula checks [GitHub Releases](https://github.com/MilkdromedaStudios/Nebula-Desk/releases) shortly after it starts, then every 6 hours. You can turn this off in Settings. When an update exists, the tray offers it. Nebula downloads the installer, checks its SHA-256 against the release's `SHA256SUMS.txt`, then installs silently and reopens. You can also check from Tray → Help → Check for updates or from Settings, or skip a version.

## Tray-only behavior

There's no main window, console or taskbar button. The cursor and drawings are click-through; the speech card and search bar are tool overlays. The hub and Settings open only when you choose them. Left-click a speech card to copy its full message to the clipboard without taking keyboard focus. A brief Copied confirmation appears. Settings open only when you choose them. On first launch, a tray notification asks for your API key. Turn on Launch with Windows in Settings if you want it to start with Windows.

## Capabilities

- An animated vector cursor that lives in the search bar, sharp at every DPI. See Nebula's cursor above.
- A modern, compact Fluent-style interface: a tray menu sorted into Assistant, Companion, Hub and Help; Settings in eight categories with a search box; toggle switches, settings cards, elevation shadows and a real multi-size app icon (`assets/nebula.ico`).
- You can use your own cursor image: PNG, JPG, GIF, ICO, CUR, ANI or WebP. Animated formats work.
- Groq is checked for available models at request time: GPT-OSS for text and Qwen 3.8 27B for vision.
- Optional local OCR and screenshot analysis, opt-in, captured only when you send a prompt.
- Code generation for review and copying. Nebula never runs code.

## Build

To publish a release, bump `__version__` in `nebula/__init__.py` and merge the change to `main`. The Release workflow then tests, packages and publishes `v<version>`, creating the tag. Versions that are already released are skipped.


Run `build.bat` to test and package `dist/NebulaDesk/NebulaDesk.exe` with the Nebula icon. It compiles PyInstaller's bootloader for Nebula when Visual Studio's C++ build tools are installed: the stock bootloader is shared with countless other programs and is often flagged by antivirus. The exe carries its name, publisher and version, and isn't UPX-packed. Releases also run `tools/defender_check.ps1`, which scans the build, does a real install and scans everything it installed, and won't publish if Microsoft Defender flags anything. To check an existing release, run the Windows build workflow by hand with its tag. After a brand change, regenerate the icon with `python tools/make_icon.py`. Keep the whole output directory. The EXE uses windowed mode.

## Windows Insider compatibility

Designed for stable and Insider Beta Windows builds using documented Win32 calls and best-effort UI Automation rather than private Explorer hooks. Taskbar placement can change across builds. Actual interactive verification on an Insider machine is still required; no claim of bug-free operation. See [QA checklist](QA.md).

## Privacy

Nebula sends your requests to the AI provider you chose (Groq by default) and to no one else. With screen vision off, only prompts and recent conversation context go to the provider. With vision on, the current monitor image (unless the screen model is *None*) and OCR text also go to it, but only for requests that need them. For other requests, only the prompt goes to a small model that decides, and the screenshot is discarded on this PC. Close private windows before you send a prompt. Clicks and typing use the standard Windows `SendInput` API, only for actions you asked for. Nebula refuses the Windows key and never runs generated code. With Search the web on, Nebula's search queries go to DuckDuckGo (or Groq's browser search or Wikipedia as fallbacks), and the pages it reads are fetched from this PC. With Read app controls on, the name and title of the app you're using and the labels of its controls go to the provider when Nebula inspects it. Learned skills never leave this PC except as context for your own requests. Voice: audio is recorded only while Nebula shows it's listening (the lit mic or the waveform by your mouse) and is sent to Groq or OpenAI for transcription. Nothing is kept on this PC. Dictation types only into the window you started in, and with Polish on, the transcribed text also goes to your AI provider. With *All my screens* on, screenshots of every monitor go to the provider for requests that need the screen. Memory, recent conversation, reminders, routines, notes and the agent list are kept in `%LOCALAPPDATA%\NebulaDesk`; memories relevant to a request are sent with it. Background agents send their task, and what they find on the web, to your provider; their files stay in `Documents\Nebula Agents`. Notion pages are sent to Notion only when you or an agent create one. Settings → Privacy and updates → **Erase my data** forgets memories, recent conversation, reminders, routines, notes, the agent list and learned skills. Spoken replies are made on this PC, by the natural voice or by Windows, and sent nowhere. The natural voice's files come from huggingface.co, pinned to one version and checked against SHA-256 checksums before use. The update check sends an anonymous request to the GitHub API.

See LICENSE. The optional natural voice model is Supertonic 2 by Supertone Inc., downloaded separately under the [OpenRAIL-M license](https://huggingface.co/Supertone/supertonic-2/blob/main/LICENSE), which includes use restrictions. Nebula's code that runs it is MIT.
