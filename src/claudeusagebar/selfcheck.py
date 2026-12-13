# selfcheck.py
# `ClaudeUsageBar.exe --selfcheck`: the packaging smoke test that packaging/build.ps1 runs
# after every build. A build that succeeds can still ship broken — a module PyInstaller
# missed (pystray's Windows backend is the classic), or HTTPS certificates left out — and
# none of that shows until someone double-clicks it.
#
# It builds the floating bar offscreen with made-up data and renders it, draws the tray
# icon without showing it, imports every view, and checks the CA bundle `requests` needs.
# It never reads or writes the real config (pointed at a temp folder), never sees the
# session key, writes no log and makes no network call. Prints `self-check OK` and returns
# 0, or names what failed and returns 1.

import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path


def run() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    problems: list[str] = []

    from . import config as cfg_mod

    saved = cfg_mod.CONFIG_DIR, cfg_mod.CONFIG_FILE
    with tempfile.TemporaryDirectory(prefix="claudeusagebar-selfcheck-") as tmp:
        cfg_mod.CONFIG_DIR = Path(tmp)
        cfg_mod.CONFIG_FILE = Path(tmp) / "config.json"
        try:
            _check(cfg_mod, problems)
        except Exception as exc:  # noqa: BLE001 - any failure is the answer
            problems.append(f"{type(exc).__name__}: {exc}")
        finally:
            cfg_mod.CONFIG_DIR, cfg_mod.CONFIG_FILE = saved

    if problems:
        for problem in problems:
            print(f"self-check FAILED: {problem}", file=sys.stderr)
        return 1
    print("self-check OK")
    return 0


def _check(cfg_mod, problems: list[str]) -> None:
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv[:1])

    # Every view and dialog imports: main.py loads these lazily, so a missing one
    # would otherwise only surface when the user switches display mode.
    from . import notifier, settings_dialog, taskbar_bar, titlebar_dock, wizard  # noqa: F401
    from .bar_window import BarWindow
    from .tray import _build_icon

    cfg = cfg_mod.load()  # defaults: the temp folder has no config.json
    bar = BarWindow(cfg)
    # Aware, as the API returns it: a naive time raises inside paintEvent, which PyQt6
    # turns into a hard abort of the whole process.
    bar.set_data(42.0, datetime.now(timezone.utc) + timedelta(hours=2), None)
    image = bar.grab().toImage()
    if image.isNull() or image.width() == 0:
        problems.append("the floating bar rendered nothing")
    bar.close_view()
    app.processEvents()

    icon = _build_icon()
    if icon.size[0] == 0:
        problems.append("the tray icon drew nothing")

    import pystray

    # pystray picks its backend at import; a frozen build missing pystray._win32 falls
    # back to one that cannot show a Windows tray icon.
    if sys.platform == "win32" and pystray.Icon.__module__ != "pystray._win32":
        problems.append(f"pystray picked the wrong backend: {pystray.Icon.__module__}")

    import certifi

    if not Path(certifi.where()).is_file():
        problems.append(f"CA bundle missing, HTTPS would fail: {certifi.where()}")
