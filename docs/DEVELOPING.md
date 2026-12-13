# Developing Claude Usage Bar

Everything for working on the app rather than using it. The [README](../README.md) is
for users.

## Running from source

Running from source uses a Python virtual environment (venv), so the app's
dependencies stay separate from your system Python. All commands below are run from
the **project root** (the folder that contains `README.md` and `pyproject.toml`).

### 1. Check Python is available

```powershell
py --version
```

You need 3.11 or later. If `py` isn't found, install Python from python.org .

### 2. Create the virtual environment (one-time)

```powershell
py -m venv .venv
```

This creates a `.venv\` folder in the project root.

### 3. Activate it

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

### 4. Install the dependencies (one-time, and again after updates)

```powershell
python -m pip install --upgrade pip
python -m pip install -e ".[dev,build]"
```

This installs the app itself (editable, so your edits take effect without reinstalling)
plus PyQt6, requests, pystray and Pillow, and the `dev` (pytest, ruff) and `build`
(PyInstaller) extras, into `.venv` only. `pyproject.toml` is the only list of
dependencies.

### 5. Start the application

```powershell
python -m claudeusagebar
```

The terminal stays open and shows the log output. On first launch the setup wizard
opens (see First-time Setup in the [README](../README.md)). After that, the bar appears straight
away and an icon is added to the system tray.

**Running without a console window:** use `pythonw` instead of `python`. You don't need
to activate the venv first if you call it by its full path:

```powershell
.\.venv\Scripts\pythonw.exe -m claudeusagebar
```

The same command works as the target of a desktop shortcut or a Startup-folder
shortcut. Set the shortcut's **Start in** field to the project root. Log output still
goes to `%APPDATA%\ClaudeUsageBar\app.log`.

### Stopping the application

Right-click the tray icon (or the bar) and choose **Exit**. Pressing **Ctrl+C** in the
terminal may not stop it, because the Qt event loop is running. If it doesn't,
close the terminal window.

### Day-to-day

| Task | Command (from the project root) |
|------|---------------------------------|
| Start (with console) | `.\.venv\Scripts\Activate.ps1` then `python -m claudeusagebar` |
| Start (no console) | `.\.venv\Scripts\pythonw.exe -m claudeusagebar` |
| Update dependencies | `.\.venv\Scripts\python.exe -m pip install -e ".[dev,build]" --upgrade` |
| Leave the venv | `deactivate` |
| Rebuild the venv from scratch | Delete `.venv\`, then repeat steps 2–4 |

## Tests and lint

```powershell
.\.venv\Scripts\python -m pytest          # unit tests (no network, no real config)
.\.venv\Scripts\ruff check .              # lint
.\.venv\Scripts\ruff format .             # format
```

The app talks to claude.ai's internal API, so the tests stop short of it; checking a
change against the live service by hand is still part of the job (the PRD has the
checklist).

## Building the exe and installer

```powershell
.\packaging\build.ps1 -Installer   # build, smoke-test, zip and installer -> dist\
.\packaging\build.ps1              # build, smoke-test and zip only
.\packaging\build.ps1 -Clean       # also discard PyInstaller's cache first
```

Needs the `build` extra (above) and [Inno Setup 6](https://jrsoftware.org/isinfo.php)
for `-Installer`. Output:

- `dist\ClaudeUsageBar\ClaudeUsageBar.exe`, the one-folder bundle
- `dist\ClaudeUsageBar-<version>-win64.zip` and `.zip.sha256`
- `dist\ClaudeUsageBar-<version>-setup.exe` (with `-Installer`)

Before zipping, the script runs the frozen exe with `--selfcheck`: it renders the bar
offscreen with made-up data, draws the tray icon, imports every view and checks the
HTTPS certificate bundle — without reading your config or touching the network.
PyInstaller works in `%TEMP%`, not in this OneDrive folder.

The version lives only in `src/claudeusagebar/__init__.py`; the exe's Properties tab,
the zip and installer names and the installer's own version all come from it. Never
change the installer's `AppId`: it is how an installed copy is found and upgraded.

The icon is generated: `python tools\make_icon.py` rewrites
`src\claudeusagebar\resources\claudeusagebar.ico` from the tray icon's design.

## Layout

```
src/claudeusagebar/
├── __init__.py          __version__, the only version number
├── __main__.py          python -m claudeusagebar
├── main.py              App: wires all components together; main()
├── selfcheck.py         --selfcheck, the packaging smoke test
├── bar_window.py        Floating-mode bar window (frameless PyQt6)
├── bar_painter.py       Shared bar rendering (paint_bar, BarState)
├── taskbar_bar.py       Taskbar strip display mode
├── titlebar_dock.py     Docked-to-Claude-windows display mode
├── win32.py             ctypes Win32 wrappers and WinEventHooks
├── wizard.py            3-page setup wizard dialog
├── settings_dialog.py   Settings dialog (display mode, poll interval, width, colours, triple session)
├── tray.py              System tray icon (pystray + Pillow)
├── notifier.py          Windows notifications at the usage thresholds
├── claude_client.py     HTTP client for claude.ai internal API
├── config.py            Config file read/write
└── resources/           claudeusagebar.ico (the exe's icon)
tests/                   pytest
tools/make_icon.py       regenerates the icon
packaging/               build.ps1, claudeusagebar.spec, entry.py, installer.iss, README.txt
docs/                    PRD, SPEC-display-modes, BACKLOG, DEVELOPING; releases/, reports/
```
