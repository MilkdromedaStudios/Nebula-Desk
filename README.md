<p align="center"><img src="assets/nebula.png" width="96" alt="Nebula Desk icon"></p>

# Nebula Desk

**A second cursor for your Windows desktop.**  
Milkdromeda Studios · v0.4.0 · Windows 10/11 x64

Nebula is a tray-first AI desktop guide. It has its own animated cursor, adopts the taskbar Search box as a smart search bar, sees your screen when you allow it, and can click and type for you, but only when you ask.

<p align="center"><img src="docs/preview-search.png" width="640" alt="Smart search bar"></p>

## Downloads

Download v0.4.0 from [GitHub Releases](https://github.com/MilkdromedaStudios/Nebula-Desk/releases/tag/v0.4.0):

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

## Click and type, only when asked

<p align="center"><img src="docs/preview-cursor.png" width="560" alt="Nebula cursor"></p>

- Nebula acts only when your prompt asks it to, for example "click Save", "type my address into this box" or "open Notepad and type hello". Questions such as "where do I click?" only get pointing and explaining. Code and the model's instructions both enforce this.
- It takes at most 6 actions per request, paced so you can watch each one. Allowed actions are click, double-click, right-click, scroll, type, key combinations (never the Windows key), launching a Start app, and a short wait.
- Clicking needs Screen vision. After each click, Nebula puts your mouse back where it was.
- Press **Esc**, move the mouse, or choose Tray → **Stop** to end it straight away. You can turn the feature off in Settings or from the tray.

## Tray-only behavior

There's no main window, console or taskbar button. The cursor, its speech card and the search bar are click-through or tool overlays. Settings open only when you choose them. On first launch, a tray notification asks for your API key. Turn on Launch with Windows in Settings if you want it to start with Windows.

## Capabilities

- A new vector cursor: a gradient pointer with a soft shadow and glow, a thinking orbit, a click ripple and a "Nebula" tag, sharp at every DPI. It moves along smooth eased paths.
- A modern, compact Fluent-style interface with toggle switches, grouped settings cards, elevation shadows and a real multi-size app icon (`assets/nebula.ico`).
- You can use your own cursor image: PNG, JPG, GIF, ICO, CUR, ANI or WebP. Animated formats work.
- Groq is checked for available models at request time: GPT-OSS for text and Qwen 3.8 27B for vision.
- Optional local OCR and screenshot analysis, opt-in, captured only when you send a prompt.
- Code generation for review and copying. Nebula never runs code.
- Your API key is stored in Windows Credential Manager.

## Build

To publish a release, bump `__version__` in `nebula/__init__.py` and merge the change to `main`. The Release workflow then tests, packages and publishes `v<version>`, creating the tag. Versions that are already released are skipped.


Run `build.bat` to test and package `dist/NebulaDesk/NebulaDesk.exe` with the Nebula icon. After a brand change, regenerate the icon with `python tools/make_icon.py`. Keep the whole output directory. The EXE uses windowed mode.

## Windows Insider compatibility

Designed for stable and Insider Beta Windows builds using documented Win32 calls and best-effort UI Automation rather than private Explorer hooks. Taskbar placement can change across builds. Actual interactive verification on an Insider machine is still required; no claim of bug-free operation. See [QA checklist](QA.md).

## Privacy

With screen vision off, only prompts and recent conversation context go to Groq. With vision on, the current monitor image and OCR text also go to Groq. Close private windows before you send a prompt. Clicks and typing use the standard Windows `SendInput` API, only for actions you asked for. Nebula refuses the Windows key and never runs generated code.

See LICENSE.
