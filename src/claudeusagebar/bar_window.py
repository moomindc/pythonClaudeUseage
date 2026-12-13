# bar_window.py
# Defines the thin floating progress bar that sits on screen at all times. The bar
# is drawn entirely by hand in paintEvent — there are no child widgets. A one-second
# timer ticks the countdown display without making any network calls.

import ctypes
from datetime import datetime
from typing import Optional

from PyQt6.QtCore import Qt, QPoint, QRect, QRectF, QTimer, pyqtSignal
from PyQt6.QtGui import QPainter
from PyQt6.QtWidgets import QApplication, QMenu, QWidget

from . import config as cfg_mod
from .bar_painter import BarState, paint_bar
from . import win32


# _is_rdp
# True when running inside a Remote Desktop session (shared with the other views).
def _is_rdp() -> bool:
    # SM_REMOTESESSION (0x1000) is non-zero when the process runs inside an RDP session.
    # Layered windows (WS_EX_LAYERED / WA_TranslucentBackground) are not rendered by RDP,
    # so we skip transparency in that case.
    try:
        return bool(ctypes.windll.user32.GetSystemMetrics(0x1000))
    except Exception:
        return False


# BarWindow
# The main visible widget: a 27-pixel-tall frameless, always-on-top window that fills
# from left to right as Claude token usage increases. Emits reconfigure_requested when
# the user chooses "Reconfigure" from the right-click menu.
class BarWindow(QWidget):
    reconfigure_requested = pyqtSignal()
    settings_requested = pyqtSignal()

    # __init__
    # Sets up the internal state variables, applies the window style, positions the
    # bar on screen, and starts the one-second repaint timer that keeps the countdown
    # text ticking without hitting the network.
    def __init__(self, cfg: dict) -> None:
        super().__init__()
        self._cfg = cfg
        self._state = BarState()
        self._drag_origin: Optional[QPoint] = None
        self._rdp = _is_rdp()

        self._setup_window()
        self._place_window()

        # Repaint every second so the countdown ticks without a network call
        tick = QTimer(self)
        tick.timeout.connect(self.update)
        tick.start(1000)

    # _setup_window
    # Removes the normal title bar and border, forces the window to stay on top of all
    # other applications, hides it from the taskbar, and sets the fixed pixel size.
    def _setup_window(self) -> None:
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool          # keeps bar off the taskbar
        )
        if not self._rdp:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        w = self._cfg.get("window", {}).get("width", 123)
        self.setFixedSize(w, 27)

    # _place_window
    # Moves the bar to the saved x/y position from the config. If no x position has
    # been saved yet the bar is placed 10 pixels from the right edge of the main screen.
    def _place_window(self) -> None:
        win = self._cfg.get("window", {})
        x = win.get("x")
        y = win.get("y", 10)
        if x is None:
            screen = QApplication.primaryScreen().geometry()
            x = screen.width() - self.width() - 10

        # If the bar would be entirely off every screen (e.g. after a display change),
        # snap it to the right edge of the primary screen and save the corrected position.
        on_screen = any(
            s.geometry().intersects(QRect(x, y, self.width(), self.height()))
            for s in QApplication.screens()
        )
        if not on_screen:
            screen = QApplication.primaryScreen().geometry()
            x = screen.width() - self.width() - 10
            y = max(0, min(y, screen.height() - self.height()))
            self._cfg.setdefault("window", {})["x"] = x
            self._cfg["window"]["y"] = y
            cfg_mod.save(self._cfg)

        self.move(x, y)

    # set_data
    # Receives fresh usage data from the main thread and repaints. A pct below zero
    # means "keep the last known fill level" (network error).
    def set_data(self, pct: float, reset_at: Optional[datetime], error_text: Optional[str]) -> None:
        self._state.update(pct, reset_at, error_text)
        self.update()

    # paintEvent
    # Draws the bar with the shared painter: background, fill, % on the left and the
    # countdown/error text on the right, inside a 1px rounded border.
    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        paint_bar(p, QRectF(0, 0, self.width(), self.height()), self._state, self._cfg,
                  style="full", rounded=not self._rdp)
        p.end()

    # --- Common view interface (see main.App) ---

    # set_config
    # Adopts a freshly loaded config: re-applies width, opacity and click-through.
    def set_config(self, cfg: dict) -> None:
        self._cfg = cfg
        self.setFixedSize(cfg.get("window", {}).get("width", 123), 27)
        self.apply_config()
        self.update()

    # set_user_visible
    # Tray Show/Hide.
    def set_user_visible(self, visible: bool) -> None:
        self.setVisible(visible)

    # on_resume
    # After sleep: re-show and re-validate the saved position.
    def on_resume(self) -> None:
        self.show()
        self.raise_()
        self._place_window()

    # on_display_change
    # Work area / monitor layout changed: make sure the bar is still on a screen.
    def on_display_change(self) -> None:
        self._place_window()

    # close_view
    # Tears the bar down when switching to another display mode.
    def close_view(self) -> None:
        self.hide()
        self.deleteLater()

    # --- Opacity and click-through ---

    # apply_config
    # Re-reads opacity and click_through from the current config and applies them.
    # Must be called after show() so the native HWND exists.
    def apply_config(self) -> None:
        opacity = float(self._cfg.get("opacity", 1.0))
        self.setWindowOpacity(max(0.3, min(1.0, opacity)))
        self._set_click_through(bool(self._cfg.get("click_through", False)))

    # _set_click_through
    # Adds or removes WS_EX_TRANSPARENT from the window's extended style so that mouse
    # events pass straight through to whatever sits underneath the bar.
    def _set_click_through(self, enabled: bool) -> None:
        hwnd = int(self.winId())
        if enabled:
            win32.set_exstyle_bits(hwnd, add=win32.WS_EX_LAYERED | win32.WS_EX_TRANSPARENT)
        else:
            win32.set_exstyle_bits(hwnd, remove=win32.WS_EX_TRANSPARENT)

    # --- Drag to reposition ---

    # mousePressEvent
    # Records the offset between the mouse cursor and the window's top-left corner when
    # the user first clicks on the bar, so subsequent mouse-move events can reposition
    # the window correctly relative to where it was grabbed.
    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = (
                e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )

    # mouseMoveEvent
    # Moves the bar window to follow the mouse cursor while the left button is held
    # down, subtracting the original grab offset so the bar doesn't jump.
    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._drag_origin and e.buttons() & Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_origin)

    # mouseReleaseEvent
    # Clears the drag state when the mouse button is released, then saves the new
    # window position to the config file so it is restored the next time the app starts.
    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = None
            pos = self.pos()
            self._cfg.setdefault("window", {})
            self._cfg["window"]["x"] = pos.x()
            self._cfg["window"]["y"] = pos.y()
            cfg_mod.save(self._cfg)

    # --- Right-click context menu ---

    # contextMenuEvent
    # Shows a small pop-up menu when the user right-clicks the bar, offering options
    # to open the setup wizard again or to quit the application entirely.
    def contextMenuEvent(self, e) -> None:  # noqa: N802
        menu = QMenu(self)
        menu.addAction("Settings…", self.settings_requested.emit)
        menu.addAction("Reconfigure…", self.reconfigure_requested.emit)
        menu.addSeparator()
        menu.addAction("Exit", QApplication.quit)
        menu.exec(e.globalPos())
