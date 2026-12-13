# PyInstaller spec for ClaudeUsageBar: one-dir, windowed.
#
# Build with  .\packaging\build.ps1 -Installer  rather than calling PyInstaller directly:
# it puts the work dirs in %TEMP%, runs the smoke test, zips, and builds the installer.
#
# The version is read from src/claudeusagebar/__init__.py and written into the exe's
# Properties tab here, so there is no separate version file to keep in step.

import re
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

APP_NAME = "ClaudeUsageBar"
PACKAGE = "claudeusagebar"

repo_root = Path(SPECPATH).parent
pkg_dir = repo_root / "src" / PACKAGE

version = re.search(
    r'^__version__\s*=\s*"([^"]+)"', (pkg_dir / "__init__.py").read_text(encoding="utf-8"), re.M
).group(1)
parts = tuple(([int(x) for x in re.findall(r"\d+", version)] + [0, 0, 0, 0])[:4])

version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=parts, prodvers=parts),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("CompanyName", "Dan Couchman"),
            StringStruct("FileDescription", "Claude Usage Bar"),
            StringStruct("FileVersion", version),
            StringStruct("ProductName", APP_NAME),
            StringStruct("ProductVersion", version),
            StringStruct("OriginalFilename", f"{APP_NAME}.exe"),
        ])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)

a = Analysis(
    [str(Path(SPECPATH) / "entry.py")],   # imports claudeusagebar.main:main; see entry.py
    pathex=[str(repo_root / "src")],
    binaries=[],
    datas=[],   # nothing to ship: the tray icon is drawn in code, config lives in %APPDATA%
    hiddenimports=[
        'pystray._win32',   # Windows backend — always missed by static scanner
        'PIL.Image',
        'PIL.ImageDraw',
        'PyQt6.QtWidgets',
        'PyQt6.QtCore',
        'PyQt6.QtGui',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PyQt6.QtWebEngineWidgets', 'PyQt6.QtWebEngineCore',
        'PyQt6.QtMultimedia', 'PyQt6.QtSql', 'PyQt6.QtBluetooth', 'tkinter',
        # Unused packages pulled in from the build env / hooks (disk-only bloat)
        'numpy', 'yaml', 'setuptools',
        'PyQt6.QtPdf', 'PyQt6.QtPdfWidgets',
    ],
    noarchive=False,
)

# Drop disk-only bloat that the app never uses: the 20 MB software-OpenGL
# fallback DLL and the Qt translation catalogs (app is English-only).
def _keep_binary(entry):
    name = entry[0].replace('\\', '/').lower()
    return 'opengl32sw' not in name and 'qt6pdf' not in name

def _keep_data(entry):
    name = entry[0].replace('\\', '/').lower()
    return '/translations/' not in name and not name.startswith('translations/')

a.binaries = [b for b in a.binaries if _keep_binary(b)]
a.datas = [d for d in a.datas if _keep_data(d)]

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False, strip=False, upx=False,
    console=False,   # no console window
    icon=str(pkg_dir / "resources" / f"{PACKAGE}.ico"),
    version=version_info,
)

coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    strip=False, upx=False, upx_exclude=[],
    name=APP_NAME,  # → dist\ClaudeUsageBar\
)
