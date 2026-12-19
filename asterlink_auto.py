#!/usr/bin/env python3
"""AsterLink (文析助手) verified full-auto helper (zero calibration needed)."""
import ctypes
import subprocess
import time
from ctypes import wintypes
from pathlib import Path
from hub.automation import normalize_link as _normalize_pan_link

from hub.config import ASTERLINK_EXE
ASTERLINK_PROC_NAME = "asterlink.exe"
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
try:
    user32.SetProcessDPIAware()
except Exception:
    pass


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class RECT(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG), ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
KEYEVENTF_KEYUP = 0x0002
VK_CONTROL = 0x11
VK_RETURN = 0x0D
VK_BACK = 0x08
VK_A = 0x41
VK_V = 0x56
SW_RESTORE = 9

# Verified relative coordinates for AsterLink (1100x780 & proportional scaling)
DEFAULT_COORDS = {
    "back_btn": (0.032, 0.075),      # Subpage top-left back arrow
    "parse_tab": (0.034, 0.195),     # Left sidebar "解析" tab
    "clip_parse": (0.322, 0.158),    # Clipboard auto-detect banner "立即解析"
    "multi_select": (0.942, 0.197),  # Result page top-right "多选"
    "select_all": (0.381, 0.260),    # Multi-select bar "全选"
    "download_btn": (0.570, 0.260),  # Multi-select bar "下载"
    "confirm_dl": (0.816, 0.576),    # Baidu risk popup "继续下载"
}


def get_window_process_name(hwnd: int) -> str:
    if not hwnd:
        return ""
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return Path(buf.value).name.lower()
        return ""
    finally:
        kernel32.CloseHandle(handle)


def is_asterlink_hwnd(hwnd: int) -> bool:
    if not hwnd or not user32.IsWindow(hwnd):
        return False
    return get_window_process_name(hwnd) == ASTERLINK_PROC_NAME


def is_foreground_asterlink(hwnd: int) -> bool:
    return bool(hwnd) and user32.GetForegroundWindow() == hwnd and is_asterlink_hwnd(hwnd)


def find_asterlink_hwnd():
    hwnd = user32.FindWindowW(None, "文析助手")
    if hwnd and is_asterlink_hwnd(hwnd):
        return hwnd
    found = []
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(h, lp):
        if user32.IsWindowVisible(h) and is_asterlink_hwnd(h):
            n = user32.GetWindowTextLengthW(h)
            if n > 0:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(h, buf, n + 1)
                if "文析" in buf.value or "asterlink" in buf.value.lower():
                    found.append(h)
                    return False
        return True

    user32.EnumWindows(EnumWindowsProc(cb), 0)
    return found[0] if found else 0


def ensure_asterlink_window(wait_sec: float = 4.0):
    hwnd = find_asterlink_hwnd()
    if not hwnd and ASTERLINK_EXE.exists():
        subprocess.Popen([str(ASTERLINK_EXE)], cwd=str(ASTERLINK_EXE.parent))
        deadline = time.time() + wait_sec
        while time.time() < deadline:
            time.sleep(0.35)
            hwnd = find_asterlink_hwnd()
            if hwnd:
                break
    if not hwnd:
        return 0, None
    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.25)
    if not is_foreground_asterlink(hwnd):
        return 0, None
    rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return hwnd, rect


def capture_point_relative(delay_sec: float = 3.0):
    hwnd, rect = ensure_asterlink_window(wait_sec=2.0)
    if not hwnd or not rect:
        return {"ok": False, "error": "未检测到文析助手窗口，请先打开文析助手"}
    time.sleep(delay_sec)
    if not is_asterlink_hwnd(hwnd):
        return {"ok": False, "error": "文析助手窗口已关闭或进程不匹配"}
    rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    w = max(1, rect.right - rect.left)
    h = max(1, rect.bottom - rect.top)
    rx = round((pt.x - rect.left) / w, 4)
    ry = round((pt.y - rect.top) / h, 4)
    if rx < 0 or rx > 1 or ry < 0 or ry > 1:
        return {"ok": False, "error": "倒计时结束时鼠标不在文析助手窗口内，请重试"}
    return {"ok": True, "rx": rx, "ry": ry, "abs": [pt.x, pt.y]}


def click_rel(rect: RECT, rx: float, ry: float, hwnd: int = 0):
    if hwnd and not is_foreground_asterlink(hwnd):
        raise RuntimeError("检测到前台窗口已切换，已中止自动点击以避免误点")
    x = int(rect.left + (rect.right - rect.left) * rx)
    y = int(rect.top + (rect.bottom - rect.top) * ry)
    user32.SetCursorPos(x, y)
    time.sleep(0.08)
    if hwnd and not is_foreground_asterlink(hwnd):
        raise RuntimeError("检测到前台窗口已切换，已中止自动点击以避免误点")
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.05)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    time.sleep(0.18)


def send_combo(vk1, vk2):
    user32.keybd_event(vk1, 0, 0, 0)
    time.sleep(0.04)
    user32.keybd_event(vk2, 0, 0, 0)
    time.sleep(0.04)
    user32.keybd_event(vk2, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.04)
    user32.keybd_event(vk1, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.12)


def send_key(vk):
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.04)
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.12)


def copy_clipboard(text: str):
    p = subprocess.Popen(["clip"], stdin=subprocess.PIPE)
    p.communicate(input=text.encode("utf-16le"))
    if p.returncode:
        raise RuntimeError("无法写入剪贴板")


def dispatch_link_to_asterlink(link: str, cal: dict = None, parse_wait: float = 5.5):
    """Full-auto flow: navigate to Parse tab -> trigger clipboard banner -> Select All -> Download -> Confirm."""
    hwnd, rect = ensure_asterlink_window()
    if not hwnd or not rect:
        return {"ok": False, "error": "未找到或无法激活文析助手窗口（需进程为 asterlink.exe 且位于前台）"}

    coords = dict(DEFAULT_COORDS)
    if isinstance(cal, dict):
        for k, v in cal.items():
            if isinstance(v, dict):
                v = (v.get("rx"), v.get("ry"))
            if isinstance(v, (list, tuple)) and len(v) == 2 and all(
                    isinstance(x, (float, int)) and 0 <= x <= 1 for x in v):
                coords[k] = (float(v[0]), float(v[1]))

    clean_link = _normalize_pan_link(link)

    try:
        # 1. Return to main "解析" tab in case currently inside a subpage or Transfer tab
        click_rel(rect, *coords["back_btn"], hwnd=hwnd)
        time.sleep(0.45)
        click_rel(rect, *coords["parse_tab"], hwnd=hwnd)
        time.sleep(0.45)

        # 2. Refresh clipboard with target link so AsterLink's clipboard monitor banner pops up
        copy_clipboard(" ")
        time.sleep(0.12)
        copy_clipboard(clean_link)
        # Re-activate window to ensure clipboard-detect banner triggers immediately
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.75)
        if not is_foreground_asterlink(hwnd):
            return {"ok": False, "error": "检测到前台窗口已切换，已中止自动点击以避免误点"}

        # 3. Click "立即解析" on clipboard banner
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        click_rel(rect, *coords["clip_parse"], hwnd=hwnd)
        time.sleep(max(3.5, float(parse_wait)))

        # 4. In parsed file list: click "多选" -> "全选" -> "下载" -> "继续下载"
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        click_rel(rect, *coords["multi_select"], hwnd=hwnd)
        time.sleep(0.45)
        click_rel(rect, *coords["select_all"], hwnd=hwnd)
        time.sleep(0.35)
        click_rel(rect, *coords["download_btn"], hwnd=hwnd)
        time.sleep(0.9)
        click_rel(rect, *coords["confirm_dl"], hwnd=hwnd)
        time.sleep(0.5)
    except RuntimeError as exc:
        return {"ok": False, "error": str(exc)}

    return {"ok": True, "state": "sent", "msg": "已执行文析派发操作，等待下载文件出现"}
