"""Silent CS2 foreground-only auto RGB HUD cycler.

- Sends F11 (VK_F11 + scancode 0x57, held 20ms) ONLY when cs2.exe is the foreground window.
- Toggle on/off anytime with F8 (880Hz on / 440Hz off beep).
- Exit cleanly anytime with Ctrl+Alt+F8.
- Single-instance guarded via Windows Named Mutex.
"""
import argparse
import ctypes
from ctypes import wintypes
import sys
import time

DEFAULT_INTERVAL_MS = 120
KEY_HOLD_SEC = 0.020

VK_F8 = 0x77
VK_F11 = 0x7A
VK_CONTROL = 0x11
VK_MENU = 0x12
SCANCODE_F11 = 0x57

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
ERROR_ALREADY_EXISTS = 183

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("ki", KEYBDINPUT),
        ("mi", MOUSEINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("union", _INPUT_UNION),
    ]


# Explicit 64-bit safe Win32 signatures
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.Beep.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.Beep.restype = wintypes.BOOL


def _is_cs2_foreground() -> bool:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return False
    hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not hproc:
        return False
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
            exe = buf.value.rsplit("\\", 1)[-1].lower()
            return exe == "cs2.exe"
        return False
    finally:
        kernel32.CloseHandle(hproc)


def _tap_f11() -> None:
    down = INPUT(type=INPUT_KEYBOARD)
    down.union.ki = KEYBDINPUT(wVk=VK_F11, wScan=SCANCODE_F11, dwFlags=0, time=0, dwExtraInfo=0)
    user32.SendInput(1, ctypes.byref(down), ctypes.sizeof(INPUT))
    time.sleep(KEY_HOLD_SEC)
    up = INPUT(type=INPUT_KEYBOARD)
    up.union.ki = KEYBDINPUT(wVk=VK_F11, wScan=SCANCODE_F11, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
    user32.SendInput(1, ctypes.byref(up), ctypes.sizeof(INPUT))


def _beep(freq: int, dur_ms: int = 50) -> None:
    try:
        kernel32.Beep(freq, dur_ms)
    except Exception:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--ms", type=int, default=DEFAULT_INTERVAL_MS)
    args, _ = parser.parse_known_args()
    interval_sec = max(0.05, min(2.0, args.ms / 1000.0))

    mutex = kernel32.CreateMutexW(None, False, "Local\\Starlight_CS2_AutoRGB_Mutex")
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        return 0

    enabled = True
    f8_was_down = False
    last_fire = 0.0

    try:
        while True:
            f8_down = bool(user32.GetAsyncKeyState(VK_F8) & 0x8000)
            if f8_down and not f8_was_down:
                ctrl_down = bool(user32.GetAsyncKeyState(VK_CONTROL) & 0x8000)
                alt_down = bool(user32.GetAsyncKeyState(VK_MENU) & 0x8000)
                if ctrl_down and alt_down:
                    _beep(330, 80)
                    return 0
                enabled = not enabled
                _beep(880 if enabled else 440, 50)
            f8_was_down = f8_down

            now = time.monotonic()
            if enabled and (now - last_fire) >= interval_sec:
                if _is_cs2_foreground():
                    _tap_f11()
                    last_fire = time.monotonic()
                else:
                    last_fire = now - interval_sec + 0.25

            time.sleep(0.020)
    finally:
        if mutex:
            kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    sys.exit(main())
