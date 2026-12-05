# ✦ Nebula Desk

**A second cursor for your Windows desktop.**  
Milkdromeda Studios · v0.3.0 · Windows 10/11 x64

Nebula is a tray-first AI desktop guide with an independent animated cursor, a rounded taskbar prompt bar, Groq-powered vision, local OCR and customizable cursor graphics. It never moves your real mouse.

## Downloads

Visit [GitHub Releases](https://github.com/MilkdromedaStudios/Nebula-Desk/releases) for the Windows x64 installer EXE and portable ZIP. The installer is unsigned; interactive Insider Beta verification is pending.

## Quick start

1. Install [Python 3.12 x64](https://www.python.org/downloads/windows/).
2. Run `setup.bat` once. For later launches, double-click `run.vbs` (no console).
3. Right-click the Nebula tray icon → Settings and paste a [Groq API key](https://console.groq.com/keys).
4. Click **Ask Nebula…** on the taskbar or press **Ctrl+Alt+Space**. Enable screen vision in Settings if you want screen-aware pointing.

## Windows search stays yours

| Action | Result |
| --- | --- |
| Click Nebula's search bar | Focuses Nebula; no native Search click is forwarded |
| Press Windows, then type | Normal Windows app/file search |
| Ctrl+Alt+Space | Focus Nebula |
| Tray → Quit | Removes overlays, leaves Windows unchanged |

Auto placement uses Windows UI Automation to locate and cover the full native Search control. Rounded corner pixels remain hit-testable. No Explorer injection, global keyboard remapping, Search service disabling or registry hacks. If Search appears as an icon or narrow button, Nebula covers it with a compact sparkle button which opens a small AI prompt panel. If Search is hidden or cannot be detected, Nebula displays a floating input and a tray notification; this is not a confirmed replacement until manual placement is configured. The tray shows the current placement state. To use manual replacement, open Windows Settings → Personalization → Taskbar → Search → Hide, select Manual placement in Nebula, and drag the sparkle to a free taskbar area. This does not reserve space; avoid covering pinned apps. Windows key search remains available.

## Tray-only behavior

No main dashboard, console, taskbar app button or persistent settings window. The cursor, message and search bar are tool overlays; settings and code review are opened only on demand. First launch uses a tray notification rather than a setup window. Enable startup in Settings.

## Capabilities

- Smooth eased cursor travel; real cursor untouched.
- Dark translucent graphite-glass interface (alpha tint, not native acrylic blur), rounded frameless settings and reply panels, compact AI prompt, animated message fade, typewriter text and a three-second hold after typing.
- Custom PNG, JPG, GIF, ICO, CUR, ANI and WebP images (animated formats supported).
- Groq model availability checked at request time: GPT-OSS for text and Qwen 3.8 27B for vision, subject to current free-plan access and rate limits.
- Optional local OCR and screenshot analysis, with explicit opt-in and capture only on submission.
- Code generation for review and copying, never arbitrary execution.
- Windows Credential Manager stores the API key; no API key committed to the repo.

## Build

Run `build.bat` to test and package `dist/NebulaDesk/NebulaDesk.exe`. Keep the whole output directory. The EXE uses windowed mode.

## Windows Insider compatibility

Designed for stable and Insider Beta Windows builds using documented Win32 calls and best-effort UI Automation rather than private Explorer hooks. Taskbar placement can change across builds. Actual interactive verification on an Insider machine is still required; no claim of bug-free operation. See [QA checklist](QA.md).

## Privacy

With screen vision off, only prompts and recent conversation context go to Groq. With vision on, the current monitor image and OCR text also go to Groq. Close private windows before submitting. The added cursor can point and explain only; it cannot click or execute generated code.

See LICENSE.
