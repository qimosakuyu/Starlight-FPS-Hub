"""Windows display resolution switcher & unified Apex/CS2 auto-sync manager (stdlib ctypes only)."""
import ctypes
import os
import re
import threading
import time
from pathlib import Path

ENUM_CURRENT_SETTINGS = -1
CDS_TEST = 0x00000002
DISP_CHANGE_SUCCESSFUL = 0
DM_PELSWIDTH = 0x00080000
DM_PELSHEIGHT = 0x00100000
DM_DISPLAYFREQUENCY = 0x00400000
FALLBACK_NATIVE_MODE = {"width": 1920, "height": 1080, "hz": 280}


class _DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", ctypes.c_wchar * 32),
        ("dmSpecVersion", ctypes.c_uint16),
        ("dmDriverVersion", ctypes.c_uint16),
        ("dmSize", ctypes.c_uint16),
        ("dmDriverExtra", ctypes.c_uint16),
        ("dmFields", ctypes.c_uint32),
        ("dmPositionX", ctypes.c_int32),
        ("dmPositionY", ctypes.c_int32),
        ("dmDisplayOrientation", ctypes.c_uint32),
        ("dmDisplayFixedOutput", ctypes.c_uint32),
        ("dmColor", ctypes.c_int16),
        ("dmDuplex", ctypes.c_int16),
        ("dmYResolution", ctypes.c_int16),
        ("dmTTOption", ctypes.c_int16),
        ("dmCollate", ctypes.c_int16),
        ("dmFormName", ctypes.c_wchar * 32),
        ("dmLogPixels", ctypes.c_uint16),
        ("dmBitsPerPel", ctypes.c_uint32),
        ("dmPelsWidth", ctypes.c_uint32),
        ("dmPelsHeight", ctypes.c_uint32),
        ("dmDisplayFlags", ctypes.c_uint32),
        ("dmDisplayFrequency", ctypes.c_uint32),
        ("dmICMMethod", ctypes.c_uint32),
        ("dmICMIntent", ctypes.c_uint32),
        ("dmMediaType", ctypes.c_uint32),
        ("dmDitherType", ctypes.c_uint32),
        ("dmReserved1", ctypes.c_uint32),
        ("dmReserved2", ctypes.c_uint32),
        ("dmPanningWidth", ctypes.c_uint32),
        ("dmPanningHeight", ctypes.c_uint32),
    ]


def get_current_display_mode() -> dict:
    user32 = ctypes.windll.user32
    dm = _DEVMODEW()
    dm.dmSize = ctypes.sizeof(_DEVMODEW)
    if not user32.EnumDisplaySettingsW(None, ENUM_CURRENT_SETTINGS, ctypes.byref(dm)):
        return {"width": 0, "height": 0, "hz": 0}
    return {
        "width": int(dm.dmPelsWidth),
        "height": int(dm.dmPelsHeight),
        "hz": int(dm.dmDisplayFrequency),
    }


def find_best_hz(width: int, height: int, prefer_hz: int = 0) -> int:
    """Return highest supported refresh rate for (width, height), preferring prefer_hz if available."""
    user32 = ctypes.windll.user32
    hz_list = []
    i = 0
    while True:
        dm = _DEVMODEW()
        dm.dmSize = ctypes.sizeof(_DEVMODEW)
        if not user32.EnumDisplaySettingsW(None, i, ctypes.byref(dm)):
            break
        if int(dm.dmPelsWidth) == int(width) and int(dm.dmPelsHeight) == int(height):
            hz_list.append(int(dm.dmDisplayFrequency))
        i += 1
    if not hz_list:
        return 0
    if prefer_hz and prefer_hz in hz_list:
        return int(prefer_hz)
    return max(hz_list)


def apply_display_mode(width: int, height: int, hz: int = 0) -> dict:
    """Temporarily change primary display mode (flags=0, never writes registry)."""
    w, h = int(width), int(height)
    best_hz = int(hz) if hz else find_best_hz(w, h)
    if best_hz <= 0:
        return {
            "ok": False,
            "error": f"显示器驱动未提供 {w}x{h} 分辨率，请先在 NVIDIA 控制面板添加自定义分辨率",
        }
    user32 = ctypes.windll.user32
    dm = _DEVMODEW()
    dm.dmSize = ctypes.sizeof(_DEVMODEW)
    if not user32.EnumDisplaySettingsW(None, ENUM_CURRENT_SETTINGS, ctypes.byref(dm)):
        return {"ok": False, "error": "无法读取当前显示模式"}
    dm.dmPelsWidth = w
    dm.dmPelsHeight = h
    dm.dmDisplayFrequency = best_hz
    dm.dmFields = DM_PELSWIDTH | DM_PELSHEIGHT | DM_DISPLAYFREQUENCY

    test_rc = user32.ChangeDisplaySettingsW(ctypes.byref(dm), CDS_TEST)
    if test_rc != DISP_CHANGE_SUCCESSFUL:
        return {"ok": False, "error": f"系统拒绝切换到 {w}x{h}@{best_hz}Hz (code={test_rc})"}
    apply_rc = user32.ChangeDisplaySettingsW(ctypes.byref(dm), 0)
    if apply_rc != DISP_CHANGE_SUCCESSFUL:
        return {"ok": False, "error": f"切换显示模式失败 (code={apply_rc})"}
    return {"ok": True, "width": w, "height": h, "hz": best_hz}


def _parse_cs2_video_res(path: Path) -> tuple[int, int]:
    if not path.is_file():
        return 0, 0
    txt = path.read_text(encoding="utf-8", errors="replace")
    mw = re.search(r'"setting\.defaultres"\s+"(\d+)"', txt)
    mh = re.search(r'"setting\.defaultresheight"\s+"(\d+)"', txt)
    if mw and mh:
        return int(mw.group(1)), int(mh.group(1))
    return 0, 0


class ApexResSyncManager:
    """Unified single-owner desktop resolution manager for Apex Legends & CS2."""

    APEX_EXES = ("r5apex_dx12.exe", "r5apex.exe")
    CS2_EXES = ("cs2.exe",)

    def __init__(self, svc_mod, app_logger=None):
        self.svc = svc_mod
        self.app_logger = app_logger
        self._lock = threading.Lock()
        self.native_mode: dict | None = None
        self.switched = False
        self.active_owner: str | None = None  # "apex" | "cs2" | None
        self.target_mode: dict | None = None
        self.manual_session = False
        self.launch_grace_until = 0.0
        self.absent_ticks = 0
        self.last_msg = "待机中"

    def _is_game_running(self, game: str) -> bool:
        exes = self.APEX_EXES if game == "apex" else self.CS2_EXES
        for exe in exes:
            try:
                if self.svc._is_process_running(exe):
                    return True
            except Exception:
                pass
        return False

    def _is_apex_running(self) -> bool:
        return self._is_game_running("apex")

    def _get_apex_target_res(self) -> tuple[int, int]:
        ap = self.svc.get_apex_status()
        v = ap.get("video") or {}
        try:
            w = int(v.get("defaultres") or 0)
            h = int(v.get("defaultresheight") or 0)
            return w, h
        except Exception:
            return 0, 0

    def _get_cs2_target_res(self) -> tuple[int, int, str]:
        cfg = self.svc.load_hub_cfg()
        override = str(cfg.get("cs2_res_override") or "").strip().lower()
        m = re.match(r"^(\d{3,4})x(\d{3,4})$", override)
        if m:
            return int(m.group(1)), int(m.group(2)), f"手动指定({override})"
        req_acc = str(cfg.get("cs2_res_account") or "").strip() or None
        from . import cs2 as cs2_mod
        found = cs2_mod._find_cs2_cloud_account_dir(req_acc)
        if not found:
            return 0, 0, "未找到 CS2 Steam 账号目录"
        acc_id, u730 = found
        w, h = _parse_cs2_video_res(u730 / "local" / "cfg" / "cs2_video.txt")
        if w > 0 and h > 0:
            return w, h, f"账号 {acc_id} cs2_video.txt"
        return 0, 0, f"账号 {acc_id} 未读取到 cs2_video.txt 分辨率"

    def is_enabled(self, game: str = "apex") -> bool:
        cfg = self.svc.load_hub_cfg()
        key = "apex_auto_res_sync" if game == "apex" else "cs2_auto_res_sync"
        return bool(cfg.get(key, False))

    def get_status(self, game: str = "apex") -> dict:
        cur = get_current_display_mode()
        source_label = "videoconfig.txt"
        accounts = []
        override = ""
        selected_acc = ""
        if game == "apex":
            tw, th = self._get_apex_target_res()
        else:
            tw, th, source_label = self._get_cs2_target_res()
            cfg = self.svc.load_hub_cfg()
            override = str(cfg.get("cs2_res_override") or "")
            selected_acc = str(cfg.get("cs2_res_account") or "")
            from . import cs2 as cs2_mod
            accounts = [a[0] for a in cs2_mod.list_cs2_steam_accounts()]

        prefer_hz = (self.native_mode or cur).get("hz", 0)
        best_hz = find_best_hz(tw, th, prefer_hz=prefer_hz) if (tw > 0 and th > 0) else 0
        with self._lock:
            native = dict(self.native_mode) if self.native_mode else dict(cur)
            switched = self.switched
            owner = self.active_owner
            last_msg = self.last_msg
        res = {
            "ok": True,
            "game": game,
            "enabled": self.is_enabled(game),
            "current": cur,
            "native": native,
            "target": {"width": tw, "height": th, "best_hz": best_hz, "supported": best_hz > 0, "source": source_label},
            "switched": switched and (owner == game or owner is None),
            "active_owner": owner,
            "apex_running": self._is_game_running("apex"),
            "cs2_running": self._is_game_running("cs2"),
            "last_msg": last_msg,
        }
        if game == "cs2":
            res["accounts"] = accounts
            res["selected_account"] = selected_acc or (accounts[0] if accounts else "")
            res["override"] = override
        return res

    def set_enabled(self, enabled: bool, game: str = "apex") -> dict:
        key = "apex_auto_res_sync" if game == "apex" else "cs2_auto_res_sync"
        def _mut(cfg):
            cfg[key] = bool(enabled)
        self.svc.update_config(_mut)
        restored_note = ""
        if not enabled:
            with self._lock:
                should_restore = self.switched and self.active_owner == game
            if should_restore:
                r = self.restore_native()
                if r.get("restored"):
                    restored_note = "，并已恢复原生桌面"
        gname = "Apex" if game == "apex" else "CS2"
        with self._lock:
            self.last_msg = (f"已开启 {gname} 启动自动切拉伸" if enabled else f"已关闭 {gname} 自动切拉伸") + restored_note
        st = self.get_status(game)
        st["msg"] = self.last_msg
        return st

    def set_cs2_config(self, account: str = "", override: str = "") -> dict:
        ov = str(override or "").strip().lower()
        if ov and not re.match(r"^\d{3,4}x\d{3,4}$", ov):
            return {"ok": False, "error": "自定义分辨率格式应为 宽x高（例如 1440x1080 或留空自动读取）"}
        def _mut(cfg):
            cfg["cs2_res_account"] = str(account or "").strip()
            cfg["cs2_res_override"] = ov
        self.svc.update_config(_mut)
        st = self.get_status("cs2")
        st["msg"] = "已更新 CS2 自动拉伸目标配置"
        return st

    def switch_to_game_res(self, game: str = "apex", mark_manual: bool = False) -> dict:
        with self._lock:
            if self.switched and self.active_owner and self.active_owner != game:
                return {"ok": False, "error": f"当前桌面正由 {self.active_owner.upper()} 占用，已跳过冲突切换"}
        if game == "apex":
            tw, th = self._get_apex_target_res()
            err_empty = "未能从 videoconfig.txt 读取有效的 Apex 分辨率"
        else:
            tw, th, src_lbl = self._get_cs2_target_res()
            err_empty = f"未识别到有效 CS2 目标分辨率（{src_lbl}）"
        if tw <= 0 or th <= 0:
            return {"ok": False, "error": err_empty}

        with self._lock:
            cur = get_current_display_mode()
            if not self.switched and cur.get("width", 0) > 0:
                self.native_mode = dict(cur)
            native = dict(self.native_mode or cur)
            if cur.get("width") == tw and cur.get("height") == th:
                self.target_mode = {"width": tw, "height": th, "hz": cur.get("hz", 0)}
                self.last_msg = f"桌面已是 {tw}x{th}@{cur.get('hz', 0)}Hz，无需重复切换"
                return {"ok": True, "already": True, "msg": self.last_msg}

            best_hz = find_best_hz(tw, th, prefer_hz=native.get("hz", 0))
            res = apply_display_mode(tw, th, best_hz)
            if not res.get("ok"):
                self.last_msg = res.get("error", "切换分辨率失败")
                return res
            self.switched = True
            self.active_owner = game
            self.target_mode = {"width": tw, "height": th, "hz": res["hz"]}
            if mark_manual:
                self.manual_session = True
                self.launch_grace_until = time.time() + 45.0
            self.absent_ticks = 0
            gname = "Apex" if game == "apex" else "CS2"
            self.last_msg = f"已为 {gname} 切至 {tw}x{th}@{res['hz']}Hz（退出后自动恢复 {native['width']}x{native['height']}@{native['hz']}Hz）"
            return {"ok": True, "switched": True, "mode": self.target_mode, "msg": self.last_msg}

    def switch_to_apex_res(self, mark_manual: bool = False) -> dict:
        return self.switch_to_game_res("apex", mark_manual=mark_manual)

    def restore_native(self, allow_fallback: bool = False) -> dict:
        with self._lock:
            native = dict(self.native_mode) if self.native_mode else (dict(FALLBACK_NATIVE_MODE) if allow_fallback else None)
            was_switched = self.switched
            if not native or not native.get("width"):
                return {"ok": True, "restored": False, "msg": "当前已是原生桌面，无需恢复"}
            cur = get_current_display_mode()
            if cur.get("width") == native["width"] and cur.get("height") == native["height"] and cur.get("hz") == native["hz"]:
                self.switched = False
                self.active_owner = None
                self.manual_session = False
                self.last_msg = f"当前已是原生桌面 {native['width']}x{native['height']}@{native['hz']}Hz"
                return {"ok": True, "restored": False, "msg": self.last_msg}
            res = apply_display_mode(native["width"], native["height"], native["hz"])
            if not res.get("ok"):
                return res
            self.switched = False
            self.active_owner = None
            self.manual_session = False
            self.absent_ticks = 0
            self.last_msg = f"已恢复原生桌面 {native['width']}x{native['height']}@{native['hz']}Hz"
            return {"ok": True, "restored": was_switched or True, "msg": self.last_msg}

    def launch_game_with_res(self, game: str = "apex") -> dict:
        sw = self.switch_to_game_res(game, mark_manual=True)
        if not sw.get("ok"):
            return sw
        appid = "1172470" if game == "apex" else "730"
        gname = "Apex Legends" if game == "apex" else "CS2"
        try:
            os.startfile(f"steam://rungameid/{appid}")
        except Exception as e:
            self.restore_native()
            return {"ok": False, "error": f"拉起 Steam {gname} 失败，已恢复原生桌面：{e}"}
        return {"ok": True, "msg": f"{sw.get('msg', '')}，正在启动 {gname}..."}

    def launch_apex_with_res(self) -> dict:
        return self.launch_game_with_res("apex")

    def poll_once(self) -> None:
        apex_on = self.is_enabled("apex")
        cs2_on = self.is_enabled("cs2")
        with self._lock:
            switched = self.switched
            owner = self.active_owner
            manual = self.manual_session
            grace = self.launch_grace_until
        if not apex_on and not cs2_on and not switched and not manual:
            return

        if switched and owner:
            if self._is_game_running(owner):
                with self._lock:
                    self.absent_ticks = 0
                return
            if manual and time.time() < grace:
                return
            with self._lock:
                self.absent_ticks += 1
                should_restore = self.absent_ticks >= 2
            if should_restore:
                self.restore_native()
            return

        # Not currently switched: check enabled games (Apex first, then CS2)
        if apex_on and self._is_game_running("apex"):
            self.switch_to_game_res("apex", mark_manual=False)
        elif cs2_on and self._is_game_running("cs2"):
            self.switch_to_game_res("cs2", mark_manual=False)

    def watch_loop(self, stop_event: threading.Event) -> None:
        while not stop_event.is_set():
            try:
                self.poll_once()
            except Exception as exc:
                if self.app_logger is not None:
                    self.app_logger.log_exception("bg-res", "BG", "res_sync", exc)
            stop_event.wait(2.5)

    def shutdown_restore(self) -> None:
        with self._lock:
            need = self.switched
        if need:
            try:
                self.restore_native()
            except Exception:
                pass
