# titlebar_dock.py
# "Docked to Claude windows" display mode. Finds every visible Claude window — the
# Claude desktop app and any terminal window whose active tab runs Claude Code — and
# docks a small usage bar into its title bar, just left of the minimise button.
#
# Overview (see display-modes-spec.md §5):
#   ClaudeWindowFinder  — detection: which top-level HWNDs are Claude targets
#   caption_geometry()  — where the caption buttons are, in physical pixels
#   TitlebarOverlay     — the small bar window drawn over one target's title bar
#   TitlebarDock        — the view: owns overlays, WinEvent hooks and timers

import logging
import re
import time
from typing import Optional

from PyQt6.QtCore import QObject, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QApplication, QMenu, QWidget

from . import win32
from .bar_painter import BarState, paint_bar, tooltip_text
from .bar_window import _is_rdp

log = logging.getLogger(__name__)

KIND_APP = "app"
KIND_TERMINAL = "terminal"

_CONSOLE_CLASSES = ("PseudoConsoleWindow", "ConsoleWindowClass")
_APP_CLASS = "Chrome_WidgetWin_1"
_APP_EXE = "claude.exe"
# Classes whose appearance may mean a new Claude window — triggers an early rescan
_RESCAN_CLASSES = {_APP_CLASS, "CASCADIA_HOSTING_WINDOW_CLASS", *_CONSOLE_CLASSES}


# ====================================================================== detection

# ClaudeWindowFinder
# Works out which top-level windows are Claude targets. Desktop app windows are found
# by process name + window class. Terminals are found by mapping each Claude Code CLI
# process to the console window of its session: the console window reports the PID
# of the session's root process (an ancestor of claude.exe, or claude.exe itself),
# and a Windows Terminal pseudo-console window is owned by the terminal's top-level
# window. Results for CLI PIDs are cached until the PID exits.
#
# The process snapshot is the expensive part (~25 ms), so it is only refreshed every
# _SNAPSHOT_MAX_AGE seconds, or when the caller passes full=True because something
# suggests a new Claude session (see TitlebarDock._on_win_event).
_SNAPSHOT_MAX_AGE = 10.0


class ClaudeWindowFinder:
    def __init__(self) -> None:
        self._pid_cache: dict[int, int] = {}       # cli pid -> terminal hwnd (0 = none)
        self._can_attach = not win32.has_own_console()
        self._procs: dict[int, tuple[int, str]] = {}
        self._procs_time = 0.0
        self._exe_cache: dict[int, str] = {}       # pid -> exe for GUI windows not in snapshot

    # find
    # Returns {hwnd: kind} for all candidate Claude windows (before visibility and
    # active-tab checks, which change too often to cache).
    def find(self, cfg: dict, full: bool = False) -> dict[int, str]:
        tcfg = cfg.get("titlebar", {})
        now = time.monotonic()
        if full or now - self._procs_time > _SNAPSHOT_MAX_AGE or not self._procs:
            self._procs = win32.process_snapshot()
            self._procs_time = now
            self._exe_cache = {}
        procs = self._procs
        cli_names = {n.lower() for n in tcfg.get("cli_process_names", ["claude.exe"])}
        term_classes = set(tcfg.get("terminal_classes",
                                    ["CASCADIA_HOSTING_WINDOW_CLASS", "ConsoleWindowClass"]))

        result: dict[int, str] = {}
        consoles: dict[int, tuple[int, str]] = {}   # root pid -> (console hwnd, class)
        gui_pids: set[int] = set()

        for hwnd in win32.enum_windows():
            cls = win32.class_name(hwnd)
            if cls in _CONSOLE_CLASSES:
                consoles.setdefault(win32.window_pid(hwnd), (hwnd, cls))
                continue
            if cls != _APP_CLASS or not tcfg.get("dock_desktop_app", True):
                continue
            pid = win32.window_pid(hwnd)
            exe = procs[pid][1] if pid in procs else self._exe_of(pid)
            if exe != _APP_EXE:
                continue
            gui_pids.add(pid)
            if self._is_app_main_window(hwnd):
                result[hwnd] = KIND_APP

        if tcfg.get("dock_terminals", True):
            # Drop cached PIDs that have exited
            for pid in list(self._pid_cache):
                if pid not in procs:
                    del self._pid_cache[pid]
            for pid, (_, exe) in procs.items():
                if exe not in cli_names or pid in gui_pids:
                    continue
                term = self._terminal_for(pid, procs, consoles)
                if term and win32.class_name(term) in term_classes:
                    result[term] = KIND_TERMINAL
        return result

    def _exe_of(self, pid: int) -> str:
        if pid not in self._exe_cache:
            self._exe_cache[pid] = win32.process_image_name(pid)
        return self._exe_cache[pid]

    # _is_app_main_window
    # Filters out Electron popups, menus and hidden helper windows of the desktop app.
    @staticmethod
    def _is_app_main_window(hwnd: int) -> bool:
        if win32.owner(hwnd) or not win32.is_visible(hwnd):
            return False
        st = win32.style(hwnd)
        if not (st & (win32.WS_CAPTION | win32.WS_SYSMENU)) and not win32.window_text(hwnd):
            return False
        r = win32.window_rect(hwnd)
        return bool(r) and (r[2] - r[0]) >= 200 and (r[3] - r[1]) >= 100

    # _terminal_for
    # Maps one CLI pid to its terminal's top-level hwnd (0 if not found).
    def _terminal_for(self, pid: int, procs: dict, consoles: dict) -> int:
        cached = self._pid_cache.get(pid)
        if cached and win32.is_window(cached):
            return cached

        term = 0
        cur, seen = pid, set()
        for _ in range(64):
            if cur in seen or cur not in procs:
                break
            seen.add(cur)
            if cur in consoles:
                term = self._console_to_terminal(*consoles[cur])
                break
            cur = procs[cur][0]

        if not term and self._can_attach:
            con = win32.console_window_of(pid)
            if con:
                term = self._console_to_terminal(con, win32.class_name(con))

        if term or pid not in self._pid_cache:
            self._pid_cache[pid] = term
        return term

    @staticmethod
    def _console_to_terminal(con_hwnd: int, cls: str) -> int:
        if cls == "PseudoConsoleWindow":
            return win32.owner(con_hwnd)
        return con_hwnd


# ====================================================================== geometry

# caption_geometry
# Returns (caption-button rect in screen px, dpi, reserve px) for a target window, or
# None when the window has no usable caption (e.g. F11 full-screen terminal).
# "reserve" is extra space to leave free left of the caption buttons (the desktop
# app's incognito button). Order of preference: per-class override, the desktop-app
# profile, DWM caption-button bounds, then standard system metrics. All configured
# sizes are logical px and are scaled by the target window's DPI (100/125/150 %...).
def caption_geometry(hwnd: int, cfg: dict, kind: str = KIND_TERMINAL
                     ) -> Optional[tuple[tuple[int, int, int, int], int, int]]:
    win = win32.window_rect(hwnd)
    if not win:
        return None
    dpi = win32.dpi_for_window(hwnd)
    s = dpi / 96.0
    ext = win32.extended_frame_bounds(hwnd) or win
    tcfg = cfg.get("titlebar", {})
    override = tcfg.get("class_overrides", {}).get(win32.class_name(hwnd))
    if not override and kind == KIND_APP:
        override = tcfg.get("desktop_app_geometry")

    if override:
        bw = round(override.get("button_width", 46) * s)
        right = ext[2] - round(override.get("right_inset", 0) * s)
        top = ext[1] + round(override.get("top", 0) * s)
        height = round(override.get("height", 32) * s)
        reserve = round(override.get("reserve", 0) * s)
        return (right - 3 * bw, top, right, top + height), dpi, reserve

    cap = win32.caption_button_bounds(hwnd)
    if cap:
        cl, ct, cr, cb = cap
        if cb - ct > 0 and cr - cl >= 2 * round(40 * s):
            return (win[0] + cl, win[1] + ct, win[0] + cr, win[1] + cb), dpi, 0

    # Fallback: standard Windows 11 caption metrics
    bw = round(46 * s)
    cap_h = win32.metric_for_dpi(win32.SM_CYCAPTION, dpi) + 1
    top = ext[1]
    if ext[3] - ext[1] < cap_h * 2:
        return None
    return (ext[2] - 3 * bw, top, ext[2], top + cap_h), dpi, 0


def _pct(v, default: float = 100) -> float:
    try:
        return max(10.0, min(100.0, float(v))) / 100.0
    except (TypeError, ValueError):
        return default / 100.0


# overlay_rect
# Computes the overlay's (x, y, w, h) in physical px, or None if it shouldn't show.
def overlay_rect(hwnd: int, cfg: dict, kind: str = KIND_TERMINAL
                 ) -> Optional[tuple[int, int, int, int]]:
    geo = caption_geometry(hwnd, cfg, kind)
    if not geo:
        return None
    (cl, ct, cr, cb), dpi, reserve = geo
    s = dpi / 96.0
    tcfg = cfg.get("titlebar", {})
    unit = (cr - cl) / 3.0
    h = cb - ct
    if tcfg.get("width_mode", "compact") == "wide":
        w = round(float(tcfg.get("wide_width", 160)) * s)
    else:
        w = round(unit * _pct(tcfg.get("compact_width_pct", 75)))
    right = cl - reserve - round(float(tcfg.get("gap", 2)) * s)
    x = right - w
    win = win32.extended_frame_bounds(hwnd) or win32.window_rect(hwnd)
    if h <= 0 or w <= 0 or not win or x < win[0] + 0.35 * (win[2] - win[0]):
        return None
    return x, ct, w, h


# _close
# True when two rects match within 1 px. Qt snaps native geometry to whole logical
# pixels at fractional scaling (125 %, 150 %), so exact equality would make us call
# SetWindowPos on every reconcile.
def _close(a, b) -> bool:
    return bool(a) and all(abs(p - q) <= 1 for p, q in zip(a, b))


# ====================================================================== overlay

# TitlebarOverlay
# The small bar drawn over one target's title bar. It never takes focus. Left-drag
# and double-click are handed to the target's title bar so the overlay doesn't block
# moving / maximising the window; right-click opens the usual menu.
class TitlebarOverlay(QWidget):
    settings_requested = pyqtSignal()
    reconfigure_requested = pyqtSignal()

    def __init__(self, target: int, kind: str, state: BarState, cfg: dict, rdp: bool) -> None:
        super().__init__()
        self.target = target
        self.kind = kind
        self._state = state          # shared with the dock, updated in place
        self._cfg = cfg
        self._rdp = rdp
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        if not rdp:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.hwnd = int(self.winId())
        self.apply_config(cfg)

    # apply_config
    # Re-applies opacity and the no-activate / click-through window styles.
    def apply_config(self, cfg: dict) -> None:
        self._cfg = cfg
        win32.set_exstyle_bits(self.hwnd, add=win32.WS_EX_NOACTIVATE | win32.WS_EX_TOOLWINDOW)
        if cfg.get("click_through", False):
            win32.make_click_through(self.hwnd, opaque_layer=self._rdp)
        else:
            win32.set_exstyle_bits(self.hwnd, remove=win32.WS_EX_TRANSPARENT)
        self.setWindowOpacity(max(0.3, min(1.0, float(cfg.get("opacity", 1.0)))))
        self.refresh()

    # refresh
    # Repaints and updates the hover tooltip text.
    def refresh(self) -> None:
        self.setToolTip(tooltip_text(self._cfg, self._state))
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        w, h = self.width(), self.height()
        # The bar fills bar_height_pct of the caption height, centred, so it reads as
        # a caption element. No inset under RDP, where the window can't be
        # translucent and the margins would paint as solid bands.
        tcfg = self._cfg.get("titlebar", {})
        if self.kind == KIND_TERMINAL:
            pct = _pct(tcfg.get("terminal_bar_height_pct", 100))
        else:
            pct = _pct(tcfg.get("bar_height_pct", 80))
        bar_h = h if self._rdp else round(h * pct)
        rect = QRectF(0, (h - bar_h) // 2, w, bar_h)
        wide = tcfg.get("width_mode", "compact") == "wide"
        p = QPainter(self)
        paint_bar(p, rect, self._state, self._cfg,
                  style="full" if wide else "compact",
                  rounded=not self._rdp, radius=3.0,
                  font_px=max(8, min(round(bar_h * 0.55), 15)))
        p.end()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            x, y = win32.cursor_pos()
            win32.start_caption_drag(self.target, x, y)

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            x, y = win32.cursor_pos()
            win32.caption_double_click(self.target, x, y)

    def contextMenuEvent(self, e) -> None:  # noqa: N802
        menu = QMenu(self)
        menu.addAction("Settings…", self.settings_requested.emit)
        menu.addAction("Reconfigure…", self.reconfigure_requested.emit)
        menu.addSeparator()
        menu.addAction("Exit", QApplication.quit)
        menu.exec(e.globalPos())


# ====================================================================== the view

# TitlebarDock
# The display-mode view. Keeps one overlay per visible Claude window, positioned just
# left of the caption buttons and stacked directly above its target in z-order.
# Updates are event-driven (WinEvent hooks) with a 2-second rescan as a safety net.
class TitlebarDock(QObject):
    settings_requested = pyqtSignal()
    reconfigure_requested = pyqtSignal()

    _GLOBAL_EVENTS = [
        (win32.EVENT_SYSTEM_FOREGROUND, win32.EVENT_SYSTEM_FOREGROUND),
        (win32.EVENT_SYSTEM_MOVESIZEEND, win32.EVENT_SYSTEM_MOVESIZEEND),
        (win32.EVENT_SYSTEM_MINIMIZESTART, win32.EVENT_SYSTEM_MINIMIZEEND),
        (win32.EVENT_OBJECT_DESTROY, win32.EVENT_OBJECT_REORDER),   # destroy/show/hide/reorder
        (win32.EVENT_OBJECT_NAMECHANGE, win32.EVENT_OBJECT_NAMECHANGE),
        (win32.EVENT_OBJECT_CLOAKED, win32.EVENT_OBJECT_UNCLOAKED),
    ]
    _LOC = (win32.EVENT_OBJECT_LOCATIONCHANGE, win32.EVENT_OBJECT_LOCATIONCHANGE)

    def __init__(self, cfg: dict) -> None:
        super().__init__()
        self._cfg = cfg
        self._state = BarState()
        self._rdp = _is_rdp()
        self._user_visible = True
        self._finder = ClaudeWindowFinder()
        self._targets: dict[int, str] = {}                 # hwnd -> kind
        self._overlays: dict[int, TitlebarOverlay] = {}    # target hwnd -> overlay
        self._overlay_hwnds: set[int] = set()
        self._title_re = self._compile_regex()
        self._term_classes = set(cfg.get("titlebar", {}).get("terminal_classes", []))

        self._hooks = win32.WinEventHooks(self._on_win_event)
        for lo, hi in self._GLOBAL_EVENTS:
            self._hooks.hook(lo, hi)

        # Coalesce bursts of events into one reconcile per event-loop pass
        self._reconcile_timer = QTimer(self)
        self._reconcile_timer.setSingleShot(True)
        self._reconcile_timer.setInterval(0)
        self._reconcile_timer.timeout.connect(self._reconcile)

        # Early rescan when a window that could be Claude appears (debounced)
        self._quick_rescan = QTimer(self)
        self._quick_rescan.setSingleShot(True)
        self._quick_rescan.setInterval(300)
        self._quick_rescan.timeout.connect(lambda: self._rescan(full=True))

        self._rescan_timer = QTimer(self)
        self._rescan_timer.timeout.connect(self._rescan)
        self._rescan_timer.start(2000)

        self._tick = QTimer(self)
        self._tick.timeout.connect(self._on_tick)
        self._tick.start(1000)

        self._rescan(full=True)

    # --- Common view interface ---

    def set_data(self, pct: float, reset_at, error_text) -> None:
        self._state.update(pct, reset_at, error_text)
        for ov in self._overlays.values():
            ov.refresh()

    def set_config(self, cfg: dict) -> None:
        self._cfg = cfg
        self._title_re = self._compile_regex()
        self._term_classes = set(cfg.get("titlebar", {}).get("terminal_classes", []))
        for ov in self._overlays.values():
            ov.apply_config(cfg)
        self._rescan(full=True)

    def set_user_visible(self, visible: bool) -> None:
        self._user_visible = visible
        self._reconcile()

    def on_resume(self) -> None:
        self._rescan(full=True)

    def on_display_change(self) -> None:
        self._schedule()

    def close_view(self) -> None:
        self._hooks.unhook_all()
        for t in (self._reconcile_timer, self._quick_rescan, self._rescan_timer, self._tick):
            t.stop()
        for target in list(self._overlays):
            self._remove_overlay(target)
        self.deleteLater()

    # --- Detection ---

    def _compile_regex(self):
        pat = self._cfg.get("titlebar", {}).get("title_regex", r"^[^\w\s]\s")
        try:
            return re.compile(pat)
        except re.error:
            log.warning("Invalid titlebar.title_regex %r — using default", pat)
            return re.compile(r"^[^\w\s]\s")

    # _rescan
    # Full detection pass: refresh the target set, create/remove overlays, and keep
    # the per-process LOCATIONCHANGE hooks in step with the target processes.
    def _rescan(self, full: bool = False) -> None:
        try:
            found = self._finder.find(self._cfg, full=full)
        except Exception:
            log.exception("Claude window scan failed")
            return
        if found.keys() != self._targets.keys():
            log.info("Docked targets: %s", {hex(k): v for k, v in found.items()})
        self._targets = found

        for target in list(self._overlays):
            if target not in found:
                self._remove_overlay(target)

        # Follow move/resize only for processes that own targets (avoids the global
        # flood of cursor LOCATIONCHANGE events).
        want = {win32.window_pid(hw) for hw in found}
        have = self._hooks.pids_hooked(*self._LOC)
        for pid in have - want:
            self._hooks.unhook(*self._LOC, pid)
        for pid in want - have:
            self._hooks.hook(*self._LOC, pid)

        self._reconcile()

    def _remove_overlay(self, target: int) -> None:
        ov = self._overlays.pop(target, None)
        if ov:
            self._overlay_hwnds.discard(ov.hwnd)
            ov.hide()
            ov.deleteLater()

    # --- Event handling ---

    def _on_win_event(self, event: int, hwnd: int, id_object: int, id_child: int) -> None:
        if id_object != win32.OBJID_WINDOW or id_child != 0:
            return
        if hwnd in self._targets:
            if event == win32.EVENT_OBJECT_DESTROY:
                self._quick_rescan.start()
            self._schedule()
        elif event in (win32.EVENT_SYSTEM_FOREGROUND, win32.EVENT_OBJECT_REORDER):
            if self._targets:
                self._schedule()
        elif event == win32.EVENT_OBJECT_SHOW and hwnd not in self._overlay_hwnds:
            if win32.class_name(hwnd) in _RESCAN_CLASSES:
                self._quick_rescan.start()
        elif event == win32.EVENT_OBJECT_NAMECHANGE and not self._quick_rescan.isActive():
            # A terminal whose title just took Claude Code's "<glyph> <topic>" form
            # probably started a session: rescan now rather than on the next cycle.
            if (win32.class_name(hwnd) in self._term_classes
                    and self._title_re.search(win32.window_text(hwnd))):
                self._quick_rescan.start()

    def _schedule(self) -> None:
        if not self._reconcile_timer.isActive():
            self._reconcile_timer.start()

    def _on_tick(self) -> None:
        for ov in self._overlays.values():
            if ov.isVisible():
                ov.refresh()

    # --- Reconcile ---

    # _should_show
    # Visibility rules (spec §5.5) apart from geometry.
    def _should_show(self, target: int, kind: str) -> bool:
        if not self._user_visible or not win32.is_window(target):
            return False
        if not win32.is_visible(target) or win32.is_minimized(target) or win32.is_cloaked(target):
            return False
        if kind == KIND_TERMINAL and self._cfg.get("titlebar", {}).get("require_active_tab", True):
            return bool(self._title_re.search(win32.window_text(target)))
        return True

    # _reconcile
    # For every target: decide visibility, compute geometry and stack the overlay
    # directly above the target. Native calls are only made when something changed.
    def _reconcile(self) -> None:
        for target, kind in list(self._targets.items()):
            try:
                self._reconcile_one(target, kind)
            except Exception:
                log.exception("Reconcile failed for %#x", target)

    def _reconcile_one(self, target: int, kind: str) -> None:
        rect = overlay_rect(target, self._cfg, kind) if self._should_show(target, kind) else None
        ov = self._overlays.get(target)
        if rect is None:
            if ov and ov.isVisible():
                ov.hide()
            return

        if ov is None:
            ov = TitlebarOverlay(target, kind, self._state, self._cfg, self._rdp)
            ov.settings_requested.connect(self.settings_requested.emit)
            ov.reconfigure_requested.connect(self.reconfigure_requested.emit)
            self._overlays[target] = ov
            self._overlay_hwnds.add(ov.hwnd)

        x, y, w, h = rect
        base = win32.SWP_NOACTIVATE | win32.SWP_NOOWNERZORDER
        if not ov.isVisible():
            # Move while still hidden so it never flashes at a stale position
            win32.set_window_pos(ov.hwnd, 0, x, y, w, h, base | win32.SWP_NOZORDER)
            ov.show()

        # Z-order: directly above the target. GW_HWNDPREV is the window just above
        # it; if that's a topmost window (or nothing), HWND_TOP puts us at the top of
        # the normal band, which is also directly above the target.
        above = win32.prev_window(target)
        flags = base
        if above == ov.hwnd:
            flags |= win32.SWP_NOZORDER
            insert_after = 0
        elif not above or win32.is_topmost(above):
            insert_after = win32.HWND_TOP
        else:
            insert_after = above

        if _close(win32.window_rect(ov.hwnd), (x, y, x + w, y + h)):
            if flags & win32.SWP_NOZORDER:
                return                                  # nothing to do
            flags |= win32.SWP_NOMOVE | win32.SWP_NOSIZE
        win32.set_window_pos(ov.hwnd, insert_after, x, y, w, h, flags)
