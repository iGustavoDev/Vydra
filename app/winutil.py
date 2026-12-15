"""Utilidades do Windows: área de transferência, abrir pasta, notificação, piscar na barra de tarefas."""
import ctypes
import logging
import os
import subprocess
from ctypes import wintypes
from pathlib import Path

log = logging.getLogger(__name__)
CREATE_NO_WINDOW = 0x08000000

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32.OpenClipboard.argtypes = [wintypes.HWND]
_user32.GetClipboardData.restype = wintypes.HANDLE
_user32.GetClipboardData.argtypes = [wintypes.UINT]
_kernel32.GlobalLock.restype = wintypes.LPVOID
_kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
_kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
CF_UNICODETEXT = 13


def read_clipboard() -> str:
    if not _user32.OpenClipboard(None):
        return ""
    try:
        handle = _user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        ptr = _kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr)[:4000]
        finally:
            _kernel32.GlobalUnlock(handle)
    finally:
        _user32.CloseClipboard()


def open_path(path: str):
    if path and os.path.exists(path):
        os.startfile(path)  # noqa: S606


def reveal(path: str):
    p = Path(path)
    if p.is_file():
        subprocess.Popen(["explorer", "/select,", str(p)])
    elif p.is_dir():
        os.startfile(str(p))  # noqa: S606
    elif p.parent.is_dir():
        os.startfile(str(p.parent))  # noqa: S606


class FLASHWINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("dwFlags", wintypes.DWORD),
                ("uCount", wintypes.UINT), ("dwTimeout", wintypes.DWORD)]


def flash_window(title: str):
    try:
        hwnd = _user32.FindWindowW(None, title)
        if hwnd and _user32.GetForegroundWindow() != hwnd:
            info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0x3 | 0xC, 3, 0)  # FLASHW_ALL | FLASHW_TIMERNOFG
            _user32.FlashWindowEx(ctypes.byref(info))
    except Exception:
        log.debug("flash falhou", exc_info=True)


def _ps_escape(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "''"))


def toast(title: str, message: str):
    """Notificação nativa do Windows via WinRT (PowerShell), sem dependências extras."""
    script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null;"
        "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
        f"$x.LoadXml('<toast><visual><binding template=\"ToastGeneric\"><text>{_ps_escape(title)}</text>"
        f"<text>{_ps_escape(message)}</text></binding></visual></toast>');"
        "$t = [Windows.UI.Notifications.ToastNotification]::new($x);"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
        "'{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe').Show($t)"
    )
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                         creationflags=CREATE_NO_WINDOW)
    except Exception:
        log.debug("toast falhou", exc_info=True)
