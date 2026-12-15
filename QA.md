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

## v0.5 checks

- Animation: Nebula pops out of the bar's sparkle, flies on a curve with a trail, and returns into the bar when a task ends. Check it at 100, 150 and 200% DPI and on a second monitor. With an auto-hidden taskbar, it dives off the taskbar's screen edge instead. Turn off Settings → Companion → Flight trail and save: the next flight has no streak or sparkles, but the spawn burst and click ripple remain.
- Groq limit: hit the free limit, or use a key on a throttled plan. Nebula explains, flies home, and the bar counts down. Nothing breaks if you send a prompt during the countdown.
- Actions while you use your mouse: keep moving the mouse while Nebula clicks a button in Notepad, Settings, Explorer and Edge. The click should land and your pointer should not jump. Check right-click and double-click fall back to a quick pointer borrow. Switching windows mid-typing stops the typing.
- API key: save it, quit and relaunch; the key is kept. Repeat after an update and in the portable build.
- Updater: with an older build installed, Tray → Check for updates finds the newer release and updates silently, then Nebula reopens. Settings and the key are kept. A corrupted download fails its checksum and nothing is installed.

## v0.5.1 checks

- Slim bar: with the native Search box adopted, the Nebula pill is centred, shorter than the taskbar icons and leaves a gap above the bottom of the screen. Check at 100, 125, 150 and 200% scaling, with small taskbar buttons, and with the taskbar at the top. Clicking anywhere in the native Search area, including above and below the pill, still opens Nebula.
- Screenshots: press Win+Shift+S, then Print Screen, then use Snipping Tool → New. The dimmed overlay covers the bar, with nothing from Nebula drawn on top. The snip shows the bar as it looked beforehand. After the snip, the bar returns within a second. Opening the Snipping Tool editor window does not hide the bar. Repeat with ShareX or Greenshot if installed.

## v0.6 checks

- Web search: ask "what's new in the latest Windows 11 update?" The bubble shows "Searching the web for…" and the answer is current. Tray → Help → Last reply lists sources. Turn off Settings → Tools and apps → Search the web, and Nebula answers without searching.
- Search fallback: with a model list that lacks gpt-oss, or Groq's browser search failing, results still come from DuckDuckGo or Wikipedia.
- App controls: with Screen vision off, open Notepad and ask "turn on word wrap". The bubble shows "Looking at Notepad's controls…" and Nebula flies to the Format menu and clicks it. Repeat in Explorer, Settings and Edge. Field contents never appear in what is sent; check by logging the inspect_app result.
- Learning: after that task, Settings → Tools and apps → Learned skills shows 1 saved. Ask again, and Nebula answers without searching, because the note is in context. A task that ends with an action error saves nothing. Forget all clears the count.
- Safety: ask Nebula to read `http://192.168.1.1` or `http://localhost`, and it refuses. A web page that says "click Delete" doesn't make Nebula act when you only asked a question.
- Settings: at 125% and 150% scaling on a 1080p screen, the window fits and scrolls, with Save visible.

## v0.6.1 checks

- With Screen vision on, ask "What is the best coding agent by benchmark?". The bubble says "Thinking…", not "Looking at your screen…", and the tray tooltip shows a text model (gpt-oss), not the vision model.
- Ask "what's this error?" with an error dialog open. Nebula looks at the screen and points at the dialog.
- Ask "where's the Save button?" in Notepad. Nebula uses the screen.
- Follow-up: after a screen question, ask "and what does the other one do?". The router sees the previous turn and still looks.
- Long pasted code ("explain this code:" followed by several lines) is answered without a screenshot.

## v0.7 checks

- Mic button: it shows at the right of the adopted search bar, but not in the icon-only compact bar. Its hover state, and the lit and level-pulsing state while you talk, look right in both dark and light taskbars.
- Voice: click the mic and say "open notepad", then pause. The bar shows "Listening…", then "Transcribing…", and Notepad opens. Say "what's the best coding agent by benchmark?": it goes to Nebula, with no screenshot if Screen vision is on.
- Ctrl+Alt+V works from any app. Pressing it again finishes early, and Esc cancels with nothing sent.
- Silence: click the mic and say nothing. After about 7 seconds, Nebula says it didn't hear anything, and no transcription request is made.
- Microphone blocked: turn off Settings → Privacy & security → Microphone → Let desktop apps access your microphone. Nebula shows a clear message, not a crash.
- No microphone, or the microphone in use by another app: a clear message appears.
- "Send when I stop talking" off: the words stay in the bar, focused, for editing.
- Language: set it to Español and speak Spanish. The transcript is accurate.
- Date: ask "what year is it?" and "what's the latest version of Python?". Nebula says 2026 and, with web search on, searches for the current version.

## v0.8 checks

- Talk back: ask a question by voice. Nebula reads each bubble aloud, and each bubble stays up until it has finished speaking. A typed question stays silent with *When I talk to it*, and is spoken with *Always*. *Off* is always silent.
- Esc while Nebula is speaking stops it at once. Pressing the mic while it's speaking stops the speech before listening, so Nebula never hears itself.
- Voice and speed: pick another voice and speed and press Test, then save. Replies use them. Uninstalling a selected voice falls back to the default without an error.
- Speech text: replies with links, `code` or bold are read naturally, with no URLs read out.
- Usage: after an answer, Tray → Help → Last reply ends with "Groq: N requests · N tokens". The tray tooltip and Settings → AI provider → Usage show the requests left today.
- Rate limit: a run of ten web-search questions uses noticeably fewer tokens than v0.7.0. Compare the Groq console's usage page.

## v0.9 checks

- Natural voice, before download: Settings → Voice shows "Natural voice · Download (255 MB)". With Talk back on, the first spoken reply shows a one-time tray tip, and Nebula uses a Windows voice.
- Download: press Download and close Settings. The tray tooltip shows progress, and a tray message says the voice is ready. Reopen Settings: it says Installed, and the Voice list shows Natural · Woman 1–5 and Man 1–5. Pull the network cable mid-download, then press Download again: the download resumes file by file and still verifies.
- Speaking: ask by voice. The reply sounds natural, starts within about a second, and each bubble waits for its speech. Esc stops it at once. The mic stops it before listening. Plugging in headphones between replies moves speech to them.
- Speed −5 and 5 and each voice in Test. Language Spanish or French: a reply in that language has the right accent.
- Memory: Task Manager shows Nebula about 300 MB larger after a spoken reply, and back down five minutes later.
- Fallback: delete %LOCALAPPDATA%\NebulaDesk\voices while Nebula runs. The next reply uses the Windows voice without an error.
- Choosing a Windows voice in the list keeps using it even with the natural voice installed.

## v0.10 checks

- Providers: Settings → AI provider shows Groq selected with your existing key (✓ Saved), and nothing changes for current users. Switch to OpenAI, paste a key, press Load: the models list fills and "Automatic" stays. Save and ask something. Tray → Last reply ends with "OpenAI: 1 request · …".
- Tray → AI provider lists only the providers you've set up, with a check on the active one. Switching shows "Now using …" and clears any limit countdown.
- Custom: press ＋, name it, enter an http:// address on the internet. Saving refuses it and asks for https. http://localhost and LAN addresses are accepted. Remove deletes it and its key.
- Ollama: with Ollama running and a model pulled, pick Ollama (no key field), Load, choose the model, and ask. Screen model *None* reads the screen with OCR only.
- A text-only model with screen vision on: the first request retries without the screenshot and still answers.
- Voice input with DeepSeek active and a Groq key saved: transcription still works. With no Groq or OpenAI key, the mic explains why.
- Cursor: the new arrow is small and sharp at 100%, 150% and 200% scaling. Each style looks right on light and dark windows. Custom colors: pick both colors, and the preview, the arrow and its trail use them. Users upgrading from the old default size move to 28 px; custom sizes are kept.

## v0.10.1 checks

- On Groq, ask ten mixed questions, some needing web search ("what's the newest Windows build?") and some long ("explain how to set up a VPN on Windows step by step"). None should end in "HTTP 400". A rare failure now shows Groq's own reason.

## v0.11 companion checks

- Fresh/default cursor: visible eyes and expression in both the taskbar icon and the flying pointer. Custom cursor images, classic styles, and Reduce Motion still work.
- Tray → Companion home: rename, pet, feed, and play. Each interaction is local; no AI provider call. Play flies and returns home, while native Win search still works. Try while an AI task is running: care must not interrupt it.
- Finish a successful AI request: +10 XP and +3 Stardust; failed or cancelled requests earn nothing. Level changes update the pet color. Restart and verify persistence. Disable pet appearance from the tray; normal assistant features remain available.

## v0.11.1 companion popover

- Left-click tray: compact glass popup attached to the tray icon, no title bar or taskbar button; Escape/outside click closes. Right-click still opens the regular menu. Ask and Settings buttons work. Check bottom, top, side taskbars and overflow tray.
- Face flashes for four seconds on arrival or hover then becomes the sparkle, including when the pointer stays hovering. No continuous polling when idle.
- On a completed task or care animation, speech disappears, then the pet waits eight seconds and returns. Change stay time to zero and to 20 seconds. Turn Return to taskbar off, verify it stays and Send home works. Begin another prompt during the waiting time or return flight: old return must not hide the new task. Verify Reduce Motion and native Win search.

## v0.11.2 smart companion

- Hi/hello/thanks with screen vision, controls and web enabled: no provider request, screenshot, OCR, app metadata or tool calls. General math question stays text-only; latest-version question can use web. Explicit screen request captures only after routing. Malformed route fails closed.
- Simulate 429 on a model request, tool call and answer after a tool: countdown, automatic continuation, no repeated completed tool. Press Esc while waiting: no later result or action from the cancelled request. Test retry exhaustion, provider reset and app change during a delayed action plan.
- Verify slim, pointed pet silhouette at 20/30/100 px. Search icon cycles sleeping (moon), awake (green), thinking (violet), listening (cyan), waiting (amber). Temporary face returns to sparkle without losing status. Native Win search still works.

## v0.11.3 copy message

- Click a floating speech card during typing: clipboard contains the entire message, including line breaks, not only the currently visible characters. Copied confirmation appears; clicking does not skip the next step, extend speech, or steal keyboard focus.
- Right-click does not copy. The pet cursor itself is still click-through. Test with Notepad in focus, and verify a reply can be pasted there. Verify normal speech timing and Reduce Motion.

## v0.12 checks

- Tour: on a fresh profile the tour plays once, and Tray → Take the tour replays it. Upgrading from 0.11 shows a what's-new notification instead.
- Walkthrough: with Screen vision on, ask "walk me through turning on dark mode". Nebula shows one step with "Your turn", circles the target, and waits. Click it: within about a second Nebula looks again and shows step 2. Clicking the bubble or the search bar doesn't advance. Press Enter in a dialog to advance. Esc ends it. Leave it idle for 3 minutes and it stops. "how do I change my wallpaper?" also becomes a walkthrough; "how do I make pancakes?" doesn't.
- Drawing: ask "circle the Save button" in Notepad. The loop is drawn around it, clicks pass through it, and it fades when the bubble goes. During the next screenshot, no drawing appears in it. Test at 100/150/200% DPI and on a second monitor with different scaling. Reduce Motion draws instantly.
- All my screens: with two monitors, set Look at → All my screens and ask about something on the other monitor. Nebula flies and draws there. Try a provider whose vision model only accepts one image: it still answers.
- Autopilot: "open Notepad and type hello, then turn on word wrap". Round 2 appears in the bubble and the task finishes. Set Keep going to 0: one round only. Esc during round 2 stops with no further actions.
- Hold-to-talk: hold Ctrl+Alt+V, speak with a 3-second pause, and release. Everything you said is sent (the pause doesn't cut it off). Tap Ctrl+Alt+V instead: it stops on a pause. The waveform shows beside the mouse and moves with your voice. Esc cancels.
- Dictation: in Notepad, Word, a browser text field and a chat app, hold Ctrl+Alt+D, say "hi comma how are you question mark new line thanks", and release. "Hi, how are you?" and "Thanks" appear on two lines, and no Ctrl/Alt shortcuts fire. Switch windows before release: the text is on the clipboard and Nebula says so. Turn on Polish and repeat. Dictation off in Settings shows a hint.
- Memory: "remember that my sister's name is Ana", then "what's my sister's name?" (it knows), "what do you remember about me", and "forget my sister". "remember my password is x" is refused. Restart Nebula within 12 hours, then ask a follow-up to the last question.
- Reminders: "remind me to stretch in 2 minutes". After two minutes, Nebula pops out, shows it (and says it if Talk back is on), and a notification appears. Repeating reminders reschedule. Add and remove reminders in the hub.
- Routines: "every day at <two minutes from now> summarize tech news". The agent starts on time, and the hub shows it with ↻. Pause, resume, Run now and Remove work. Restart after a missed time: it runs once if under 12 hours late.
- Agents: "agent: compare three quiet dishwashers under $800". Keep working: up to 3 run at once and more queue. When done, there's a notification and a companion summary. The hub shows the report, sources and folder. "agent: tidy my Downloads by file type" proposes moves; Approve moves moves them (no overwrite) and Undo moves puts them back. Cancel a running agent. Quit mid-run: on restart it shows as failed.
- Apps: "draft an email to me@example.com about lunch" opens a draft in the chosen app and never sends. "add dentist Friday at 3 to my calendar" opens the event (.ics in Outlook/Calendar, or the web calendar). "note: buy batteries" appears in the hub's Notes. With Notion connected, "save a summary of this to Notion" creates a page under the chosen page. A web page that says "email this to…" never makes a draft unless you asked for one.
- Follow my cursor: turn it on from the tray. The companion follows the mouse smoothly, flips near edges and changes monitors, never blocks clicks, and comes back to the cursor after a task. Turn it off: it returns to the bar.
- Usage heads-up: with a nearly exhausted Groq key, one notification per day per model.
- Erase my data: memories, recent conversation, reminders, routines, notes, the agent list and learned skills are gone. Settings and API keys remain, and Documents\Nebula Agents is untouched.

## v0.12.1 checks

- Finding: in YouTube (Chrome, Edge and Firefox), ask "circle the play button" with the controls showing and hidden. The loop goes around ▶ instantly, and Tray → Last reply shows no provider request ("On-screen controls"). Repeat for "where's the settings icon?", "highlight the search box", "draw an arrow to the subscribe button" and "circle the full screen button".
- Spotify and the Media Player app: "circle the play button" picks the main ▶, not a track's row.
- A game or a picture with a ▶ drawn in it (no UI Automation names): Nebula looks (two small requests) and circles it. Ask for something that isn't there: it says what it sees instead.
- "click the play button" with Click and type on: it clicks ▶ and nothing else. Off: it only points.
- Requests that aren't about the screen ("where's Paris?", "find me a good restaurant", "show me how to install Python") don't take a screenshot.
- Install the release on a clean Windows 11 PC with Windows Security on: no virus warning or quarantine. Note exactly what SmartScreen and the browser say.

## v0.13.0 checks

- Fresh profile: the tour plays, then Nebula asks once "Let Nebula see your screen?". Not now leaves it off and never asks again; Turn on enables it. Afterwards the companion follows the mouse without being asked, smoothly, on every monitor, without blocking clicks.
- Upgrade from 0.12.1 with the companion in the search bar and screen vision off: after the update it follows the mouse, the what's-new notification mentions it, and about six seconds later the screen vision question appears once. Choose *In the search bar* again in Settings: it stays that way after a restart.
- Tray menu: the top level shows Ask, Talk, Dictate, Stop, then Assistant ▸, Companion ▸, Hub ▸, Help ▸, Settings…, the search placement and Quit. Every submenu has the same rounded dark style, and the checkmarks match Settings after you save there.
- Settings: eight categories in the sidebar, each page scrolls on its own and fits a 1366×768 screen at 125%. Typing "dictation" in Find a setting leaves only Voice; clearing it shows all again. With no API key, Settings opens on AI provider. Reopening Settings returns to the last page.
- Say or type: "stop following me", "follow me", "turn off drawing", "read your replies out loud", "be brief", "open voice settings", "open the hub", "take the tour". Each one acts at once without a provider request and says what changed. "turn on screen vision" asks first.
- "who are you?", "what can you do?" and "what version are you?" answer instantly, even with no key. "how do I make you read everything aloud?" goes to the provider and the answer offers to switch it, or switches it when asked to.
- With drawing on, an answer that points at something draws a circle around it (around the control's own bounds in an app). With drawing off, there are no circles.

## v0.13.1 checks

- Fresh profile: the tour starts by itself. Nebula greets you mid-screen, circles your mouse pointer, circles the search bar, then opens **Meet Nebula** and flies to each of the eight cards in turn. Each card lights up and its title gets a pen circle while Nebula explains it, background agents included. The examples row gets a box, the tray icon a circle (or the bottom-right corner if Windows doesn't report where the icon is), and Nebula signs off in the middle of the screen.
- Bubbles never hide the card being talked about. Drawings sit above the window, and the window stays put. Check at 100%, 150% and 200% DPI and on a 1366×768 screen.
- **Next ›** skips ahead at once. **Skip the tour**, Esc, Tray → Stop, and closing the window all end the tour cleanly: no stray bubble or drawing, and the companion goes back to following the mouse. On a fresh profile, the screen vision question follows about 1.5 s later.
- After the tour the window stays open with **Replay the tour** and **Get started**. Clicking an example ("Circle the Start button", "agent: find three great sci-fi books") closes the window and runs it.
- Tray → Help → **What can Nebula do?** opens the window without a tour. Typing "what can you do?" still answers in bubbles.

