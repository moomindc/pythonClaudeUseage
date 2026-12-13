# taskbar_bar.py
# "Taskbar strip" display mode: a thin (default 5 px), full-width usage strip docked
# directly on top of the taskbar on the primary monitor. It cannot be moved, it is
# always click-through, and it hides while a full-screen app is in the foreground.

import logging

from PyQt6.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QWidget

from . import win32
from .bar_painter import BarState, paint_bar
from .bar_window import _is_rdp

log = logging.getLogger(__name__)

# Text is only drawn when the strip is at least this tall (logical px)
_TEXT_MIN_HEIGHT = 14

# Window classes of the desktop / shell, which are never treated as "full-screen apps"
_SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


# TaskbarBar
# The strip window. Geometry is computed in physical pixels from the shell's taskbar
# position and applied with SetWindowPos so mixed-DPI setups line up exactly.
class TaskbarBar(QWidget):
    # Never emitted (the strip gets no mouse input) but part of the common view API.
    reconfigure_requested = pyqtSignal()
    settings_requested = pyqtSignal()

    # __init__
    # Creates the click-through, non-activating tool window and starts the timers that
    # tick the display and keep the geometry / full-screen state up to date.
    def __init__(self, cfg: dict) -> None:
        super().__init__()
        self._cfg = cfg
        self._state = BarState()
        self._rdp = _is_rdp()
        self._user_visible = True
        self._fullscreen = False
        self._rect: tuple[int, int, int, int] | None = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        if not self._rdp:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        # Repaint every second only when text is shown (countdown ticks)
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._on_tick)
        self._tick.start(1000)

        # Safety net: re-check geometry and full-screen state regularly
        self._layout_timer = QTimer(self)
        self._layout_timer.timeout.connect(self.relayout)
        self._layout_timer.start(2000)

        # React immediately when the foreground window changes or finishes a move/resize
        self._hooks = win32.WinEventHooks(self._on_win_event)
        self._hooks.hook(win32.EVENT_SYSTEM_FOREGROUND, win32.EVENT_SYSTEM_FOREGROUND)
        self._hooks.hook(win32.EVENT_SYSTEM_MOVESIZEEND, win32.EVENT_SYSTEM_MOVESIZEEND)

        self.show()
        self._apply_styles()
        self.relayout()

    # --- Common view interface ---

    def set_data(self, pct: float, reset_at, error_text) -> None:
        self._state.update(pct, reset_at, error_text)
        self.update()

    def set_config(self, cfg: dict) -> None:
        self._cfg = cfg
        self._apply_styles()
        self._rect = None
        self.relayout()
        self.update()

    def set_user_visible(self, visible: bool) -> None:
        self._user_visible = visible
        self.relayout()

    def on_resume(self) -> None:
        self._rect = None
        self.relayout()

    def on_display_change(self) -> None:
        self._rect = None
        self.relayout()

    def close_view(self) -> None:
        self._hooks.unhook_all()
        self._tick.stop()
        self._layout_timer.stop()
        self.hide()
        self.deleteLater()

    # --- Internals ---

    # _apply_styles
    # Forces click-through + no-activate on the native window and applies opacity.
    def _apply_styles(self) -> None:
        hwnd = int(self.winId())
        win32.set_exstyle_bits(hwnd, add=win32.WS_EX_NOACTIVATE | win32.WS_EX_TOOLWINDOW)
        win32.make_click_through(hwnd, opaque_layer=self._rdp)
        opacity = float(self._cfg.get("opacity", 1.0))
        self.setWindowOpacity(max(0.3, min(1.0, opacity)))

    def _height_logical(self) -> int:
        try:
            v = int(self._cfg.get("taskbar_bar", {}).get("height", 5))
        except (TypeError, ValueError):
            v = 5
        return max(1, min(20, v))

    # _compute_rect
    # Returns (x, y, w, h) in physical pixels for the strip, based on where the
    # taskbar is docked on the primary monitor (see spec §4.1).
    def _compute_rect(self) -> tuple[int, int, int, int] | None:
        mon, work, _ = win32.primary_monitor_rects()
        tb = win32.taskbar_hwnd()
        dpi = win32.dpi_for_window(tb) if tb else 96
        h = max(1, round(self._height_logical() * dpi / 96))
        ml, mt, mr, mb = mon
        wl, wt_, wr, wb = work

        pos = win32.taskbar_pos()
        if win32.taskbar_autohide() or pos is None:
            return ml, mb - h, mr - ml, h
        (tl, tt, tr, tbm), edge = pos
        if edge == win32.ABE_BOTTOM:
            return ml, tt - h, mr - ml, h
        if edge == win32.ABE_TOP:
            return ml, tbm, mr - ml, h
        # Vertical taskbar (Windows 10): run along the bottom of the work area
        return wl, wb - h, wr - wl, h

    # _foreground_is_fullscreen
    # True when the foreground window covers the whole primary monitor (video, game,
    # F11 browser) or the shell reports a full-screen / presentation app.
    def _foreground_is_fullscreen(self) -> bool:
        if win32.notification_state_fullscreen():
            return True
        fg = win32.foreground_window()
        if not fg or fg == int(self.winId()):
            return False
        if win32.class_name(fg) in _SHELL_CLASSES:
            return False
        mon, _, _ = win32.primary_monitor_rects()
        r = win32.extended_frame_bounds(fg) or win32.window_rect(fg)
        if not r:
            return False
        return r[0] <= mon[0] and r[1] <= mon[1] and r[2] >= mon[2] and r[3] >= mon[3]

    # relayout
    # Shows/hides the strip and moves it to the computed rect. Also re-asserts
    # topmost so other always-on-top windows don't bury it for good.
    def relayout(self) -> None:
        try:
            self._fullscreen = self._foreground_is_fullscreen()
            want_visible = self._user_visible and not self._fullscreen
            if not want_visible:
                if self.isVisible():
                    self.hide()
                return
            if not self.isVisible():
                self.show()
                self._apply_styles()
                self._rect = None
            rect = self._compute_rect()
            if rect is None:
                return
            flags = win32.SWP_NOACTIVATE | win32.SWP_SHOWWINDOW
            if rect == self._rect:
                flags |= win32.SWP_NOMOVE | win32.SWP_NOSIZE
            win32.set_window_pos(int(self.winId()), win32.HWND_TOPMOST, *rect, flags)
            self._rect = rect
        except Exception:
            log.exception("Taskbar strip relayout failed")

    def _on_win_event(self, event: int, hwnd: int, id_object: int, id_child: int) -> None:
        if id_object == win32.OBJID_WINDOW and id_child == 0:
            QTimer.singleShot(0, self.relayout)

    def _on_tick(self) -> None:
        if self.isVisible() and self._height_logical() >= _TEXT_MIN_HEIGHT:
            self.update()

    # paintEvent
    # Fill-only strip, or the full text layout when the strip is tall enough.
    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        style = "full" if self._height_logical() >= _TEXT_MIN_HEIGHT else "strip"
        paint_bar(
            p,
            QRectF(0, 0, self.width(), self.height()),
            self._state,
            self._cfg,
            style=style,
            rounded=False,
        )
        p.end()
