# win32.py
# Thin ctypes wrappers around the Windows APIs used by the taskbar-strip and
# title-bar docking modes: window geometry, DWM attributes, DPI, WinEvent hooks,
# process snapshots, AppBar queries and full-screen detection. Every function has
# explicit argtypes/restype so 64-bit HWNDs and handles are never truncated.

import ctypes
import ctypes.wintypes as wt
import logging
from typing import Callable, Optional

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
shell32 = ctypes.WinDLL("shell32")

HWND = wt.HWND
LONG_PTR = ctypes.c_ssize_t

# ---------------------------------------------------------------- constants

GWL_EXSTYLE = -20
GWL_STYLE = -16
WS_CAPTION = 0x00C00000
WS_SYSMENU = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_TOPMOST = 0x00000008
WS_EX_NOACTIVATE = 0x08000000

GW_OWNER = 4
GW_HWNDPREV = 3

HWND_TOP = 0
HWND_TOPMOST = -1

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SWP_NOOWNERZORDER = 0x0200

DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14
DWMWA_CAPTION_BUTTON_BOUNDS = 5

SM_CYCAPTION = 4
SM_CYSIZEFRAME = 33
SM_CXPADDEDBORDER = 92

MONITOR_DEFAULTTONEAREST = 2
MONITOR_DEFAULTTOPRIMARY = 1

WM_NCLBUTTONDOWN = 0x00A1
WM_NCLBUTTONDBLCLK = 0x00A3
HTCAPTION = 2

# WinEvents
EVENT_SYSTEM_FOREGROUND = 0x0003
EVENT_SYSTEM_MOVESIZEEND = 0x000B
EVENT_SYSTEM_MINIMIZESTART = 0x0016
EVENT_SYSTEM_MINIMIZEEND = 0x0017
EVENT_OBJECT_DESTROY = 0x8001
EVENT_OBJECT_SHOW = 0x8002
EVENT_OBJECT_HIDE = 0x8003
EVENT_OBJECT_REORDER = 0x8004
EVENT_OBJECT_LOCATIONCHANGE = 0x800B
EVENT_OBJECT_NAMECHANGE = 0x800C
EVENT_OBJECT_CLOAKED = 0x8017
EVENT_OBJECT_UNCLOAKED = 0x8018
WINEVENT_OUTOFCONTEXT = 0x0000
WINEVENT_SKIPOWNPROCESS = 0x0002
OBJID_WINDOW = 0

# AppBar
ABM_GETSTATE = 0x4
ABM_GETTASKBARPOS = 0x5
ABS_AUTOHIDE = 0x1
ABE_LEFT, ABE_TOP, ABE_RIGHT, ABE_BOTTOM = 0, 1, 2, 3

# SHQueryUserNotificationState
QUNS_BUSY = 2
QUNS_RUNNING_D3D_FULL_SCREEN = 3
QUNS_PRESENTATION_MODE = 4

TH32CS_SNAPPROCESS = 0x2
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


# ---------------------------------------------------------------- structures

class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT),
                ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


class APPBARDATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", HWND), ("uCallbackMessage", wt.UINT),
                ("uEdge", wt.UINT), ("rc", wt.RECT), ("lParam", wt.LPARAM)]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD),
                ("th32ProcessID", wt.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", wt.LONG),
                ("dwFlags", wt.DWORD), ("szExeFile", wt.WCHAR * 260)]


# ---------------------------------------------------------------- prototypes

WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, HWND, wt.LPARAM)
WINEVENTPROC = ctypes.WINFUNCTYPE(None, wt.HANDLE, wt.DWORD, HWND, wt.LONG,
                                  wt.LONG, wt.DWORD, wt.DWORD)


def _proto(dll, name, restype, *argtypes):
    f = getattr(dll, name)
    f.restype = restype
    f.argtypes = argtypes
    return f


_EnumWindows = _proto(user32, "EnumWindows", wt.BOOL, WNDENUMPROC, wt.LPARAM)
_IsWindow = _proto(user32, "IsWindow", wt.BOOL, HWND)
_IsWindowVisible = _proto(user32, "IsWindowVisible", wt.BOOL, HWND)
_IsIconic = _proto(user32, "IsIconic", wt.BOOL, HWND)
_GetClassNameW = _proto(user32, "GetClassNameW", ctypes.c_int, HWND, wt.LPWSTR, ctypes.c_int)
_GetWindowTextW = _proto(user32, "GetWindowTextW", ctypes.c_int, HWND, wt.LPWSTR, ctypes.c_int)
_GetWindowTextLengthW = _proto(user32, "GetWindowTextLengthW", ctypes.c_int, HWND)
_GetWindowThreadProcessId = _proto(user32, "GetWindowThreadProcessId", wt.DWORD,
                                   HWND, ctypes.POINTER(wt.DWORD))
_GetWindow = _proto(user32, "GetWindow", HWND, HWND, wt.UINT)
_GetWindowRect = _proto(user32, "GetWindowRect", wt.BOOL, HWND, ctypes.POINTER(wt.RECT))
_GetWindowLongPtrW = _proto(user32, "GetWindowLongPtrW", LONG_PTR, HWND, ctypes.c_int)
_SetWindowLongPtrW = _proto(user32, "SetWindowLongPtrW", LONG_PTR, HWND, ctypes.c_int, LONG_PTR)
_SetWindowPos = _proto(user32, "SetWindowPos", wt.BOOL, HWND, HWND,
                       ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT)
_GetForegroundWindow = _proto(user32, "GetForegroundWindow", HWND)
_GetDpiForWindow = _proto(user32, "GetDpiForWindow", wt.UINT, HWND)
_GetSystemMetricsForDpi = _proto(user32, "GetSystemMetricsForDpi", ctypes.c_int,
                                 ctypes.c_int, wt.UINT)
_MonitorFromWindow = _proto(user32, "MonitorFromWindow", wt.HMONITOR, HWND, wt.DWORD)
_MonitorFromPoint = _proto(user32, "MonitorFromPoint", wt.HMONITOR, wt.POINT, wt.DWORD)
_GetMonitorInfoW = _proto(user32, "GetMonitorInfoW", wt.BOOL, wt.HMONITOR,
                          ctypes.POINTER(MONITORINFO))
_FindWindowW = _proto(user32, "FindWindowW", HWND, wt.LPCWSTR, wt.LPCWSTR)
_ReleaseCapture = _proto(user32, "ReleaseCapture", wt.BOOL)
_PostMessageW = _proto(user32, "PostMessageW", wt.BOOL, HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
_RegisterWindowMessageW = _proto(user32, "RegisterWindowMessageW", wt.UINT, wt.LPCWSTR)
_SetWinEventHook = _proto(user32, "SetWinEventHook", wt.HANDLE, wt.DWORD, wt.DWORD,
                          wt.HMODULE, WINEVENTPROC, wt.DWORD, wt.DWORD, wt.DWORD)
_UnhookWinEvent = _proto(user32, "UnhookWinEvent", wt.BOOL, wt.HANDLE)
_GetCursorPos = _proto(user32, "GetCursorPos", wt.BOOL, ctypes.POINTER(wt.POINT))
_SetLayeredWindowAttributes = _proto(user32, "SetLayeredWindowAttributes", wt.BOOL,
                                     HWND, wt.DWORD, ctypes.c_ubyte, wt.DWORD)

_DwmGetWindowAttribute = _proto(dwmapi, "DwmGetWindowAttribute", ctypes.c_long,
                                HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD)

_SHAppBarMessage = _proto(shell32, "SHAppBarMessage", ctypes.c_size_t,
                          wt.DWORD, ctypes.POINTER(APPBARDATA))
_SHQueryUserNotificationState = _proto(shell32, "SHQueryUserNotificationState",
                                       ctypes.c_long, ctypes.POINTER(ctypes.c_int))

_CreateToolhelp32Snapshot = _proto(kernel32, "CreateToolhelp32Snapshot", wt.HANDLE,
                                   wt.DWORD, wt.DWORD)
_Process32FirstW = _proto(kernel32, "Process32FirstW", wt.BOOL, wt.HANDLE,
                          ctypes.POINTER(PROCESSENTRY32W))
_Process32NextW = _proto(kernel32, "Process32NextW", wt.BOOL, wt.HANDLE,
                         ctypes.POINTER(PROCESSENTRY32W))
_CloseHandle = _proto(kernel32, "CloseHandle", wt.BOOL, wt.HANDLE)
_OpenProcess = _proto(kernel32, "OpenProcess", wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
_QueryFullProcessImageNameW = _proto(kernel32, "QueryFullProcessImageNameW", wt.BOOL,
                                     wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD))
_GetConsoleWindow = _proto(kernel32, "GetConsoleWindow", HWND)
_AttachConsole = _proto(kernel32, "AttachConsole", wt.BOOL, wt.DWORD)
_FreeConsole = _proto(kernel32, "FreeConsole", wt.BOOL)


# ---------------------------------------------------------------- helpers

Rect = tuple[int, int, int, int]   # left, top, right, bottom (physical px)


def _r(rc: wt.RECT) -> Rect:
    return rc.left, rc.top, rc.right, rc.bottom


def h(hwnd) -> int:
    """Normalise an HWND (None / int / c_void_p) to a plain int (0 for NULL)."""
    return int(hwnd or 0)


def enum_windows() -> list[int]:
    out: list[int] = []

    def cb(hwnd, _):
        out.append(h(hwnd))
        return True

    _EnumWindows(WNDENUMPROC(cb), 0)
    return out


def is_window(hwnd: int) -> bool:
    return bool(_IsWindow(hwnd))


def is_visible(hwnd: int) -> bool:
    return bool(_IsWindowVisible(hwnd))


def is_minimized(hwnd: int) -> bool:
    return bool(_IsIconic(hwnd))


_class_buf = ctypes.create_unicode_buffer(256)   # reused: only called on the main thread


def class_name(hwnd: int) -> str:
    n = _GetClassNameW(hwnd, _class_buf, 256)
    return _class_buf.value if n > 0 else ""


def window_text(hwnd: int) -> str:
    n = _GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    _GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def window_pid(hwnd: int) -> int:
    pid = wt.DWORD()
    _GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def owner(hwnd: int) -> int:
    return h(_GetWindow(hwnd, GW_OWNER))


def prev_window(hwnd: int) -> int:
    return h(_GetWindow(hwnd, GW_HWNDPREV))


def window_rect(hwnd: int) -> Optional[Rect]:
    rc = wt.RECT()
    return _r(rc) if _GetWindowRect(hwnd, ctypes.byref(rc)) else None


def style(hwnd: int) -> int:
    return _GetWindowLongPtrW(hwnd, GWL_STYLE)


def exstyle(hwnd: int) -> int:
    return _GetWindowLongPtrW(hwnd, GWL_EXSTYLE)


def set_exstyle_bits(hwnd: int, add: int = 0, remove: int = 0) -> None:
    cur = _GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    new = (cur | add) & ~remove
    if new != cur:
        _SetWindowLongPtrW(hwnd, GWL_EXSTYLE, new)


def make_click_through(hwnd: int, opaque_layer: bool) -> None:
    """Add WS_EX_LAYERED|WS_EX_TRANSPARENT so mouse input passes through. When the
    window isn't already painted as a per-pixel-alpha layered window (RDP mode),
    opaque_layer gives it a plain 100% alpha layer so it doesn't turn invisible."""
    set_exstyle_bits(hwnd, add=WS_EX_LAYERED | WS_EX_TRANSPARENT)
    if opaque_layer:
        _SetLayeredWindowAttributes(hwnd, 0, 255, 0x2)  # LWA_ALPHA


def set_window_pos(hwnd: int, insert_after: int, x: int, y: int, w: int, hgt: int,
                   flags: int) -> bool:
    return bool(_SetWindowPos(hwnd, insert_after, x, y, w, hgt, flags))


def is_topmost(hwnd: int) -> bool:
    return bool(exstyle(hwnd) & WS_EX_TOPMOST)


def cursor_pos() -> tuple[int, int]:
    """Cursor position in physical screen pixels."""
    pt = wt.POINT()
    _GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def foreground_window() -> int:
    return h(_GetForegroundWindow())


def dpi_for_window(hwnd: int) -> int:
    try:
        return _GetDpiForWindow(hwnd) or 96
    except Exception:
        return 96


def metric_for_dpi(index: int, dpi: int) -> int:
    return _GetSystemMetricsForDpi(index, dpi)


def _dwm_rect(hwnd: int, attr: int) -> Optional[Rect]:
    rc = wt.RECT()
    hr = _DwmGetWindowAttribute(hwnd, attr, ctypes.byref(rc), ctypes.sizeof(rc))
    return _r(rc) if hr == 0 else None


def extended_frame_bounds(hwnd: int) -> Optional[Rect]:
    """Visible frame rect (excludes the invisible resize borders), screen coords."""
    return _dwm_rect(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS)


def caption_button_bounds(hwnd: int) -> Optional[Rect]:
    """Min/max/close button area, relative to the window rect."""
    return _dwm_rect(hwnd, DWMWA_CAPTION_BUTTON_BOUNDS)


def is_cloaked(hwnd: int) -> bool:
    v = ctypes.c_int(0)
    hr = _DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v))
    return hr == 0 and v.value != 0


def monitor_rects_for_window(hwnd: int) -> tuple[Rect, Rect]:
    """(monitor rect, work-area rect) of the monitor nearest to hwnd."""
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(mi)
    _GetMonitorInfoW(_MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST), ctypes.byref(mi))
    return _r(mi.rcMonitor), _r(mi.rcWork)


def primary_monitor_rects() -> tuple[Rect, Rect, int]:
    """(monitor rect, work-area rect, HMONITOR) of the primary monitor."""
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(mi)
    hmon = _MonitorFromPoint(wt.POINT(0, 0), MONITOR_DEFAULTTOPRIMARY)
    _GetMonitorInfoW(hmon, ctypes.byref(mi))
    return _r(mi.rcMonitor), _r(mi.rcWork), int(hmon or 0)


def monitor_handle_for_window(hwnd: int) -> int:
    return int(_MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST) or 0)


def taskbar_hwnd() -> int:
    return h(_FindWindowW("Shell_TrayWnd", None))


def taskbar_pos() -> Optional[tuple[Rect, int]]:
    """(taskbar rect, edge ABE_*) of the main taskbar, or None."""
    abd = APPBARDATA()
    abd.cbSize = ctypes.sizeof(abd)
    if not _SHAppBarMessage(ABM_GETTASKBARPOS, ctypes.byref(abd)):
        return None
    return _r(abd.rc), abd.uEdge


def taskbar_autohide() -> bool:
    abd = APPBARDATA()
    abd.cbSize = ctypes.sizeof(abd)
    return bool(_SHAppBarMessage(ABM_GETSTATE, ctypes.byref(abd)) & ABS_AUTOHIDE)


def notification_state_fullscreen() -> bool:
    """True when the shell reports a full-screen / presentation app."""
    st = ctypes.c_int(0)
    if _SHQueryUserNotificationState(ctypes.byref(st)) != 0:
        return False
    return st.value in (QUNS_BUSY, QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE)


def register_window_message(name: str) -> int:
    return _RegisterWindowMessageW(name)


def start_caption_drag(target: int, x: int, y: int) -> None:
    """Hand a left-button drag over to target's title bar (move the window)."""
    _ReleaseCapture()
    _PostMessageW(target, WM_NCLBUTTONDOWN, HTCAPTION, _make_lparam(x, y))


def caption_double_click(target: int, x: int, y: int) -> None:
    _PostMessageW(target, WM_NCLBUTTONDBLCLK, HTCAPTION, _make_lparam(x, y))


def _make_lparam(x: int, y: int) -> int:
    return ((y & 0xFFFF) << 16) | (x & 0xFFFF)


# ---------------------------------------------------------------- processes

def process_snapshot() -> dict[int, tuple[int, str]]:
    """{pid: (parent pid, lower-case exe name)} for every running process."""
    snap = _CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    out: dict[int, tuple[int, str]] = {}
    if not snap or snap == INVALID_HANDLE_VALUE:
        return out
    try:
        pe = PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(pe)
        ok = _Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            out[pe.th32ProcessID] = (pe.th32ParentProcessID, pe.szExeFile.lower())
            ok = _Process32NextW(snap, ctypes.byref(pe))
    finally:
        _CloseHandle(snap)
    return out


def process_image_name(pid: int) -> str:
    """Lower-case exe file name of pid, or '' if it can't be opened."""
    hp = _OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not hp:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wt.DWORD(1024)
        if not _QueryFullProcessImageNameW(hp, 0, buf, ctypes.byref(n)):
            return ""
        return buf.value.rsplit("\\", 1)[-1].lower()
    finally:
        _CloseHandle(hp)


def has_own_console() -> bool:
    return bool(_GetConsoleWindow())


def console_window_of(pid: int) -> int:
    """Attach to pid's console just long enough to read its window handle.
    Only safe when this process has no console of its own."""
    if not _AttachConsole(pid):
        return 0
    try:
        return h(_GetConsoleWindow())
    finally:
        _FreeConsole()


# ---------------------------------------------------------------- WinEvent hooks

class WinEventHooks:
    """Owns a set of out-of-context WinEvent hooks that all call one Python callback
    as callback(event, hwnd, id_object, id_child). Must be created on a thread with a
    message loop (the Qt main thread)."""

    def __init__(self, callback: Callable[[int, int, int, int], None]) -> None:
        self._user_cb = callback

        def _cb(_hook, event, hwnd, id_object, id_child, _thread, _time):
            try:
                self._user_cb(event, h(hwnd), id_object, id_child)
            except Exception:  # exceptions in ctypes callbacks are otherwise lost
                log.exception("WinEvent callback failed")

        self._proc = WINEVENTPROC(_cb)   # keep a reference or it is garbage-collected
        self._hooks: dict[tuple, int] = {}

    def hook(self, ev_min: int, ev_max: int, pid: int = 0) -> None:
        key = (ev_min, ev_max, pid)
        if key in self._hooks:
            return
        hk = _SetWinEventHook(ev_min, ev_max, None, self._proc, pid, 0,
                              WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS)
        if hk:
            self._hooks[key] = hk
        else:
            log.warning("SetWinEventHook(%#x-%#x, pid=%d) failed", ev_min, ev_max, pid)

    def unhook(self, ev_min: int, ev_max: int, pid: int = 0) -> None:
        hk = self._hooks.pop((ev_min, ev_max, pid), None)
        if hk:
            _UnhookWinEvent(hk)

    def pids_hooked(self, ev_min: int, ev_max: int) -> set[int]:
        return {k[2] for k in self._hooks if k[0] == ev_min and k[1] == ev_max and k[2]}

    def unhook_all(self) -> None:
        for hk in self._hooks.values():
            _UnhookWinEvent(hk)
        self._hooks.clear()
