# -*- mode: python ; coding: utf-8 -*-
block_cipher = None

a = Analysis(
    ['ClaudeUsageBar/main.py'],
    pathex=[],
    binaries=[],
    datas=[],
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
    cipher=block_cipher,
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

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name='ClaudeUsageBar',
    debug=False, strip=False, upx=False,
    console=False,   # no console window
    icon='ClaudeUsageBar.ico',
    version='version.txt',
)

coll = COLLECT(
    exe, a.binaries, a.zipfiles, a.datas,
    strip=False, upx=False, upx_exclude=[],
    name='ClaudeUsageBar',  # → dist\ClaudeUsageBar\
)
