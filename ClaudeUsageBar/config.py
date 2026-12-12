# config.py
# Handles reading and writing the application configuration stored in the Windows AppData
# folder. Provides sensible defaults and merges them with any saved user preferences so
# missing keys never cause errors.

import copy
import json
import os
from pathlib import Path

# CONFIG_DIR and CONFIG_FILE
# The folder and file where settings are persisted on disk, typically:
# C:\Users\YourName\AppData\Roaming\ClaudeUsageBar\config.json
CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / "ClaudeUsageBar"
CONFIG_FILE = CONFIG_DIR / "config.json"

# _DEFAULTS
# Factory-fresh settings used when no config file exists yet, or as a fallback for any
# keys that are missing from a saved config. Contains window position, bar colours, and
# the polling interval.
_DEFAULTS: dict = {
    "session_key": None,
    "org_id": None,
    "poll_interval_minutes": 5,
    "rag_mode": False,
    "reset_display": "countdown",
    "window": {"x": None, "y": 10, "width": 123},
    "colors": {
        "fill": "#14532D",       # used-tokens portion of bar
        "background": "#030A05", # unused-tokens portion of bar
        "text": "#86EFAC",       # countdown and percentage text
    },
    "triple_session": {
        "enabled": False,
        "work_start": "07:00",   # HH:MM local time — first session trigger of the day
        "prompt": "Hi",          # message sent to claude.ai to activate each session
    },
    "notifications": {
        "enabled": True,
        "thresholds": [80, 90],  # fire a toast when usage first crosses these percentages
    },
    "rag_thresholds": {"amber": 80, "red": 90},
    "opacity": 1.0,
    "click_through": False,
    # Display mode: "floating" (draggable bar), "taskbar" (thin strip above the
    # taskbar) or "titlebar" (docked into the title bar of every Claude window).
    "display_mode": "floating",
    "taskbar_bar": {"height": 5},        # logical px, 1-20
    "titlebar": {
        "width_mode": "compact",         # "compact" (one caption button) | "wide"
        "wide_width": 160,               # logical px used in wide mode
        "gap": 2,                        # logical px between bar and minimise button
        "bar_height_pct": 80,            # bar height as % of the title-bar height (desktop app)
        "terminal_bar_height_pct": 100,  # same, for terminals (cmd / PowerShell / Windows Terminal)
        "compact_width_pct": 75,         # compact width as % of one caption button
        # The Claude desktop app draws its own title bar (DWM reports no caption
        # buttons), so its geometry is given here in logical px (scaled by DPI).
        # "reserve" skips the app's own button left of minimise (incognito ghost).
        "desktop_app_geometry": {"top": 0, "height": 44, "button_width": 46,
                                 "right_inset": 0, "reserve": 46},
        "dock_desktop_app": True,
        "dock_terminals": True,
        "require_active_tab": True,      # terminal title must look like Claude Code
        "title_regex": r"^[^\w\s]\s",   # Claude Code title prefix: glyph + space
        "cli_process_names": ["claude.exe"],
        "terminal_classes": ["CASCADIA_HOSTING_WINDOW_CLASS", "ConsoleWindowClass"],
        "class_overrides": {},           # {"<window class>": {"top":n,"height":n,"right_inset":n}}
    },
}


# load
# Reads the config file from disk and merges it with the defaults so every key is always
# present. Every dict-valued default is merged one level deep with the saved values. If the file does not exist or cannot be read, the pure defaults are returned
# so the app always gets a usable dictionary.
def load() -> dict:
    if not CONFIG_FILE.exists():
        return _deep_copy_defaults()
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            data = json.load(f)
        merged = _deep_copy_defaults()
        for k, v in data.items():
            if isinstance(merged.get(k), dict) and isinstance(v, dict):
                merged[k] = {**merged[k], **v}
            else:
                merged[k] = v
        return merged
    except Exception:
        return _deep_copy_defaults()


# save
# Writes the in-memory config dictionary to the JSON file on disk, creating the folder
# first if it does not exist yet.
def save(cfg: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


# is_configured
# Returns True only when both a session_key and an org_id have been saved, which means
# the user has completed the setup wizard at least once.
def is_configured(cfg: dict) -> bool:
    return bool(cfg.get("session_key") and cfg.get("org_id"))


# _deep_copy_defaults
# Creates a fresh, fully independent copy of the default settings so editing nested
# dicts or lists later never mutates the original _DEFAULTS template.
def _deep_copy_defaults() -> dict:
    return copy.deepcopy(_DEFAULTS)
