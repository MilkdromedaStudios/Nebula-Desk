<p align="center"><img src="assets/nebula.png" width="96" alt="Nebula Desk icon"></p>

# Nebula Desk

**A second cursor for your Windows desktop.**  
Milkdromeda Studios · v0.11.3 · Windows 10/11 x64

Nebula is a tray-first AI desktop guide. It has its own animated cursor, adopts the taskbar Search box as a smart search bar, sees your screen when you allow it, and can click and type for you, but only when you ask.

<p align="center"><img src="docs/preview-search.png" width="640" alt="Smart search bar"></p>

## Downloads

Download the latest version from [GitHub Releases](https://github.com/MilkdromedaStudios/Nebula-Desk/releases). Once installed, Nebula updates itself (see Updates below):

- `NebulaDesk-Setup-x64.exe` installs for the current user only, with an optional desktop shortcut and an option to start when you sign in.
- `NebulaDesk-Portable-x64.zip`: extract it and run `NebulaDesk.exe`.

The installer is unsigned, so SmartScreen may warn you. `SHA256SUMS.txt` lists the checksums.

## Quick start

1. Install [Python 3.12 x64](https://www.python.org/downloads/windows/).
2. Run `setup.bat` once. For later launches, double-click `run.vbs` (no console).
3. Right-click the Nebula tray icon → Settings and paste a [Groq API key](https://console.groq.com/keys).
4. Click the Nebula search box on the taskbar or press **Ctrl+Alt+Space**. Enable screen vision in Settings if you want screen-aware pointing.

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

Nebula is now a little expressive cursor pet by default. The sparkle in the search bar briefly shows a face and then returns to the sparkle, and the flying default cursor blinks, smiles, and looks curious or thoughtful. Left-click the tray icon (or right-click → **♥ Companion home…**) to open a small tray-anchored popover, rename it, pet it, feed it Stardust, or play a short desktop flight. Click outside or press Escape to dismiss. After a reply disappears, the companion stays on screen for eight seconds by default. In Settings → Companion, adjust the delay (0–120 seconds) or turn Return to taskbar off to keep it outside. Use Come out / Send home in the popover for manual control. Care is local and never sends a prompt to an AI provider. Completed AI tasks give 10 XP and 3 Stardust; every 50 XP is a level. Comet (level 5), Nova (15), and Celestial (30) unlock automatic cosmetic colors. There is no decay, obligation, payment or functionality gate. Progress is saved in `%LOCALAPPDATA%\NebulaDesk\companion.json`. Turn **Pet appearance** off in the tray to restore the regular cursor. Imported skins and non-default cursor styles remain unchanged. Reduce motion still works.

## Nebula's cursor

Nebula lives in the search bar. For each task, it pops out of the bar's sparkle with a burst and flies to what it wants to show you, along curved paths with a comet trail (turn it off in Settings → Cursor → Flight trail). It leans into turns, squashes as it lands, floats while it talks and ripples when it clicks. When the task is done, it spirals back into the bar and disappears, and the bar glows to show it's home.

**Its look.** Nebula points with a classic desktop arrow in a 30 px box, including its shadow. In Settings → Cursor, the preview reflects your size, style, colors, or the first frame of your own image. Choose *Nebula*, *Classic white*, *Classic black*, or *Custom colors*. Use **Default** to restore the 30 px size. Cursor images can be PNG, GIF, WebP, ICO, CUR or ANI.

**Reduce motion.** Turn this on in Settings → Cursor for instant pointer movement and fully displayed replies. Animated cursor images hold on their first frame.

If the provider's limit is reached (Groq's free plan, for example), Nebula says so and flies home to rest. The search bar then shows a countdown until the limit resets.

## Click and type, only when asked

<p align="center"><img src="docs/preview-cursor.png" width="560" alt="Nebula cursor"></p>

- Nebula acts only when your prompt asks it to, for example "click Save", "type my address into this box" or "open Notepad and type hello". Questions such as "where do I click?" only get pointing and explaining. Code and the model's instructions both enforce this.
- It takes at most 6 actions per request, paced so you can watch each one. Allowed actions are click, double-click, right-click, scroll, type, key combinations (never the Windows key), launching a Start app, and a short wait.
- **Your mouse stays yours.** Clicks and scrolling go through Windows UI Automation: Nebula invokes, toggles, selects or focuses the element directly, so you can keep moving your mouse. Only when an element doesn't support that does Nebula borrow the pointer for about 20 ms and put it straight back. Typing stops if you switch to another window, so it never types into the wrong place.
- Clicking needs Screen vision, or Read app controls (see Tools). Press **Esc** or choose Tray → **Stop** to end an action sequence straight away. You can turn the feature off in Settings or from the tray.

## Talk to Nebula

Click the mic at the right of the search bar, or press **Ctrl+Alt+V** from anywhere, and just talk. Nebula listens until you pause for about a second. You can also click the mic again, or press Esc to cancel. It then transcribes what you said with Groq's Whisper (`whisper-large-v3-turbo`) using your existing key, and handles it exactly as if you'd typed it and pressed Enter: "open Spotify" opens it, and "what's the best coding agent by benchmark?" asks Nebula.

- The microphone is only open while the mic button is lit. Nebula never listens in the background.
- If nobody speaks within about 7 seconds, nothing is uploaded, and Nebula suggests checking the microphone.
- Settings → Voice has three options. **Send when I stop talking** can be turned off so your words wait in the bar for you to edit first. **Language** can be set if auto-detect mishears you. Voice can also be turned off completely.

### Talk back

When you talk to Nebula, it answers out loud too. Each bubble stays up until Nebula has finished saying it. Esc stops it talking. Settings → Voice → **Talk back** can be set to *When I talk to it* (the default), *Always* or *Off*.

**Natural voice.** For a voice that sounds like a person rather than a classic Windows voice, go to Settings → Voice → **Natural voice** → **Download**. It's a one-time 255 MB download from Hugging Face. The voice is [Supertonic 2](https://huggingface.co/Supertone/supertonic-2) by Supertone, and it runs entirely on your PC: free, offline, and none of your Groq limit. A typical reply is ready in well under a second, and speech starts after the first sentence. There are ten voices to choose from (*Natural · Woman 1–5*, *Man 1–5*), plus the speaking speed and a Test button. Speaking English, Spanish, Portuguese, French or Korean? Set Settings → Voice → Language and Nebula speaks with the right accent. The voice loads when you press the mic and frees its memory (about 300 MB) after five idle minutes. Until it's downloaded, or if it ever fails, Nebula uses a built-in Windows voice. Pick a Windows voice in the Voice list to keep using one.

## Making your Groq limit last

Nebula keeps the number of Groq requests and tokens per answer low:

- **Each answer shows its cost.** Tray → Last reply ends with something like "Groq: 2 requests · 3,100 tokens". When Groq reports it, the tray tooltip and Settings → Groq usage show how many requests you have left today. Steps you see on screen aren't requests: an answer with six steps is still one request.
- **Free web search first.** Nebula searches DuckDuckGo first, then Groq's own browser search, then Wikipedia. Groq's search runs a second model over whole web pages, which is the biggest single use of your limit, so it's only a fallback.
- **Less to send.** The screenshot is 1280 px instead of 1920 px, which roughly halves its cost. Search results, pages, app control lists, OCR text and earlier turns are all trimmed. Nebula is told each tool call costs you, and makes at most 2 calls per round and 3 rounds.
- **Less reserved.** gpt-oss models run with low reasoning effort. Each answer reserves 1,500 output tokens, or 4,096 when you ask for code, instead of 4,096 every time. Groq counts reserved tokens against your per-minute limit.
- **Earlier changes still apply.** The screen is only looked at when it's needed, the model list is cached, and voice replies never touch Groq.

## Knows what day it is

Every request includes today's date and time. Nebula knows it's 2026, not the year its training data stops, and treats "latest", "best", ranking, news and price questions as things to look up rather than answer from memory.

## Screen vision, only when it's needed

With Screen vision on, Nebula first decides whether the request needs the screen, before taking any screenshot. Greetings are answered locally with no provider, web, OCR or app-control calls. General questions do not include the active app's title or screenshot. A small, fast model (gpt-oss-20b) then decides whether your request is actually about what's on screen. A question like "What is the best coding agent by benchmark?" is answered without the screenshot: no OCR runs, no image is uploaded, and the faster text model answers. "What's this error?" or "where's the Save button?" uses the screenshot as before. Obvious references to the screen ("on my screen", "this window", "click here") skip the check. If the check fails, Nebula answers without capturing. Web tools are offered only when a lookup or current information is relevant, never just because the screen contains text.

## Tools: web search, app controls and learning

Nebula decides for itself when a tool would help, and shows what it's doing in its thinking bubble ("Searching the web for…", "Reading support.microsoft.com…", "Looking at Notepad's controls…"). Each tool can be turned off in Settings → Tools.

- **Search the web.** Nebula looks things up when it isn't sure, when the answer may have changed recently, or when it doesn't know how to use some software. It uses Groq's built-in browser search with your existing key, with DuckDuckGo and Wikipedia as fallbacks, and can read a page it found. The pages it relied on are listed under "Sources" in Tray → Last reply. It never opens addresses on your PC or local network.
- **Read app controls.** Nebula can list the buttons, menus, tabs and fields of the app you're using through Windows UI Automation. That lets it point at, and when you ask, click the right control even with Screen vision off. It reads labels only, never what's typed in fields.
- **Learn from what works.** Once Nebula has had to research or inspect to work out how to do something, it saves a short how-to, such as "Notepad: turn on word wrap → Format menu → Word Wrap". The how-to is saved only if the task then finishes without an error. Next time a similar request comes up in that app, Nebula starts from its note. The notes stay on this PC in `%LOCALAPPDATA%\NebulaDesk\skills.json`, and Settings → Tools → Forget all clears them.

Web pages, search results and control labels count as information only. They can't tell Nebula to do anything, and they never unlock clicking or typing you didn't ask for.

## AI providers

Nebula uses Groq by default, because its free plan is enough for everyday use. You can switch to another provider, or to your own server, in Settings → **AI provider**. Each one keeps its own API key and model, so switching back and forth costs nothing. Switch any time from **Tray → AI provider**, which lists the providers you've set up.

- **Presets:** Groq, OpenAI, Google Gemini, Anthropic Claude, OpenRouter, Mistral, DeepSeek, xAI Grok, Cerebras, Together AI, plus Ollama and LM Studio running on your own PC. Pick one, paste its key (each preset links to where you get one) and you're done. *Automatic* picks a sensible model from your account. Press **Load** to choose a specific one.
- **Custom:** press **＋** to add any OpenAI-compatible API: give it a name, its address (usually ending in `/v1`), an optional key and a model. Addresses must use `https://`, except servers on this PC or your local network, so a key is never sent unencrypted over the internet.
- **Screen model:** when Nebula looks at your screen, it uses the same model, a separate vision model you pick, or *None (text only)*. With *None*, it reads the screen with on-device text detection instead. If a model turns out not to accept screenshots, tools or JSON mode, Nebula notices, retries without them and remembers.
- **Voice input** needs a provider that can transcribe speech (Groq or OpenAI). With another provider active, Nebula uses your saved Groq or OpenAI key just for transcription.
- Web search uses DuckDuckGo and Wikipedia with every provider. Groq's built-in browser search is only available with Groq.

## API keys and updates

- API keys are encrypted for your Windows account (DPAPI) and stored in `%LOCALAPPDATA%\NebulaDesk`, with a copy in Windows Credential Manager. Each provider's key is kept separately, and all of them survive restarts and updates.
- Nebula checks [GitHub Releases](https://github.com/MilkdromedaStudios/Nebula-Desk/releases) shortly after it starts, then every 6 hours. You can turn this off in Settings. When an update exists, the tray offers it. Nebula downloads the installer, checks its SHA-256 against the release's `SHA256SUMS.txt`, then installs silently and reopens. You can also check from Tray → Check for updates or from Settings, or skip a version.

## Tray-only behavior

There's no main window, console or taskbar button. The cursor is click-through; the speech card and search bar are tool overlays. Left-click a speech card to copy its full message to the clipboard without taking keyboard focus. A brief Copied confirmation appears. Settings open only when you choose them. On first launch, a tray notification asks for your API key. Turn on Launch with Windows in Settings if you want it to start with Windows.

## Capabilities

- An animated vector cursor that lives in the search bar, sharp at every DPI. See Nebula's cursor above.
- A modern, compact Fluent-style interface with toggle switches, grouped settings cards, elevation shadows and a real multi-size app icon (`assets/nebula.ico`).
- You can use your own cursor image: PNG, JPG, GIF, ICO, CUR, ANI or WebP. Animated formats work.
- Groq is checked for available models at request time: GPT-OSS for text and Qwen 3.8 27B for vision.
- Optional local OCR and screenshot analysis, opt-in, captured only when you send a prompt.
- Code generation for review and copying. Nebula never runs code.

## Build

To publish a release, bump `__version__` in `nebula/__init__.py` and merge the change to `main`. The Release workflow then tests, packages and publishes `v<version>`, creating the tag. Versions that are already released are skipped.


Run `build.bat` to test and package `dist/NebulaDesk/NebulaDesk.exe` with the Nebula icon. After a brand change, regenerate the icon with `python tools/make_icon.py`. Keep the whole output directory. The EXE uses windowed mode.

## Windows Insider compatibility

Designed for stable and Insider Beta Windows builds using documented Win32 calls and best-effort UI Automation rather than private Explorer hooks. Taskbar placement can change across builds. Actual interactive verification on an Insider machine is still required; no claim of bug-free operation. See [QA checklist](QA.md).

## Privacy

Nebula sends your requests to the AI provider you chose (Groq by default) and to no one else. With screen vision off, only prompts and recent conversation context go to the provider. With vision on, the current monitor image (unless the screen model is *None*) and OCR text also go to it, but only for requests that need them. For other requests, only the prompt goes to a small model that decides, and the screenshot is discarded on this PC. Close private windows before you send a prompt. Clicks and typing use the standard Windows `SendInput` API, only for actions you asked for. Nebula refuses the Windows key and never runs generated code. With Search the web on, Nebula's search queries go to DuckDuckGo (or Groq's browser search or Wikipedia as fallbacks), and the pages it reads are fetched from this PC. With Read app controls on, the name and title of the app you're using and the labels of its controls go to the provider when Nebula inspects it. Learned skills never leave this PC except as context for your own requests. Voice: audio is recorded only while the mic is lit and is sent to Groq or OpenAI for transcription. Nothing is kept on this PC. Spoken replies are made on this PC, by the natural voice or by Windows, and sent nowhere. The natural voice's files come from huggingface.co, pinned to one version and checked against SHA-256 checksums before use. The update check sends an anonymous request to the GitHub API.

See LICENSE. The optional natural voice model is Supertonic 2 by Supertone Inc., downloaded separately under the [OpenRAIL-M license](https://huggingface.co/Supertone/supertonic-2/blob/main/LICENSE), which includes use restrictions. Nebula's code that runs it is MIT.
