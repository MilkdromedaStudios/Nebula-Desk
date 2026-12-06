# Windows QA checklist

Automated tests cover pure logic, model selection, malformed coordinates, multi-monitor coordinate mapping, search bounds and ANI parsing. They do not prove desktop integration. Run on Windows 11 stable and the actual Insider Beta build; record OS build, DPI and results.

- Launch using run.vbs and the built EXE: tray icon, no console, no taskbar app button, no main window.
- Click the replacement's center, edges and rounded corners: native Search must not open. Type a prompt and press Enter.
- Press Win and type Notepad: normal Start search works. Escape returns to desktop.
- Verify Ctrl+Alt+Space, duplicate launch, Quit, Explorer restart, auto-hide, top/bottom/side taskbar, 100/125/150/200% DPI and multiple monitors. Test manual fallback when native Search is hidden.
- Enter invalid API key, simulate no network and rate limits; the UI must recover without freezing.
- Enable vision intentionally, verify current monitor coordinate alignment and no capture while idle.
- Test PNG, CUR, ANI, animated GIF, bad files, and changes in cursor size.
- Confirm every message remains visible for three seconds after typing finishes, then fades.
- Inspect Task Manager and Alt+Tab; only intentional tool overlays and explicitly opened dialogs should exist.

- With native Search set to icon only and icon + label, verify Nebula covers the detected control and opens its prompt panel; click each corner and verify no native Search opens. Repeat with Search box at 125/150% DPI. Verify the placement status in the tray.
- Inspect the glass UI against light and dark wallpapers: readable text, rounded panels, no native title bar on settings/reply/prompt, no taskbar button. Confirm Win and Win+S still work while Nebula input is focused.

## v0.4 checks

- Auto-hide taskbar: the adopted bar slides out and back with the taskbar, with no lag trail and nothing left at the screen edge. While typing, the bar stays visible after the taskbar hides. Repeat with the taskbar on a second monitor.
- Smart bar: `notep` opens Notepad; `open edge` opens Edge; `bluetooth` opens Bluetooth settings; `2^10` shows 1,024 and Enter copies it; a question goes to Nebula; "Search files & more in Windows" opens Start search with the text. Esc returns focus to the previous app.
- Light and dark system themes: the bar matches the taskbar. Icon-only Search shows the sparkle button, and its flyout takes keyboard focus.
- Actions: "where do I click to save?" only points. "click Save" (with vision on) clicks once and puts the mouse back. "open Notepad and type hello" launches Notepad and types. Esc and moving the mouse both stop a sequence, and so does Tray → Stop. An elevated foreground window reports that the input was blocked.
- Icon: the EXE, tray icon (100/150/200% DPI), notifications and Alt+Tab all show the Nebula icon.
