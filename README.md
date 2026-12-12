# Claude Usage Bar

A compact, floating Windows utility that shows your Claude.ai 5-hour session usage as a
slim always-on-top progress bar with a live countdown to the next reset.

```
┌──────────────────────────────────────────────┐
│████████████████████░░░░░░░  resets in 3h 22m │
└──────────────────────────────────────────────┘
```
---

## Features

### Core
- **Floating progress bar** — Always-on-top 27px bar showing usage % with live countdown to reset
- **Three display modes** — Floating bar (default), a thin strip on top of the taskbar, or a bar docked into the title bar of your Claude windows (see [Display Modes](#display-modes))
- **Drag-to-reposition** — Click and drag to move; position is saved automatically
- **System tray integration** — Control visibility, toggle Triple Session, access settings, and exit from the tray icon
- **Multiple colour profiles** — Fully customizable fill, background, and text colours via settings

### Monitoring
- **Adaptive polling** — Base interval (default 5 minutes) automatically increases when usage enters amber (≥80%) or red (≥90%)
- **RAG mode indicators** — Bar colour changes to amber at 80%, red at 90%; thresholds are configurable
- **Tray tooltip** — Hover the tray icon to see current usage percentage and time until session resets
- **Toast notifications** — Windows notifications fire when usage crosses configured thresholds
- **Network resilience** — On network error, bar retains last known fill level; recovers automatically on next poll

### Configuration
- **In-app settings dialog** — Adjust poll interval (1–60 min), bar width (50–400 px), colours, RAG thresholds, notifications, and triple session settings without touching config files
- **Opacity control** — Adjustable bar opacity (30–100%) for better desktop blending
- **Click-through mode** — Enable pass-through input so the bar doesn't interfere with interactions beneath it
- **Right-click context menu** — Quick access to Settings, Reconfigure, and Exit

### Session Management
- **Triple Session scheduler** — Automatically activate four staggered 5-hour sessions aligned to your working hours (default: 7 AM, 12 PM, 5 PM, 10 PM)
- **Automatic session reset detection** — Bar shows "resetting…" and resets to 0% when the 5-hour window resets
- **Setup wizard** — Three-page on-first-launch wizard for session key entry and automatic organisation discovery
- **Auth error recovery** — Clear error messaging when session key expires; quick path to reconfigure

### System Integration
- **Suspend/resume handling** — Bar re-shows automatically when system resumes from sleep
- **Always-on-top behaviour** — Never obscured by other windows unless they also use always-on-top (Windows limitation)
- **Taskbar integration** — System tray icon with menu; bar is hidden from taskbar

---

## Roadmap

See [`FUTURE-ENHANCEMENTS.md`](FUTURE-ENHANCEMENTS.md) for the complete backlog of planned features, including:
- **Tier 1** — High-value quick wins (auto-start, force-refresh, tray icon RAG colour, etc.)
- **Tier 2** — Medium-complexity features (multi-monitor support, usage history, session counting, etc.)
- **Tier 3** — Ambitious longer-term items (API tracking, sparkline visualisation, adaptive thresholds, etc.)
- **Broader tools** — Standalone utilities in the Claude ecosystem (quick-ask bar, screenshot-to-Claude, prompt library, etc.)

---

## Prerequisites

| Requirement | Version |
|-------------|---------|
| Windows     | 10 or 11 |
| Python      | 3.11 or later (tested on 3.14.2) |
| Claude.ai account | Pro, Team, or Max subscription |

Install Python from [python.org](https://www.python.org/downloads/) if needed.
Make sure to tick **"Add Python to PATH"** during installation.

---

## Installation

### Option A — Installer (no Python required)

Run `ClaudeUsageBar_Setup.exe`. It bundles Python and all dependencies, adds a Start
Menu entry and uninstaller, and offers a **"Start ClaudeUsageBar with Windows"**
checkbox (ticked by default).

- **SmartScreen warning:** the installer is unsigned, so Windows may show "Windows
  protected your PC" on first run. Click **More info → Run anyway**.
- **Your session key persists after uninstall.** Uninstalling removes the app but
  intentionally leaves your settings — including the saved `sessionKey` — in
  `%APPDATA%\ClaudeUsageBar\config.json` so a reinstall remembers them. To wipe the
  credential, delete that folder manually.

To build the installer yourself, see `packaging-plan.md`.

### Option B — Run from source

Running from source uses a Python virtual environment (venv), so the app's
dependencies stay separate from your system Python. All commands below are run from
the **project root** (the folder that contains `README.md` and `ClaudeUsageBar\`).

#### 1. Check Python is available

```powershell
py --version
```

You need 3.11 or later. If `py` isn't found, install Python from python.org (see
[Prerequisites](#prerequisites)).

#### 2. Create the virtual environment (one-time)

```powershell
py -m venv .venv
```

This creates a `.venv\` folder in the project root.

#### 3. Activate it

PowerShell:
```powershell
.\.venv\Scripts\Activate.ps1
```

Command Prompt (cmd.exe):
```bat
.venv\Scripts\activate.bat
```

Your prompt now starts with `(.venv)`. Activation only lasts for the current terminal
window, so repeat this step whenever you open a new one.

> **PowerShell says "running scripts is disabled on this system"?** Allow locally
> created scripts for your user account (one-time), then activate again:
> ```powershell
> Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
> ```

#### 4. Install the dependencies (one-time, and again after updates)

```powershell
python -m pip install --upgrade pip
python -m pip install -r ClaudeUsageBar\requirements.txt
```

This installs PyQt6, requests, pystray and Pillow into `.venv` only.

#### 5. Start the application

```powershell
cd ClaudeUsageBar
python main.py
```

The terminal stays open and shows the log output. On first launch the setup wizard
opens (see [First-time Setup](#first-time-setup)). After that, the bar appears straight
away and an icon is added to the system tray.

**Running without a console window:** use `pythonw` instead of `python`. You don't need
to activate the venv first if you call it by its full path:

```powershell
.\.venv\Scripts\pythonw.exe ClaudeUsageBar\main.py
```

The same command works as the target of a desktop shortcut or a Startup-folder
shortcut. Set the shortcut's **Start in** field to the project root. Log output still
goes to `%APPDATA%\ClaudeUsageBar\app.log`.

#### Stopping the application

Right-click the tray icon (or the bar) and choose **Exit**. Pressing **Ctrl+C** in the
terminal may not stop it, because the Qt event loop is running. If it doesn't,
close the terminal window.

#### Day-to-day

| Task | Command (from the project root) |
|------|---------------------------------|
| Start (with console) | `.\.venv\Scripts\Activate.ps1` then `python ClaudeUsageBar\main.py` |
| Start (no console) | `.\.venv\Scripts\pythonw.exe ClaudeUsageBar\main.py` |
| Update dependencies | `.\.venv\Scripts\python.exe -m pip install -r ClaudeUsageBar\requirements.txt --upgrade` |
| Leave the venv | `deactivate` |
| Rebuild the venv from scratch | Delete `.venv\`, then repeat steps 2–4 |

---

## First-time Setup

### Step 1 — Get your session key from the browser

1. Open **https://claude.ai** in Chrome, Edge, or Firefox and make sure you're logged in
2. Press **F12** to open Developer Tools
3. Go to the **Application** tab (Chrome/Edge) or **Storage** tab (Firefox)
4. Expand **Cookies** in the left panel and click **https://claude.ai**
5. Find the cookie named **`sessionKey`** — its value starts with `sk-ant-sid01-`
6. Copy the entire value (it's long — use Ctrl+A to select all in the Value field)

### Step 2 — Run the app and paste the key

Start the app: run the installed **ClaudeUsageBar** from the Start Menu, or, from
source, start it with the venv active (see
[Option B — Run from source](#option-b--run-from-source)):

```powershell
cd ClaudeUsageBar
python main.py
```

The setup wizard opens automatically on first launch. Paste the session key and click
**Test & Connect**. The app will validate the key and discover your organisation ID
automatically. Click **Start Monitoring** when the test passes.

The floating bar appears immediately after the wizard closes.

---

## Daily Use

| Action | What happens |
|--------|-------------|
| **Drag the bar** (floating mode) | Click and drag to move it anywhere on screen — position is saved |
| **Right-click the bar** (floating mode) | Context menu: Settings, Reconfigure, or Exit |
| **Drag a docked bar** (docked mode) | Moves the Claude window it is docked to |
| **Double-click a docked bar** | Maximises or restores that Claude window |
| **Right-click a docked bar** | Context menu: Settings, Reconfigure, or Exit |
| **Hover a docked bar** | Tooltip with % used and the reset time (or the error text) |
| **Left-click tray icon** | Toggle bar visibility (show / hide). In docked mode this hides or shows every docked bar |
| **Right-click tray icon** | Show/hide, Triple Session toggle, Settings, Reconfigure, or Exit |

The bar updates every 5 minutes (configurable). The countdown text ticks every second
from the cached reset timestamp — no extra network call needed.

### Reading the bar

| Bar state | Meaning |
|-----------|---------|
| Navy fill + white countdown | Normal — shows % used and time to reset |
| `—` in grey | Connected but no active session window yet |
| `Auth error · right-click to fix` | Session key expired — reconfigure to paste a new one |
| `Offline` | Network error — last known fill is retained; recovers on next poll |

In docked mode, a compact bar shows a grey `!` on error (hover for the detail), and a
wide bar shows the error text in place of the reset time.

### RAG Mode (Red Amber Green)

At 80% and 90% the colour of the bar will change to Amber and Red respectively, and the polling frequency automatically increases for more frequent updates.
You can customize the amber and red thresholds in Settings — notifications fire when usage first crosses these levels.

---

## Display Modes

Choose how the bar is shown in **Settings → Display Mode**. Only one mode is active at a
time, and switching takes effect when you click **Save** — no restart required. Colours,
RAG mode, opacity and the reset countdown style apply to every mode.

| Mode | Description |
|------|-------------|
| **Floating bar** | Default. The draggable always-on-top bar described above |
| **Taskbar strip** | A thin full-width strip sitting directly on top of the taskbar |
| **Docked to Claude windows** | A small bar in the title bar of every visible Claude window |

### Starting docked mode

1. Right-click the tray icon, or right-click any bar, and choose **Settings…**
2. Under **Display Mode**, select **Docked to Claude windows**
3. Choose **Compact** (one caption button wide, shows the %) or **Wide (% + reset)**
4. Click **Save**

The floating bar closes and a docked bar appears in each visible Claude window. No restart
is needed. To go back, select **Floating bar** (or **Taskbar strip**) and click **Save**.
The floating bar reappears at the position it was last saved in.

### Taskbar strip

- Spans the full width of the primary monitor, directly above the taskbar
- Default height is 5 px (1–20 px in Settings)
- Always click-through — use the tray icon for Settings, Reconfigure, and Exit
- Overlays the bottom pixels of maximised windows (it does not reserve screen space)
- Auto-hides while a full-screen app (video, game, F11) is in the foreground
- At 14 px or taller it also shows the percentage and reset text

### Docked to Claude windows

A bar appears in the title bar of every visible Claude window, directly left of the minimise
button and vertically centred in the title bar. It is 80% of the title-bar height in the
Claude desktop app and 100% in terminals. Choose **Compact** (one caption button wide,
shows the %) or **Wide** (% plus reset text). Each Claude window gets its own bar.

- Works with the Claude desktop app, and with Claude Code running in Windows Terminal or
  classic console windows (cmd / PowerShell)
- In a terminal the bar only shows while the active tab is a Claude Code session (detected
  from the `<glyph> <topic>` title Claude Code sets)
- Drag the bar to move the window, double-click to maximise/restore, right-click for the
  menu, hover for a tooltip
- A bar follows its window when you move, resize or snap it, and sits under any window
  that is placed on top of the Claude window
- Minimised windows, windows on other virtual desktops and windows that are closed show no
  bar. Nothing is shown at all when no Claude window is open; the tray icon still works
- Tray **Hide bar** hides every docked bar at once; **Show bar** brings them back
- Click-through mode (if enabled) makes docked bars click-through too
- Colours, RAG colours and opacity apply to docked bars, just as they do to the floating bar

#### Advanced options (`config.json` only)

Under the `"titlebar"` key:

| Field | Default | Description |
|-------|---------|-------------|
| `width_mode` | `"compact"` | `"compact"` or `"wide"` (also in Settings) |
| `wide_width` | `160` | Bar width in wide mode (logical px) |
| `gap` | `2` | Gap between the bar and the minimise button (logical px) |
| `bar_height_pct` | `80` | Bar height as a percentage of the title-bar height (Claude desktop app) |
| `terminal_bar_height_pct` | `100` | The same for terminal windows (cmd, PowerShell, Windows Terminal) |
| `compact_width_pct` | `75` | Compact bar width as a percentage of one caption button |
| `desktop_app_geometry` | `{top:0, height:44, button_width:46, right_inset:0, reserve:46}` | Title-bar geometry of the Claude desktop app, which draws its own title bar. `reserve` keeps the app's incognito (ghost) button clear |
| `dock_desktop_app` | `true` | Dock into the Claude desktop app |
| `dock_terminals` | `true` | Dock into terminals running Claude Code |
| `require_active_tab` | `true` | Terminals: only show when the active tab looks like Claude Code. Set `false` if you've disabled Claude Code's terminal title |
| `title_regex` | `"^[^\\w\\s]\\s"` | Pattern matching the Claude Code title prefix |
| `cli_process_names` | `["claude.exe"]` | Claude Code process names; add `"node.exe"` for npm-installed Claude Code |
| `terminal_classes` | Windows Terminal, console | Window classes treated as terminals |
| `class_overrides` | `{}` | Per window class `{top, height, right_inset, button_width, reserve}` (logical px) to fix placement for apps with custom title bars |

All sizes are logical pixels. They're multiplied by the scaling of the monitor each window is on (100 %, 125 %, 150 %…), so the bar keeps the same proportions on every monitor, including mixed-scaling setups.

#### Limitations

- VS Code / JetBrains integrated terminals and WSL are not supported
- Drag-forwarding doesn't work for terminals running as Administrator
- The Claude desktop app's title-bar layout was measured on one machine at 125 % scaling.
  If its bar sits in the wrong place at another scaling, adjust
  `titlebar.desktop_app_geometry`, or add an entry under `titlebar.class_overrides`

See [`display-modes-spec.md`](display-modes-spec.md) for the full design.

---

## Triple Session

Claude.ai's usage resets on a rolling 5-hour window that starts when you first send a
message in that window. If you don't send anything at the start of a window, you lose that
time. The Triple Session feature solves this by automatically sending a short message to
claude.ai at each of your scheduled session times — activating the window on your behalf.
The trigger conversation is deleted immediately after sending so it never appears in your
chat history.

### How it works

Set a **work start time** (e.g. 7:00 AM) and the app computes four session slots spaced
5 hours apart for the day:

```
Session 1:  7:00 AM – 12:00 PM
Session 2: 12:00 PM –  5:00 PM
Session 3:  5:00 PM – 10:00 PM
Session 4: 10:00 PM –  3:00 AM  (optional bonus session)
```

At each slot time the app sends a configurable prompt (default: `Hi`) using your existing
session cookie, then deletes the conversation. The 5-hour clock starts ticking from that
moment, aligned to your schedule.

### Enabling Triple Session

Right-click the tray icon and click **Triple Session: OFF** to toggle it on. The menu
updates to show your four session times for the day:

```
Triple Session: ON ✓
  7:00 AM · 12:00 PM · 5:00 PM · 10:00 PM
```

The setting is saved to config immediately — no restart required. Toggle it off the same
way when you don't need it (e.g. weekends).

### Configuration

Open **Settings** from either right-click menu to configure triple session without touching any files:

- **Enabled** checkbox — same as the tray toggle
- **First session starts at** — 24-hour time picker
- **Trigger prompt** — the message sent to activate each session

Changes take effect immediately when you click **Save**.

You can also edit `config.json` directly:

```json
"triple_session": {
  "enabled": true,
  "work_start": "07:00",
  "prompt": "Hi"
}
```

| Field | Default | Description |
|-------|---------|-------------|
| `enabled` | `false` | Turn the scheduler on or off (also togglable from tray or Settings) |
| `work_start` | `"07:00"` | Local time of session 1 — subsequent sessions are +5 h, +10 h, +15 h |
| `prompt` | `"Hi"` | Message sent to activate each session; any short text works |

> **Note:** Triple Session uses the same internal claude.ai API as the usage bar, so no
> extra API key is needed. It does consume one message from each 5-hour session window.

---

## Configuration

Most settings are accessible directly from the app via **Settings** (right-click the bar or
the tray icon):

| Setting | Range | Description |
|---------|-------|-------------|
| Poll interval | 1–60 min | How often to fetch usage from claude.ai |
| Display mode | floating / taskbar / docked | Where the bar is shown (see [Display Modes](#display-modes)) |
| Taskbar strip height | 1–20 px | Height of the taskbar strip (taskbar mode) |
| Docked bar size | compact / wide | Width of the docked bar (docked mode) |
| Bar width | 50–400 px | Width of the floating bar |
| Reset countdown style | clock / countdown | Display reset time as "Resets in 3h 22m" or "Resets at 15:30" |
| Fill colour | colour picker | Colour of the used-tokens portion (overridden by RAG mode) |
| Background colour | colour picker | Colour of the unused-tokens portion |
| Text colour | colour picker | Colour of the countdown and percentage text |
| RAG Mode enabled | checkbox | Enable/disable colour changes at amber/red thresholds |
| Amber threshold | 1–99% | Usage % where bar turns amber and polling frequency increases |
| Red threshold | 1–100% | Usage % where bar turns red and polling frequency increases further |
| Notifications enabled | checkbox | Enable/disable Windows notifications |
| Notify at amber | checkbox | Fire notification when usage reaches amber threshold |
| Notify at red | checkbox | Fire notification when usage reaches red threshold |
| Opacity | 30–100% | Bar transparency (lower = more transparent) |
| Click-through mode | checkbox | Allow mouse events to pass through the bar to windows beneath |
| Triple Session enabled | checkbox | Enable/disable the session scheduler |
| First session starts at | time picker | Work-start time for the session schedule |
| Trigger prompt | text field | Message sent to activate each session |

Changes take effect immediately when you click **Save** — no restart required.

The underlying config file is at:

```
%APPDATA%\ClaudeUsageBar\config.json
```

You can also edit it directly in any text editor (changes take effect on next launch):

```json
{
  "session_key": "sk-ant-sid01-…",
  "org_id": "your-org-uuid",
  "poll_interval_minutes": 5,
  "window": {
    "x": 1200,
    "y": 10,
    "width": 123
  },
  "colors": {
    "fill": "#14532D",
    "background": "#030A05",
    "text": "#86EFAC"
  },
  "reset_display": "countdown",
  "rag_mode": false,
  "rag_thresholds": {
    "amber": 80,
    "red": 90
  },
  "notifications": {
    "enabled": true,
    "thresholds": [80, 90]
  },
  "opacity": 1.0,
  "click_through": false,
  "display_mode": "floating",
  "taskbar_bar": {
    "height": 5
  },
  "titlebar": {
    "width_mode": "compact"
  },
  "triple_session": {
    "enabled": false,
    "work_start": "07:00",
    "prompt": "Hi"
  }
}
```

| Field | Default | Description |
|-------|---------|-------------|
| `poll_interval_minutes` | `5` | How often to fetch usage from claude.ai (1–60 minutes) |
| `window.width` | `123` | Bar width in pixels (50–400) |
| `window.x` / `window.y` | calculated | Bar position (updated automatically on drag) |
| `colors.fill` | `#14532D` | Used-tokens bar colour (hex colour code) |
| `colors.background` | `#030A05` | Unused-tokens bar colour (hex colour code) |
| `colors.text` | `#86EFAC` | Countdown and percentage text colour (hex colour code) |
| `reset_display` | `"countdown"` | How to display reset time: `"countdown"` or `"clock"` |
| `rag_mode` | `false` | Enable/disable colour changes at warning thresholds |
| `rag_thresholds.amber` | `80` | Usage % where bar turns amber (1–99) |
| `rag_thresholds.red` | `90` | Usage % where bar turns red (1–100) |
| `notifications.enabled` | `true` | Enable/disable Windows toast notifications |
| `notifications.thresholds` | `[80, 90]` | Array of percentages where notifications fire (e.g. `[80, 90]`, `[75]`, `[]`) |
| `opacity` | `1.0` | Bar opacity as decimal: 0.30–1.0 (0.30 = 30%, 1.0 = 100%) |
| `click_through` | `false` | If `true`, mouse events pass through to windows beneath the bar |
| `display_mode` | `"floating"` | `"floating"`, `"taskbar"` or `"titlebar"` |
| `taskbar_bar.height` | `5` | Taskbar strip height in pixels (1–20) |
| `titlebar.width_mode` | `"compact"` | Docked bar size: `"compact"` or `"wide"` (more `titlebar.*` keys: see [Display Modes](#display-modes)) |
| `triple_session.enabled` | `false` | Enable/disable the automatic session activation scheduler |
| `triple_session.work_start` | `"07:00"` | First session trigger time (24-hour format: `"HH:MM"`) |
| `triple_session.prompt` | `"Hi"` | Message sent to claude.ai to activate each session window |

---

## Opacity and Click-through Mode

### Opacity

The **Opacity** slider (30–100%) controls how transparent the bar is. A lower value makes the bar more see-through:

- **100%** — Fully opaque (no transparency)
- **50%** — Semi-transparent, blend with background
- **30%** — Nearly invisible, subtle presence

This is useful if the bar blocks content beneath it or you prefer it to blend into the desktop.

### Click-through Mode

When **Click-through mode** is enabled, the bar becomes transparent to mouse events — clicks and drags pass straight through to whatever window sits beneath it. This is useful if:

- You want the bar to monitor usage without blocking interactions
- You frequently click on the area where the bar sits

**Important:** When click-through is enabled, you cannot click the floating or docked bar
itself (the taskbar strip is always click-through). Instead:
- Use the **system tray icon** to toggle visibility, reconfigure, or adjust settings
- Right-click the tray icon to access the context menu

If you enable click-through accidentally and lose access to the bar, you can still right-click the tray icon to open Settings and turn it off.

---

## Session Key Expiry

The `sessionKey` cookie is the same one your browser uses when you visit claude.ai.
It typically stays valid for weeks, but will expire if you:

- Log out of claude.ai in your browser
- Your browser clears cookies
- Anthropic rotates it for security reasons

When the key expires, the bar shows `Auth error · right-click to fix`. Open
**Reconfigure** from the bar or tray icon, go back through the wizard, and paste a fresh
`sessionKey` value from your browser.

---

## Logs

Application logs (info + errors) are written to:

```
%APPDATA%\ClaudeUsageBar\app.log
```

Useful for diagnosing network errors or unexpected API responses.

---

## Troubleshooting

**"Auth failed" on the Test & Connect step**
- Make sure you copied the *Value* of `sessionKey`, not the cookie name
- The value should start with `sk-ant-sid01-` and be several hundred characters long
- Try refreshing claude.ai and copying the cookie again — it may have just refreshed

**Bar appears but fill never changes / shows "—"**
- Claude.ai may not be showing a `five_hour` usage window for your account type
- Check `%APPDATA%\ClaudeUsageBar\app.log` for the raw API response

**Tray icon doesn't appear**
- Windows sometimes hides new tray icons — check the overflow area (arrow on taskbar)
- Right-click the taskbar → Taskbar settings → Other system tray icons to pin it

**Bar appears behind other always-on-top windows (e.g. Task Manager)**
- This is a Windows limitation; you can drag the bar to a less obstructed position

**Docked bar doesn't appear in my terminal**
- Make sure the active tab is running Claude Code — the bar only shows for tabs whose title looks like `<glyph> <topic>`
- If you've disabled Claude Code's terminal title, set `titlebar.require_active_tab` to `false`
- For npm-installed Claude Code, add `"node.exe"` to `titlebar.cli_process_names`
- VS Code / JetBrains terminals and WSL are not supported

**Docked bar is misplaced in a window**
- Add an entry for that window's class under `titlebar.class_overrides` with `top`, `height`, `right_inset` and `button_width`

**Docked bar doesn't appear over the Claude desktop app**
- Check that `titlebar.dock_desktop_app` is `true` (the default)
- The window must be visible and not minimised; the bar is hidden while it is minimised
- If the bar appears in the wrong place, see the desktop app note under
  [Limitations](#limitations)

**Docked bar covers Windows Terminal's new-tab button**
- Use **Compact** width (Settings → Display Mode → Compact), which takes the least space
- Or set `titlebar.compact_width_pct` lower in `config.json`

**Taskbar strip disappeared**
- It auto-hides while a full-screen app is in the foreground; it returns when you leave full screen

**Triple Session trigger not firing**
- Check `%APPDATA%\ClaudeUsageBar\app.log` for `Triple session trigger failed` and the error message
- The most likely cause is a change to the claude.ai internal API — look for the HTTP status code in the log
- Confirm Triple Session is enabled: right-click tray → the item should read `Triple Session: ON ✓`
- Make sure `work_start` in config.json is in `HH:MM` 24-hour format (e.g. `"07:00"`, not `"7:00 AM"`) — the Settings dialog enforces this automatically

**Click-through mode prevents me from clicking the bar**
- This is intentional — when click-through is enabled, mouse events pass through to windows beneath
- Use the **system tray icon** to access Settings, Reconfigure, or other options
- Right-click the tray icon → select Settings → turn off Click-through mode to restore bar interactions

**Bar shows different display format suddenly (countdown vs clock time)**
- Check Settings → Reset countdown style to confirm your preference
- Changes take effect immediately when you click Save
- The format is also configurable via `config.json` using the `reset_display` key

---

## File Structure

```
ClaudeUsageBar/
├── main.py              Entry point — wires all components together
├── bar_window.py        Floating-mode bar window (frameless PyQt6)
├── bar_painter.py       Shared bar rendering (paint_bar, BarState)
├── taskbar_bar.py       Taskbar strip display mode
├── titlebar_dock.py     Docked-to-Claude-windows display mode
├── win32.py             ctypes Win32 wrappers and WinEventHooks
├── wizard.py            3-page setup wizard dialog
├── settings_dialog.py   Settings dialog (display mode, poll interval, width, colours, triple session)
├── tray.py              System tray icon (pystray + Pillow)
├── claude_client.py     HTTP client for claude.ai internal API
├── config.py            Config file read/write
└── requirements.txt     Python dependencies
```
