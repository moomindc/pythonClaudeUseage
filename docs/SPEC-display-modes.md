# Display Modes — Specification

**Status:** Implemented (see §12 for deviations) · **Date:** 2026-12-12 · **Scope:** `src/claudeusagebar/`

Adds two new ways to show the usage bar, selectable in Settings, alongside the existing floating bar:

| Mode id | Name in UI | Summary |
|---|---|---|
| `floating` | Floating bar | Today's behaviour. Draggable, 27 px tall. **Default; unchanged.** |
| `taskbar` | Taskbar strip | Full-screen-width strip, 5 px tall by default, sitting directly on top of the taskbar. Fixed position, click-through. |
| `titlebar` | Docked to Claude windows | One small bar inside the title bar of **every** visible Claude window, just left of the minimise button. Two widths: *compact* and *wide*. |

The modes are mutually exclusive: exactly one is active at a time. Switching mode in Settings takes effect on **Save**, without a restart.

---

## 1. Decisions taken (from Q&A)

| Question | Decision |
|---|---|
| Taskbar strip vs. maximised windows | **Overlay, click-through.** The strip covers the bottom N px of maximised windows; all mouse input passes through. It does not reserve screen space (no AppBar). |
| Truly full-screen apps (video, games, F11) | The strip **auto-hides** while a full-screen window is in the foreground on the primary monitor. |
| Multi-monitor, taskbar mode | **Primary monitor only.** |
| Windows Terminal with several tabs | Show the docked bar only while the **selected tab is a Claude Code session**. |
| Compact docked size | **Fill + centred percentage** (e.g. `42%`). |
| Wide docked size | Percentage on the left, reset text on the right (same layout as the floating bar). |

---

## 2. Findings from probing this machine (grounding for §5)

- Claude Code CLI is the native `claude.exe` (`%USERPROFILE%\.local\bin\claude.exe`). It owns **no** top-level windows.
- Win11 default console host is **Windows Terminal** (`WindowsTerminal.exe`, class `CASCADIA_HOSTING_WINDOW_CLASS`). Because of the default-terminal hand-off, `cmd.exe → claude.exe` is **not** a descendant of `WindowsTerminal.exe`, so a plain process-tree walk cannot find the window.
- Each console session has a hidden-ish `PseudoConsoleWindow` (classic conhost: a visible `ConsoleWindowClass`). `GetWindowThreadProcessId` on it returns the console's **root client PID** (here `cmd.exe`, the parent of `claude.exe`), and `GetWindow(GW_OWNER)` on a `PseudoConsoleWindow` returns the **Windows Terminal top-level window**. That gives a cheap, privilege-free mapping: `claude.exe PID → ancestor chain → console window → terminal HWND`.
- Claude Code sets the terminal title to `<status glyph> <topic>`, e.g. `◑ ClaudeUseage display modes` (the glyph animates while working, `✳` when idle). Windows Terminal shows the **active tab's** title as the window title, so this tells us whether the selected tab is Claude.
- `DwmGetWindowAttribute(DWMWA_CAPTION_BUTTON_BOUNDS)` works for Windows Terminal: at 125 % scaling the three buttons are 185 × 37 px (≈ 62 px per button), window-relative.
- `SM_CYCAPTION` = 29 and `SM_CXSIZE` = 46 at 96 dpi (scale these by DPI).
- The **Claude desktop app is not installed** on this machine, so its title-bar geometry must be calibrated during implementation (see §5.4 and §10).

---

## 3. Configuration

New keys in `config.json` (defaults shown). `config.load()` must deep-merge them like the existing nested dicts. **Change:** generalise the merge so that *every* dict-valued key in `_DEFAULTS` is merged one level deep, instead of listing keys by hand in two places.

```jsonc
{
  "display_mode": "floating",          // "floating" | "taskbar" | "titlebar"

  "taskbar_bar": {
    "height": 5                        // px (logical), 1–20
  },

  "titlebar": {
    "width_mode": "compact",           // "compact" | "wide"
    "wide_width": 160,                 // logical px for wide mode
    "gap": 2,                          // logical px between bar and minimise button
    "dock_desktop_app": true,
    "dock_terminals": true,
    "require_active_tab": true,        // terminal: only when the active tab title looks like Claude Code
    "title_regex": "^[^\\w\\s]\\s",    // Claude Code title prefix: one symbol glyph + space
    "cli_process_names": ["claude.exe"], // add "node.exe" for npm-installed Claude Code
    "terminal_classes": ["CASCADIA_HOSTING_WINDOW_CLASS", "ConsoleWindowClass"]
  }
}
```

Only `display_mode`, `taskbar_bar.height` and `titlebar.width_mode` appear in the Settings UI. The rest are power-user keys, edited by hand.

Existing settings and the modes they apply to:

| Setting | floating | taskbar | titlebar |
|---|---|---|---|
| Colours, RAG mode/thresholds | ✓ | ✓ | ✓ |
| Opacity | ✓ | ✓ | ✓ |
| Reset display (countdown/clock) | ✓ | — (no text) | ✓ (wide) |
| Bar width | ✓ | — | — |
| Click-through | ✓ | always on | ✓ (see §5.7) |
| Tray Show/Hide | ✓ | ✓ | ✓ (all overlays) |
| Notifications, polling, triple session | unaffected | unaffected | unaffected |

---

## 4. Mode 1 — Taskbar strip (`taskbar`)

### 4.1 Geometry
- **Target monitor:** the monitor containing the taskbar `Shell_TrayWnd` (= primary).
- Query `SHAppBarMessage(ABM_GETTASKBARPOS)` for the taskbar rect and edge, and `GetMonitorInfo` for the monitor and work-area rects. All values are **physical pixels**.
- `h_px = round(taskbar_bar.height × monitor_dpi / 96)`, minimum 1.
- Placement by taskbar edge:
  - **Bottom (normal Win11):** `x = monitor.left`, `w = monitor.width`, `y = taskbar.top − h_px`.
  - **Top:** `y = taskbar.bottom`.
  - **Left/Right (Win10 only):** strip along the bottom of the work area, `y = work.bottom − h_px`, spanning the work-area width.
  - **Auto-hide taskbar** (`ABM_GETSTATE & ABS_AUTOHIDE`): `y = monitor.bottom − h_px`. When the taskbar is revealed it sits over the strip, which is acceptable.
- Position the window with `SetWindowPos` on the HWND in physical pixels. Do **not** use Qt `move()`/`setGeometry()`, which take logical pixels and get mixed-DPI setups wrong.

### 4.2 Window behaviour
- Flags: `FramelessWindowHint | WindowStaysOnTopHint | Tool` and `WA_ShowWithoutActivating`.
- Extended style forced: `WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW`. It is always click-through, regardless of the click-through setting.
- **Not draggable, no context menu, no hover** (it gets no mouse input). Settings, Reconfigure and Exit are reached from the tray icon. The tray tooltip already shows `%`.
- Re-assert `HWND_TOPMOST` (with `SWP_NOACTIVATE|SWP_NOMOVE|SWP_NOSIZE`) on each reconcile, so other topmost windows don't permanently bury it.

### 4.3 Rendering
- No rounded corners, no border, no text at heights < 14 px. Only the background (unused) and the fill (used) are drawn, with RAG colours applied.
- At heights ≥ 14 px, draw the floating-bar text layout (percentage left, reset text right). This is a free bonus for users who choose a taller strip.
- Opacity setting applies.

### 4.4 Full-screen auto-hide
Hide the strip when the foreground window is full-screen on the target monitor:
- `SHQueryUserNotificationState` returns `QUNS_BUSY`, `QUNS_RUNNING_D3D_FULL_SCREEN` or `QUNS_PRESENTATION_MODE`, **or**
- the foreground window's rect (`DWMWA_EXTENDED_FRAME_BOUNDS`) ⊇ the monitor rect, and its class is not `Progman`, `WorkerW` or `Shell_TrayWnd`.

Re-evaluate on `EVENT_SYSTEM_FOREGROUND`, on `EVENT_OBJECT_LOCATIONCHANGE` of the foreground window, and on the 2 s safety timer.

### 4.5 Re-layout triggers
Recompute geometry on:
- `WM_SETTINGCHANGE` (`SPI_SETWORKAREA`) and `WM_DISPLAYCHANGE`
- `QGuiApplication.screenAdded/Removed/primaryScreenChanged`
- the `TaskbarCreated` registered message (Explorer restart)
- resume from sleep (existing power filter)
- a 2 s safety timer. It is cheap: a handful of API calls, and it only moves the window when the rect changed.

---

## 5. Mode 2 — Docked to Claude windows (`titlebar`)

### 5.1 What counts as a "Claude window"
A top-level HWND is a **Claude target** when it is visible, not minimised, not cloaked (`DWMWA_CLOAKED == 0`, which covers other virtual desktops), has non-empty caption-button bounds, and either:

**A. Claude desktop app** (`dock_desktop_app`)
- Process image name `claude.exe` **and** class `Chrome_WidgetWin_1`.
- Unowned (`GW_OWNER == 0`) and has `WS_CAPTION` or `WS_SYSMENU`. This excludes Electron popups, menus and tooltips.
- The CLI `claude.exe` never matches, because it owns no top-level windows.

**B. Terminal running Claude Code** (`dock_terminals`)
1. Process snapshot (`CreateToolhelp32Snapshot`) → `{pid: (ppid, exe)}`.
2. CLI PIDs = processes whose exe is in `cli_process_names`, minus any PID that owns a GUI window from rule A.
3. Console windows = all top-level windows of class `PseudoConsoleWindow` or `ConsoleWindowClass` → `{root_client_pid: console_hwnd}`.
4. For each CLI PID, walk itself and its ancestors (stopping at 64 levels, or on a cycle or a dead PID). The first PID found in the console map identifies the console.
5. Terminal HWND = `GetWindow(console_hwnd, GW_OWNER)` for `PseudoConsoleWindow`, or `console_hwnd` itself for `ConsoleWindowClass`. Its class must be in `terminal_classes`.
6. If `require_active_tab`, the terminal's current title must also match `title_regex`. Otherwise the selected tab isn't Claude and the bar is hidden for that window.
7. **Fallback** if steps 3–5 find nothing for a CLI PID (an unusual host): `AttachConsole(pid)` → `GetConsoleWindow()` → same owner resolution → `FreeConsole()`. Use it **only** when the app has no console of its own (`GetConsoleWindow()` was 0 at startup, i.e. the frozen windowed exe). Otherwise skip it, because detaching would kill the dev console's stdout logging.

Cache `pid → terminal HWND` and invalidate when the PID disappears from the snapshot.

**Out of scope for v1:** VS Code / JetBrains integrated terminals (not top-level windows), WSL-hosted Claude Code (the Linux process isn't visible to toolhelp), and remote/SSH sessions. Title-only detection is deliberately **not** used on its own, because too many unrelated windows have symbol-prefixed titles.

### 5.2 Overlay geometry (per target, physical px)
1. `win = GetWindowRect(hwnd)`, `dpi = GetDpiForWindow(hwnd)`, `s = dpi / 96`.
2. **Caption-button rect** `cap` (window-relative):
   - Preferred: `DWMWA_CAPTION_BUTTON_BOUNDS`. Accept it if `S_OK`, `height > 0` and `width ≥ 2 × round(40 × s)`. A wildly narrow rect means a custom-frame app is lying.
   - Fallback: `btn_w = round(46 × s)`; `cap_h = GetSystemMetricsForDpi(SM_CYCAPTION) + SM_CYSIZEFRAME + SM_CXPADDEDBORDER` (all for dpi); `cap = (ext.right − win.left − 3·btn_w, ext.top − win.top, ext.right − win.left, … + cap_h)`, using `DWMWA_EXTENDED_FRAME_BOUNDS` as `ext`. For maximised windows, clamp the top to the monitor work-area top.
   - Per-class overrides hook (`titlebar.class_overrides`, optional, config-only): `{ "<class>": {"top": n, "height": n, "right_inset": n} }` in logical px. This is the place to fix the desktop app after calibration (§10).
3. `unit = cap.width / 3` (the width of one caption button).
4. Overlay size: `h = cap.height`. Width is `unit` for compact, or `round(wide_width × s)` for wide.
5. Overlay position: `right = win.left + cap.left − round(gap × s)`, `x = right − w`, `y = win.top + cap.top`.
6. Hide the overlay instead of drawing it if `x < win.left + 0.35 × win.width` (window too narrow) or the caption rect is empty. This covers terminal F11 full-screen, which has no caption buttons.

### 5.3 Overlay window & z-order
- One `TitlebarOverlay(QWidget)` per target HWND, kept in a dict `{target_hwnd: overlay}`. Create on first detection and `deleteLater()` when the target disappears.
- Flags: `FramelessWindowHint | Tool` (**not** `StaysOnTop`), `WA_ShowWithoutActivating`, `WA_TranslucentBackground` (unless RDP). Extended style `WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW`.
- **Z-order: follow the target, don't own it.** On every reconcile:
  `SetWindowPos(overlay, GetWindow(target, GW_HWNDPREV) or HWND_TOP, x, y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW)`.
  This puts the overlay directly above its target, so windows covering the Claude window also cover the overlay. Skip the call if nothing changed.
  - *Rejected alternative:* making the overlay an owned window of the target (`GWLP_HWNDPARENT`). It gives perfect z-order and minimise behaviour for free, but Windows **destroys owned windows when the owner closes**, even across processes. That would yank a native window out from under Qt and risk a crash. Revisit only if follow-z-order shows visible lag.
- The overlay must never take focus or appear in Alt-Tab or the taskbar.

### 5.4 Change tracking (event-driven, with a safety net)
Out-of-context WinEvent hooks (`SetWinEventHook(..., WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS)`), installed on the Qt main thread. Qt's message pump delivers them, so no extra threads are needed.

| Event | Scope | Purpose |
|---|---|---|
| `EVENT_OBJECT_LOCATIONCHANGE` | **per target process** (`idProcess` = pid), re-hooked when the target-pid set changes | Follow move/resize. Per-process scope avoids the global flood of cursor-move events into Python. |
| `EVENT_SYSTEM_FOREGROUND`, `EVENT_OBJECT_REORDER` | global | Fix z-order. |
| `EVENT_SYSTEM_MINIMIZESTART/END`, `EVENT_OBJECT_SHOW/HIDE/DESTROY`, `EVENT_OBJECT_CLOAKED/UNCLOAKED` | global | Visibility changes. |
| `EVENT_OBJECT_NAMECHANGE` | global | Tab switches and Claude Code title changes (`require_active_tab`). |

Rules:
- Each callback only checks `idObject == OBJID_WINDOW && idChild == 0` and whether the HWND is interesting, then sets a dirty flag and starts a **0 ms single-shot QTimer**. Bursts collapse into one reconcile per event-loop pass.
- Keep references to the `WINFUNCTYPE` callback objects (or they get GC'd). Wrap the body in `try/except` and log, because exceptions in ctypes callbacks are swallowed. `UnhookWinEvent` everything on mode switch and on exit.
- **Rescan timer, 2 s:** full detection pass (process snapshot + `EnumWindows`). It discovers new Claude windows and sessions, and catches anything the hooks missed. Expected cost is a few ms.
- **Reconcile:** for each candidate, recompute visibility and geometry (§5.2) and z-order (§5.3). Only call `SetWindowPos`/`show`/`hide` when the state actually changed.

### 5.5 Visibility rules (per overlay)
Show the overlay iff **all** of these hold:
- the target matches §5.1
- the target is visible, not minimised and not cloaked
- the geometry is valid (§5.2 step 6)
- the tray "Show bar" toggle is on

Occlusion by other windows is handled by z-order (§5.3), so it needs no explicit test.

### 5.6 Rendering
Shared painter (§6.1) with the same colours, RAG and opacity as the floating bar.
- **Compact:** background + fill, `NN%` centred. No reset text. 1 px border in text colour, corner radius 3 (scaled). On error, show `!` in grey (tooltip has the detail).
- **Wide:** the floating-bar layout: `NN%` at left, `Resets in 2h 05m` / `Resets at 14:30` at right, error text in grey.
- **Font:** Segoe UI, pixel size `≈ 0.40 × h` (logical), so it looks right in a 30–40 px caption.
- **Vertical inset:** draw the bar inset by `round(h × 0.18)` top and bottom inside the full-height window. This looks like a caption element rather than a slab. The window itself is full caption height, so hit-testing and hover cover the whole strip.

### 5.7 Interaction
- **Hover tooltip:** `42% used · Resets at 14:30` (or the error text).
- **Right-click:** the existing context menu (Settings…, Reconfigure…, Exit).
- **Left-drag → move the Claude window:** on left press, `ReleaseCapture()` and then `PostMessage(target, WM_NCLBUTTONDOWN, HTCAPTION, MAKELPARAM(screen_x, screen_y))`. **Double-click** → `PostMessage(target, WM_NCLBUTTONDBLCLK, HTCAPTION, …)` (maximise/restore). The overlay therefore never "eats" the title-bar drag area. Elevated (admin) targets ignore this because of UIPI; that's acceptable and needs no workaround.
- If the global **click-through** setting is on, overlays get `WS_EX_TRANSPARENT` and none of the above applies.

---

## 6. Architecture & code changes

### 6.1 New / changed modules

| File | Change |
|---|---|
| `bar_painter.py` **(new)** | `paint_bar(p, rect, state, cfg, style)`, with `style ∈ {"full", "compact", "strip"}`. It extracts today's `BarWindow.paintEvent` logic (colours, RAG, text formatting) so all three modes render identically. `BarState` dataclass: `pct, reset_at, error_text`. |
| `win32.py` **(new)** | All ctypes declarations and thin wrappers: WinEvent hooks, `SetWindowPos`, DWM attributes (`CAPTION_BUTTON_BOUNDS`, `EXTENDED_FRAME_BOUNDS`, `CLOAKED`), `GetDpiForWindow`, `GetSystemMetricsForDpi`, `SHAppBarMessage`, `SHQueryUserNotificationState`, toolhelp snapshot, process image name, ex-style helpers, `set_click_through`. Correct `restype`/`argtypes` on everything: HWNDs are pointer-sized, so 64-bit truncation is a real risk. |
| `bar_window.py` | Floating mode only. Uses `bar_painter`. Gains the common view interface (§6.2). Moves the `setFixedSize(w, 27)` currently in `main._on_settings` into its own `apply_config()`. |
| `taskbar_bar.py` **(new)** | `TaskbarBar(QWidget)`, as in §4. |
| `titlebar_dock.py` **(new)** | `ClaudeWindowFinder` (§5.1, pure functions plus cache), `TitlebarOverlay(QWidget)` (§5.6–5.7) and `TitlebarDock(QObject)`, the view that owns the overlays, hooks and timers (§5.3–5.5). |
| `main.py` | Owns a single `self._view`, built by `_create_view(mode)`. Keeps the last `(pct, reset_at, error)` so a freshly created view is populated immediately. Generalises `_PowerEventFilter` into `_NativeEventFilter`, which also forwards `WM_SETTINGCHANGE`/`WM_DISPLAYCHANGE`/`TaskbarCreated` to the view. Replaces direct `self._bar._cfg = …` pokes with `view.set_config(cfg)`. On Settings save, if the mode changed: `old.close()` → create the new view. |
| `settings_dialog.py` | New **Display Mode** section at the top of the right column (§7). |
| `config.py` | New defaults (§3) and the generalised nested merge. |
| `README.md`, `CLAUDE.md` | Document the modes and the new modules. |

No new pip dependencies; everything uses ctypes. Nothing changes in PyInstaller / Inno Setup.

### 6.2 Common view interface
```python
class BarView(Protocol):
    def set_data(self, pct: float, reset_at, error_text) -> None   # pct < 0 = keep last fill
    def set_config(self, cfg: dict) -> None                         # re-apply colours/opacity/geometry
    def set_user_visible(self, visible: bool) -> None               # tray Show/Hide
    def on_resume(self) -> None                                     # sleep/resume
    def on_display_change(self) -> None                             # work area / DPI / explorer restart
    def close(self) -> None                                         # unhook, stop timers, destroy windows
    settings_requested: pyqtSignal; reconfigure_requested: pyqtSignal
```
`TitlebarDock` re-emits the overlays' context-menu signals through its own signals.

### 6.3 Threading
Everything new runs on the Qt main thread: WinEvent callbacks come through the message pump, and the timers are QTimers. Background threads still only touch `_Bridge`. This matches the existing pattern.

---

## 7. Settings UI

A new **Display Mode** section sits at the top of the right column (above RAG Mode):

```
Display Mode
 (•) Floating bar
 ( ) Taskbar strip          Height [ 5 ] px
 ( ) Docked to Claude windows
        Width  (•) Compact  ( ) Wide (% + reset)
```
(Implemented labels. The Compact/Wide row is greyed out unless *Docked* is selected.)
- The height spinbox (1–20) is enabled only when *Taskbar strip* is selected, and the width radios only when *Docked* is selected.
- *Bar width (pixels)* in General is enabled only for *Floating bar*.
- Selecting *Taskbar strip* shows a small italic hint: "Always click-through — use the tray icon for settings." It reuses the existing amber tip style.
- Saving writes `display_mode`, `taskbar_bar.height` and `titlebar.width_mode`. `App._on_settings` swaps the view.

---

## 8. Edge cases

| Case | Behaviour |
|---|---|
| No Claude windows open (titlebar mode) | Nothing is shown. The tray icon and its tooltip still work. Toasts still fire. |
| Claude window dragged between monitors with different DPI | The next reconcile uses the new `GetDpiForWindow`. The overlay follows with at most one frame of lag. |
| Terminal tab switched to a non-Claude tab | `NAMECHANGE` → title fails the regex → overlay hides within one event-loop pass. |
| Claude Code title setting disabled by the user | With `require_active_tab: true` nothing shows. The README documents switching it to `false`. |
| Many WT tabs reaching the caption buttons | The overlay may cover the tab-row's "new tab / ▾" buttons. Mitigation: compact width; documented. |
| Explorer restarts | `TaskbarCreated` → re-layout the strip. |
| Sleep/resume | The existing filter calls `view.on_resume()` (re-layout + rescan). |
| RDP session | No translucency (existing `_is_rdp` logic), square corners. |
| Auth/network errors | The same `set_data` semantics as today: `pct = -1` keeps the fill, and error text is shown where there's room (wide, floating, strip ≥ 14 px). |
| Mode switched while overlays are shown | `close()` unhooks all WinEvents, stops timers and deletes windows before the new view is built. |

---

## 9. Implementation plan & model split

| Step | Work | Model |
|---|---|---|
| 1 | `config.py` defaults + generalised merge; `bar_painter.py` extraction; `bar_window.py` refactor onto the view interface; `main.py` view switching | Sonnet (mechanical refactor), reviewed by Opus |
| 2 | `win32.py` bindings | **Opus** (64-bit ctypes correctness) |
| 3 | `taskbar_bar.py` (geometry, full-screen detection, re-layout triggers) | **Opus** |
| 4 | `titlebar_dock.py`: detection, geometry, z-order follow, hooks, drag forwarding | **Opus** (the tricky part) |
| 5 | `settings_dialog.py` Display Mode section | Sonnet |
| 6 | README / CLAUDE.md updates | Haiku/Sonnet |
| 7 | Smoke test: launch the app in each mode, probe overlay HWND geometry against the caption-button bounds with a script, and check the log for errors | Opus |

**No git commits.** You'll commit.

---

## 10. Open items / risks

1. **Claude desktop app geometry is unverified.** It's an Electron app with a custom title bar, and `DWMWA_CAPTION_BUTTON_BOUNDS` may be wrong for it. Rule A detection and §5.2 fallback geometry will be built, but placement needs a manual check with the app installed. `class_overrides` exists to fix it without code changes.
2. **Title regex** `^[^\w\s]\s` relies on Claude Code's current title format, which could change. It is configurable.
3. **Z-order follow** can show a one-frame flicker when another window is raised over the Claude window. This is acceptable; owned windows are the fallback idea (§5.3).
4. **npm-installed Claude Code** runs as `node.exe`. Adding `node.exe` to `cli_process_names` works but could match other Node CLIs in a terminal whose title happens to match the regex. It is off by default.

---

## 11. Manual test checklist

**Taskbar strip**
- [ ] 5 px strip spans the primary monitor exactly, flush on top of the taskbar
- [ ] Height change in Settings (e.g. 3, 12, 16) applies on Save; text appears at ≥ 14 px
- [ ] Clicks pass through to the maximised window underneath
- [ ] Hides for F11 browser / full-screen video, reappears after
- [ ] Survives taskbar auto-hide toggle, Explorer restart, display scaling change, sleep/resume
- [ ] Tray Show/Hide works; colours, RAG and opacity apply

**Docked**
- [ ] Claude Code in Windows Terminal: compact bar sits just left of minimise, full caption height, follows move/resize/maximise/snap
- [ ] Switch to a non-Claude tab → hides; back → shows
- [ ] Two terminals and the desktop app open → three overlays
- [ ] Minimise, virtual-desktop switch and close each behave correctly; no orphan overlays
- [ ] Another window over the Claude window covers the overlay too
- [ ] Drag on the overlay moves the window; double-click maximises; right-click shows the menu; hover shows the tooltip
- [ ] Wide mode shows `%` + reset text; Compact shows `%`
- [ ] Classic conhost (`conhost.exe cmd`) running `claude` is detected
- [ ] Per-monitor DPI: drag a terminal between 100 % and 125 % monitors

**Regression**
- [ ] Floating mode identical to today (drag, persistence, context menu, click-through, RDP)
- [ ] Switching between all three modes repeatedly without restart: no leaks or crashes; the log is clean

---

## 12. Implementation notes (deviations from the draft)

- **Lazy process snapshot.** `CreateToolhelp32Snapshot` costs ~25 ms, so the 2 s rescan reuses a cached snapshot. It is refreshed when the cache is older than 10 s, or immediately (debounced 300 ms) when a candidate window class appears, a target is destroyed, or a terminal title changes to the Claude Code `<glyph> <topic>` form. Measured steady-state CPU with one docked terminal and an animating Claude Code title: ~0.5 % of one core.
- **1 px tolerance.** Qt snaps native geometry to whole logical pixels at fractional scaling, so overlay rects are compared with ±1 px tolerance to avoid calling `SetWindowPos` on every reconcile.
- **Show sequencing.** Overlays are moved while hidden, then shown, then z-ordered, so they never flash at a stale position.
- **Fallback caption height** is `SM_CYCAPTION(dpi) + 1`, measured from the DWM extended frame top. `class_overrides` also accepts `button_width`.
- **RDP:** docked overlays draw at full caption height (no inset), because the window can't be translucent.
- **Verified on this machine:** Windows Terminal (compact and wide), classic conhost, three docked windows at once, taskbar strip at 5 px and 16 px, full-screen auto-hide, tray hide/show, resume, display change, and mode switching through `App`.
- **Claude desktop app, measured (125 %):** DWM reports zero-width caption-button bounds, because the app draws its own title bar. The caption is about 55 px (44 logical) tall, buttons are 46 logical px apart, and the incognito "ghost" button takes the slot left of minimise. This is captured in `titlebar.desktop_app_geometry` (`height 44, button_width 46, reserve 46`), which is used for every `KIND_APP` target unless `class_overrides` matches.
- **Proportions (after user feedback):** the bar is `bar_height_pct` (80 %) of the caption height for the desktop app, and `terminal_bar_height_pct` (100 %, the full title bar) for terminals, vertically centred. Compact width is `compact_width_pct` (75 %) of one caption button. Compact text shrinks until it fits (e.g. `100%`).
- **Scaling:** every configured size is logical px × the target window's own DPI. Checked numerically for 100/125/150/175 %: the desktop-app overlay keeps a constant ~186 logical-px offset from the window edge.
- **Not yet verified:** drag/double-click forwarding to the target window, and mixed-DPI multi-monitor on real hardware.
