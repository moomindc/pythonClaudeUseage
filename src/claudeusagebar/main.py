# main.py
# Entry point and application wiring layer. Creates the Qt application, ties together
# the bar window, system tray, config, and background fetch thread, then starts the
# Qt event loop that keeps the app running until the user exits.

import ctypes
import ctypes.wintypes
import logging
import sys
import threading
from datetime import date, datetime, timedelta

from PyQt6.QtCore import QAbstractNativeEventFilter, QObject, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication, QDialog

from . import claude_client
from . import config as cfg_mod
from .bar_window import BarWindow
from .notifier import Notifier
from .tray import TrayIcon
from .wizard import WizardDialog

_ACCEPTED = QDialog.DialogCode.Accepted


# _setup_logging
# Creates the log directory if it does not exist, then configures the Python logging
# system to write timestamped INFO-level messages to both a log file and the console.
def _setup_logging() -> None:
    cfg_mod.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = cfg_mod.CONFIG_DIR / "app.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


log = logging.getLogger(__name__)


# _Bridge
# A thread-safe signal carrier. Background worker threads call data_ready.emit() to
# pass new usage data to the Qt main thread. Qt automatically queues the delivery so
# the main thread processes it safely — no locks needed.
class _Bridge(QObject):
    data_ready = pyqtSignal(float, object, object)  # pct, reset_at, error_text


# _NativeEventFilter
# Watches Windows messages on the Qt message pump. On resume from sleep/hibernate
# (WM_POWERBROADCAST / PBT_APMRESUMEAUTOMATIC) it calls on_resume. When the work area,
# display layout or taskbar changes (WM_SETTINGCHANGE, WM_DISPLAYCHANGE, Explorer's
# "TaskbarCreated" broadcast) it calls on_display_change — deferred and coalesced,
# since every top-level window receives the same broadcast.
class _NativeEventFilter(QAbstractNativeEventFilter):
    _WM_POWERBROADCAST = 0x0218
    _PBT_APMRESUMEAUTOMATIC = 0x0012
    _WM_SETTINGCHANGE = 0x001A
    _WM_DISPLAYCHANGE = 0x007E

    def __init__(self, on_resume, on_display_change) -> None:
        super().__init__()
        self._on_resume = on_resume
        self._on_display_change = on_display_change
        self._taskbar_created = ctypes.windll.user32.RegisterWindowMessageW("TaskbarCreated")
        self._pending = False

    def nativeEventFilter(self, event_type, message):  # noqa: N802
        if event_type == b"windows_generic_MSG":
            msg = ctypes.wintypes.MSG.from_address(int(message))
            if (
                msg.message == self._WM_POWERBROADCAST
                and msg.wParam == self._PBT_APMRESUMEAUTOMATIC
            ):
                self._on_resume()
            elif (
                msg.message
                in (self._WM_SETTINGCHANGE, self._WM_DISPLAYCHANGE, self._taskbar_created)
                and not self._pending
            ):
                self._pending = True
                QTimer.singleShot(250, self._fire_display_change)
        return False, 0

    def _fire_display_change(self) -> None:
        self._pending = False
        self._on_display_change()


# App
# The central wiring class that owns every major component of the application: the
# Qt event loop, config, polling timer, bar window, tray icon, and the bridge between
# the background fetch thread and the UI.
class App:
    # __init__
    # Initialises the Qt application object and sets up empty slots for each component.
    # Nothing is shown to the user yet — that happens in run().
    def __init__(self) -> None:
        self._qt = QApplication(sys.argv)
        self._qt.setQuitOnLastWindowClosed(False)
        self._cfg = cfg_mod.load()
        self._bridge = _Bridge()
        self._view = None  # the active display-mode view (see _create_view)
        self._view_mode: str = ""
        self._user_visible = True
        # Last data received, replayed into a freshly created view on mode switch
        self._last_pct: float = 0.0
        self._last_reset_at = None
        self._last_error = None
        self._tray: TrayIcon | None = None
        self._timer: QTimer | None = None
        self._sched_timer: QTimer | None = None
        self._triggered_today: dict[int, date] = {}
        self._alive = True
        self._current_interval_ms: int = 0
        self._native_filter: _NativeEventFilter | None = None
        self._notifier: Notifier | None = None

    # run
    # The main startup sequence. Shows the setup wizard if credentials are missing,
    # then creates the bar and tray, connects the data signal, starts the polling timer,
    # and hands control to the Qt event loop (which blocks until the user quits).
    def run(self) -> None:
        if not cfg_mod.is_configured(self._cfg):
            if not self._show_wizard():
                sys.exit(0)
            self._cfg = cfg_mod.load()

        self._start_view()
        self._start_tray()
        self._notifier = Notifier(self._cfg)
        self._bridge.data_ready.connect(self._on_data)
        self._start_polling()
        self._start_session_scheduler()
        self._update_tray_triple()
        self._install_native_filter()

        log.info("Claude Usage Bar started")
        sys.exit(self._qt.exec())

    # ------------------------------------------------------------------ #

    # _show_wizard
    # Opens the setup wizard as a modal dialog and returns True if the user completed
    # it successfully, or False if they closed it without finishing.
    def _show_wizard(self) -> bool:
        dlg = WizardDialog(self._cfg)
        return dlg.exec() == _ACCEPTED

    # _create_view
    # Builds the view for a display mode: "floating" (draggable bar), "taskbar" (thin
    # strip docked on the taskbar) or "titlebar" (docked into every Claude window).
    # All views share one interface: set_data, set_config, set_user_visible,
    # on_resume, on_display_change, close_view, plus settings/reconfigure signals.
    def _create_view(self, mode: str):
        if mode == "taskbar":
            from .taskbar_bar import TaskbarBar

            return TaskbarBar(self._cfg)
        if mode == "titlebar":
            from .titlebar_dock import TitlebarDock

            return TitlebarDock(self._cfg)
        bar = BarWindow(self._cfg)
        bar.show()
        bar.apply_config()
        return bar

    # _start_view
    # Creates the view for the configured display mode (replacing any existing one),
    # connects its context-menu signals and replays the last known usage data.
    def _start_view(self) -> None:
        mode = self._cfg.get("display_mode", "floating")
        if mode not in ("floating", "taskbar", "titlebar"):
            mode = "floating"
        if self._view is not None:
            self._view.close_view()
            self._view = None
        try:
            self._view = self._create_view(mode)
        except Exception:
            log.exception("Could not start display mode %r — falling back to floating", mode)
            mode = "floating"
            self._view = self._create_view(mode)
        self._view_mode = mode
        self._view.reconfigure_requested.connect(self._on_reconfigure)
        self._view.settings_requested.connect(self._on_settings)
        self._view.set_data(self._last_pct, self._last_reset_at, self._last_error)
        if not self._user_visible:
            self._view.set_user_visible(False)
        log.info("Display mode: %s", mode)

    # _start_tray
    # Creates the system tray icon, connects each tray menu action (toggle, reconfigure,
    # exit) to the appropriate handler, then starts the tray's background thread.
    def _start_tray(self) -> None:
        self._tray = TrayIcon()
        self._tray.signals.toggle.connect(self._on_toggle)
        self._tray.signals.reconfigure.connect(self._on_reconfigure)
        self._tray.signals.exit.connect(self._on_exit)
        self._tray.signals.toggle_triple.connect(self._on_toggle_triple)
        self._tray.signals.settings.connect(self._on_settings)
        self._tray.start()

    # _start_polling
    # Reads the configured polling interval (default 5 minutes), creates or resets the
    # QTimer that triggers fetch jobs, and fires an immediate first fetch so data
    # appears right away rather than waiting for the first interval to elapse.
    def _start_polling(self) -> None:
        interval_ms = self._base_interval_ms()
        if self._timer:
            self._timer.stop()
        self._timer = QTimer()
        self._timer.timeout.connect(self._spawn_fetch)
        self._timer.start(interval_ms)
        self._current_interval_ms = interval_ms
        self._spawn_fetch()  # immediate first fetch

    # _base_interval_ms
    # Returns the configured polling interval in milliseconds.
    def _base_interval_ms(self) -> int:
        return int(self._cfg.get("poll_interval_minutes", 5) * 60_000)

    # _desired_interval_ms
    # Returns the adaptive polling interval for a given usage percentage:
    # 90%+  → every 90 seconds; 80–90% → half the base interval; below 80% → base interval.
    def _desired_interval_ms(self, pct: float) -> int:
        base = self._base_interval_ms()
        if pct >= 90.0:
            return 90_000
        if pct >= 80.0:
            return max(base // 2, 90_000)
        return base

    # _maybe_adjust_poll
    # Called after each data update. If the desired polling interval differs from the
    # current one, restarts the timer with the new interval.
    def _maybe_adjust_poll(self, pct: float) -> None:
        if pct < 0:
            return
        desired = self._desired_interval_ms(pct)
        if desired != self._current_interval_ms and self._timer:
            self._timer.stop()
            self._timer.start(desired)
            self._current_interval_ms = desired
            log.info("Poll interval adjusted to %ds (pct=%.1f%%)", desired // 1000, pct)

    # _start_session_scheduler
    # Creates (or resets) the 60-second QTimer that checks whether a triple-session
    # trigger is due. Fires an immediate check on start so the app catches a trigger
    # that falls within 2 minutes of startup.
    def _start_session_scheduler(self) -> None:
        if self._sched_timer:
            self._sched_timer.stop()
        self._sched_timer = QTimer()
        self._sched_timer.timeout.connect(self._check_session_schedule)
        self._sched_timer.start(60_000)
        self._check_session_schedule()

    # _session_times
    # Returns the four daily trigger datetimes derived from the configured work_start
    # time (spaced 5 hours apart). Returns an empty list when triple session is off.
    def _session_times(self) -> list:
        ts_cfg = self._cfg.get("triple_session", {})
        if not ts_cfg.get("enabled", False):
            return []
        h, m = map(int, ts_cfg.get("work_start", "07:00").split(":"))
        today = datetime.now().date()
        base = datetime(today.year, today.month, today.day, h, m)
        return [base + timedelta(hours=5 * i) for i in range(4)]

    # _check_session_schedule
    # Called every 60 seconds. For each scheduled session time that has not yet been
    # triggered today, fires a background trigger if now is within the 2-minute window.
    def _check_session_schedule(self) -> None:
        now = datetime.now()
        today = now.date()
        for i, t in enumerate(self._session_times()):
            if self._triggered_today.get(i) == today:
                continue
            diff = (now - t).total_seconds()
            if 0 <= diff < 120:
                self._triggered_today[i] = today
                log.info("Triggering triple session %d", i + 1)
                threading.Thread(target=self._do_trigger, daemon=True).start()

    # _do_trigger
    # Background thread: sends the configured prompt to claude.ai to activate the
    # next 5-hour session window. The conversation is deleted automatically after sending
    # so it never appears in chat history.
    def _do_trigger(self) -> None:
        key = self._cfg.get("session_key", "")
        org = self._cfg.get("org_id", "")
        prompt = self._cfg.get("triple_session", {}).get("prompt", "Hi")
        try:
            claude_client.send_session_trigger(key, org, prompt)
            log.info("Triple session trigger sent successfully")
        except Exception as exc:
            log.warning("Triple session trigger failed: %s", exc)

    # _triple_times_str
    # Formats the day's session trigger times as a readable string for the tray menu,
    # e.g. "7:00 AM · 12:00 PM · 5:00 PM · 10:00 PM".
    def _triple_times_str(self) -> str:
        times = self._session_times()
        if not times:
            ts_cfg = self._cfg.get("triple_session", {})
            h, m = map(int, ts_cfg.get("work_start", "07:00").split(":"))
            today = datetime.now().date()
            base = datetime(today.year, today.month, today.day, h, m)
            times = [base + timedelta(hours=5 * i) for i in range(4)]

        def _fmt(t: datetime) -> str:
            hour = t.hour % 12 or 12
            ampm = "AM" if t.hour < 12 else "PM"
            return f"{hour}:{t.minute:02d} {ampm}"

        return " · ".join(_fmt(t) for t in times)

    # _update_tray_triple
    # Pushes the current triple-session state and session-times string to the tray so
    # the menu label and info item stay in sync after config changes.
    def _update_tray_triple(self) -> None:
        if self._tray:
            enabled = self._cfg.get("triple_session", {}).get("enabled", False)
            self._tray.set_triple_session(enabled, self._triple_times_str())

    # _spawn_fetch
    # Launches _fetch in a new daemon thread so the network call never freezes the
    # Qt main thread or the UI. Daemon threads are automatically killed when the app exits.
    def _spawn_fetch(self) -> None:
        threading.Thread(target=self._fetch, daemon=True).start()

    # _fetch
    # Runs in a background thread. Reads the saved credentials and calls the claude.ai
    # API for the latest usage data. On success it emits the percentage and reset time
    # via the bridge. On auth failure it emits an error message. On any other network
    # error it emits pct=-1 so the bar retains its last known fill level.
    def _fetch(self) -> None:
        if not self._alive:
            return
        key = self._cfg.get("session_key", "")
        org = self._cfg.get("org_id", "")
        try:
            raw = claude_client.get_usage(key, org)
            pct, reset_at = claude_client.parse_usage(raw)
            log.info("Usage: %.1f%% (reset_at=%s)", pct, reset_at)
            self._bridge.data_ready.emit(pct, reset_at, None)
            if self._tray:
                self._tray.set_tooltip(f"Claude: {pct:.0f}% used")
        except claude_client.AuthError as exc:
            log.warning("Auth error: %s", exc)
            self._bridge.data_ready.emit(0.0, None, "Auth error · right-click to fix")
        except Exception as exc:
            log.warning("Fetch error: %s", exc)
            # pct=-1 tells set_data to keep last known fill level
            self._bridge.data_ready.emit(-1.0, None, "Offline")

    # ------------------------------------------------------------------ #
    # Slot handlers — all run in the Qt main thread
    # ------------------------------------------------------------------ #

    # _on_data
    # Receives fresh usage data from the _Bridge signal and forwards it to the bar
    # window so it can repaint with the updated percentage and countdown.
    def _on_data(self, pct: float, reset_at, error_text) -> None:
        if pct >= 0:
            self._last_pct = pct
        self._last_reset_at, self._last_error = reset_at, error_text
        if self._view:
            self._view.set_data(pct, reset_at, error_text)
        if self._notifier:
            self._notifier.check(pct, reset_at)
        self._maybe_adjust_poll(pct)

    # _on_toggle
    # Shows or hides the bar (whatever the display mode) in response to the
    # "Show bar" / "Hide bar" menu item in the system tray.
    def _on_toggle(self, visible: bool) -> None:
        self._user_visible = visible
        if self._view:
            self._view.set_user_visible(visible)

    # _on_reconfigure
    # Opens the setup wizard so the user can update their session key. If they complete
    # it successfully the config is reloaded and the polling timer is restarted so the
    # new credentials take effect immediately.
    def _on_reconfigure(self) -> None:
        dlg = WizardDialog(self._cfg)
        if dlg.exec() == _ACCEPTED:
            self._cfg = cfg_mod.load()
            if self._view:
                self._view.set_config(self._cfg)
            if self._notifier:
                self._notifier._cfg = self._cfg
            self._start_polling()
            self._start_session_scheduler()
            self._update_tray_triple()

    # _on_settings
    # Opens the settings dialog. On save, reloads config from disk, switches display
    # mode if it changed (otherwise re-applies the config to the current view), and
    # restarts the polling and session-schedule timers.
    def _on_settings(self) -> None:
        from .settings_dialog import SettingsDialog

        dlg = SettingsDialog(self._cfg)
        if dlg.exec() == _ACCEPTED:
            self._cfg = cfg_mod.load()
            if self._cfg.get("display_mode", "floating") != self._view_mode:
                self._start_view()
            elif self._view:
                self._view.set_config(self._cfg)
            if self._notifier:
                self._notifier._cfg = self._cfg
            self._start_polling()
            self._start_session_scheduler()
            self._update_tray_triple()

    # _on_toggle_triple
    # Flips the triple_session.enabled flag in config, saves it, and restarts the
    # scheduler so the change takes effect immediately.
    def _on_toggle_triple(self) -> None:
        ts = self._cfg.setdefault("triple_session", {})
        ts["enabled"] = not ts.get("enabled", False)
        cfg_mod.save(self._cfg)
        self._start_session_scheduler()
        self._update_tray_triple()
        log.info("Triple session %s", "enabled" if ts["enabled"] else "disabled")

    # _install_native_filter
    # Registers the native Windows event filter with the Qt application so that
    # sleep/resume cycles and display / taskbar changes reach the active view.
    def _install_native_filter(self) -> None:
        self._native_filter = _NativeEventFilter(self._on_resume, self._on_display_change)
        self._qt.installNativeEventFilter(self._native_filter)

    # _on_resume
    # Called on the main thread when Windows signals a resume from sleep or hibernate.
    # Lets the view re-show / re-layout (Windows can suppress windows during session
    # transitions and display geometry may have changed), then fetches immediately.
    def _on_resume(self) -> None:
        log.info("System resumed from sleep — refreshing display")
        if self._view:
            self._view.on_resume()
        self._spawn_fetch()

    # _on_display_change
    # Work area, monitor layout, DPI or taskbar changed — let the view re-layout.
    def _on_display_change(self) -> None:
        if self._view:
            self._view.on_display_change()

    # _on_exit
    # Handles the Exit action from the tray or context menu. Sets the alive flag to
    # False so any in-flight fetch thread exits cleanly, stops the tray icon, and
    # asks Qt to shut down the event loop.
    def _on_exit(self) -> None:
        log.info("Exiting")
        self._alive = False
        if self._tray:
            self._tray.stop()
        self._qt.quit()


# main
# Entry point for `python -m claudeusagebar`, the console script and the frozen exe.
# `--selfcheck` is the packaging smoke test (see selfcheck.py): it never reads the
# real config or session key, writes no log and makes no network call.
def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if "--selfcheck" in args:
        from .selfcheck import run

        return run()
    _setup_logging()
    App().run()
    return 0
