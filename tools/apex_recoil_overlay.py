#!/usr/bin/env python3
"""Apex Legends transparent in-game recoil trajectory guide overlay.

Pure visual reference overlay (click-through topmost window).
- Zero memory reading, zero DLL injection, zero mouse input simulation.
- Displays inverted recoil pull path for 16 Apex weapons.
- Supports both Static Reference mode and passive LMB Dynamic Guide Bead mode.
- Optional passive Windows WinRT OCR auto-detection of bottom-right weapon HUD.
"""
import ctypes
import json
import math
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk

try:
    from PIL import Image, ImageGrab, ImageOps
except Exception:
    Image = None
    ImageGrab = None
    ImageOps = None

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CFG_FILE = BASE_DIR / "apex_recoil_cfg.json"
STATE_FILE = BASE_DIR / "apex_recoil_state.json"
OCR_WORKER_PS1 = pathlib.Path(__file__).resolve().parent / "win_ocr_worker.ps1"

CREATE_NO_WINDOW = 0x08000000
TRANSPARENT_KEY = "#010101"

sys.path.insert(0, str(BASE_DIR))
from hub.apex_patterns import IDS as WEAPON_ORDER, patterns

WEAPONS = patterns.read()

DEFAULT_CFG = {
    "weapon": "havoc",
    "mode": "dynamic",  # "dynamic" | "static"
    "auto_detect": True,
    "visible": True,
    "scale": 1.0,
    "opacity": 0.82,
    "offset_x": 0,
    "offset_y": 0,
    "show_hud_pill": True,
    "ocr_interval_ms": 480,
    # Normalized ROI for Apex bottom-right weapon slot (x1, y1, x2, y2)
    "roi": [0.72, 0.79, 0.99, 0.97],
}


def load_cfg() -> dict:
    cfg = dict(DEFAULT_CFG)
    if CFG_FILE.is_file():
        try:
            raw = json.loads(CFG_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
        except Exception:
            pass
    if cfg.get("weapon") not in WEAPONS:
        cfg["weapon"] = "havoc"
    if cfg.get("mode") not in ("dynamic", "static"):
        cfg["mode"] = "dynamic"
    cfg["scale"] = max(0.35, min(3.0, float(cfg.get("scale", 1.0))))
    cfg["opacity"] = max(0.20, min(1.0, float(cfg.get("opacity", 0.82))))
    cfg["offset_x"] = int(cfg.get("offset_x", 0))
    cfg["offset_y"] = int(cfg.get("offset_y", 0))
    return cfg


def save_cfg(cfg: dict) -> None:
    try:
        CFG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def match_weapon_from_text(text: str) -> str | None:
    if not text:
        return None
    norm = "".join(ch for ch in text.upper() if not ch.isspace())
    alnum = "".join(ch for ch in norm if ch.isalnum() or ord(ch) > 127)
    # Exact alias priority (supports hyphen/dot-stripped OCR variants)
    for wid in WEAPON_ORDER:
        for alias in WEAPONS[wid]["aliases"]:
            a_up = alias.upper()
            a_alnum = "".join(ch for ch in a_up if ch.isalnum() or ord(ch) > 127)
            if a_up in norm or (len(a_alnum) >= 2 and a_alnum in alnum):
                return wid
    return None


class WinOcrClient:
    """Persistent background PowerShell WinRT OCR worker."""

    def __init__(self):
        self._proc = None
        self._lock = threading.Lock()
        self._tmp_img = pathlib.Path(tempfile.gettempdir()) / "starlight_apex_hud_crop.png"
        self.ready = False

    def start(self) -> bool:
        with self._lock:
            if self._proc and self._proc.poll() is None:
                return self.ready
            if not OCR_WORKER_PS1.is_file():
                return False
            try:
                self._proc = subprocess.Popen(
                    [
                        "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File", str(OCR_WORKER_PS1),
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=CREATE_NO_WINDOW,
                )
                line = self._proc.stdout.readline()
                if line:
                    j = json.loads(line)
                    self.ready = bool(j.get("ok") and j.get("ready"))
            except Exception:
                self.ready = False
            return self.ready

    def recognize_roi(self, roi: list[float]) -> tuple[str, str | None]:
        if ImageGrab is None or ImageOps is None or Image is None:
            return "", None
        if not self.ready and not self.start():
            return "", None
        try:
            user32 = ctypes.windll.user32
            sw = user32.GetSystemMetrics(0)
            sh = user32.GetSystemMetrics(1)
            x1 = max(0, min(sw - 2, int(sw * float(roi[0]))))
            y1 = max(0, min(sh - 2, int(sh * float(roi[1]))))
            x2 = max(x1 + 2, min(sw, int(sw * float(roi[2]))))
            y2 = max(y1 + 2, min(sh, int(sh * float(roi[3]))))

            img = ImageGrab.grab(bbox=(x1, y1, x2, y2))
            # Upscale 2x & enhance bright HUD text contrast for accurate zh-CN/EN OCR
            gray = ImageOps.grayscale(img)
            gray = gray.resize((gray.width * 2, gray.height * 2), Image.Resampling.BILINEAR)
            gray = ImageOps.autocontrast(gray, cutoff=2)
            gray.save(str(self._tmp_img), format="PNG")

            with self._lock:
                if not self._proc or self._proc.poll() is not None:
                    self.ready = False
                    return "", None
                self._proc.stdin.write(str(self._tmp_img) + "\n")
                self._proc.stdin.flush()
                resp = self._proc.stdout.readline()
            if not resp:
                return "", None
            j = json.loads(resp)
            txt = (j.get("text") or "").strip()
            return txt, match_weapon_from_text(txt)
        except Exception:
            return "", None

    def close(self) -> None:
        with self._lock:
            if self._proc and self._proc.poll() is None:
                try:
                    self._proc.stdin.write("__QUIT__\n")
                    self._proc.stdin.flush()
                except Exception:
                    pass
                try:
                    self._proc.terminate()
                except Exception:
                    pass
            self._proc = None
            self.ready = False


def run_ocr_once() -> dict:
    """CLI helper (`--test-ocr`) for one-shot HUD recognition check."""
    cfg = load_cfg()
    cli = WinOcrClient()
    try:
        if not cli.start():
            return {"ok": False, "error": "Windows OCR 引擎初始化失败"}
        txt, wid = cli.recognize_roi(cfg.get("roi", DEFAULT_CFG["roi"]))
        return {
            "ok": True,
            "ocr_text": txt,
            "detected_weapon": wid,
            "detected_name": WEAPONS[wid]["name"] if wid else "",
            "roi": cfg.get("roi", DEFAULT_CFG["roi"]),
        }
    finally:
        cli.close()


class ApexRecoilOverlay:
    def __init__(self):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

        self.cfg = load_cfg()
        self._cfg_mtime = CFG_FILE.stat().st_mtime if CFG_FILE.is_file() else 0.0
        self._stop_event = threading.Event()
        self._ocr = WinOcrClient()
        self._last_ocr_text = ""
        self._last_detected_weapon = ""
        self._manual_override_until = 0.0
        self._lmb_down_since = 0.0
        self._lmb_active = False
        self._prev_keys = {}
        self._toast_text = ""
        self._toast_until = 0.0

        self.root = tk.Tk()
        self.root.title("Starlight Apex Recoil Guide")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", TRANSPARENT_KEY)
        self.root.attributes("-alpha", self.cfg["opacity"])
        self.root.configure(bg=TRANSPARENT_KEY)

        self.sw = self.root.winfo_screenwidth()
        self.sh = self.root.winfo_screenheight()
        self.root.geometry(f"{self.sw}x{self.sh}+0+0")

        self.canvas = tk.Canvas(
            self.root,
            width=self.sw,
            height=self.sh,
            bg=TRANSPARENT_KEY,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)
        self.root.update_idletasks()
        self._apply_win32_clickthrough()

        # Start OCR background thread
        self._ocr_thread = threading.Thread(target=self._ocr_loop, daemon=True)
        self._ocr_thread.start()

        self._write_state()
        self._redraw_all()
        self.root.after(16, self._tick_60hz)
        self.root.after(500, self._tick_config_sync)

    def _apply_win32_clickthrough(self) -> None:
        hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
        if not hwnd:
            hwnd = self.root.winfo_id()
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_TOPMOST = 0x00000008
        WS_EX_TOOLWINDOW = 0x00000080
        WS_EX_NOACTIVATE = 0x08000000
        style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style |= WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
        ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)

    def _set_toast(self, msg: str, sec: float = 2.0) -> None:
        self._toast_text = msg
        self._toast_until = time.perf_counter() + sec

    def _write_state(self) -> None:
        try:
            st = {
                "pid": os.getpid(),
                "weapon": self.cfg["weapon"],
                "weapon_name": WEAPONS[self.cfg["weapon"]]["name"],
                "mode": self.cfg["mode"],
                "auto_detect": bool(self.cfg["auto_detect"]),
                "visible": bool(self.cfg["visible"]),
                "scale": self.cfg["scale"],
                "opacity": self.cfg["opacity"],
                "last_ocr_text": self._last_ocr_text[:80],
                "last_detected_weapon": self._last_detected_weapon,
                "ocr_ready": bool(self._ocr.ready),
                "updated_at": int(time.time()),
            }
            STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _ocr_loop(self) -> None:
        while not self._stop_event.is_set():
            interval = max(0.30, float(self.cfg.get("ocr_interval_ms", 480)) / 1000.0)
            if (
                self.cfg.get("visible", True)
                and self.cfg.get("auto_detect", True)
                and not self._lmb_active
                and time.perf_counter() >= self._manual_override_until
            ):
                txt, wid = self._ocr.recognize_roi(self.cfg.get("roi", DEFAULT_CFG["roi"]))
                self._last_ocr_text = txt
                if wid:
                    self._last_detected_weapon = wid
                    if wid != self.cfg["weapon"]:
                        self.cfg["weapon"] = wid
                        save_cfg(self.cfg)
                        self._set_toast(f"自动识枪 → {WEAPONS[wid]['short']}", 1.6)
                self._write_state()
            self._stop_event.wait(interval)

    def _key_edge(self, vk: int) -> bool:
        down = bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
        was = self._prev_keys.get(vk, False)
        self._prev_keys[vk] = down
        return down and not was

    def _poll_hotkeys(self) -> bool:
        changed = False
        user32 = ctypes.windll.user32
        alt_down = bool(user32.GetAsyncKeyState(0x12) & 0x8000)  # VK_MENU

        # F9: toggle visibility
        if self._key_edge(0x78):
            self.cfg["visible"] = not self.cfg["visible"]
            save_cfg(self.cfg)
            self._set_toast("悬浮窗已显示" if self.cfg["visible"] else "悬浮窗已隐藏", 1.5)
            changed = True

        # F10: toggle dynamic / static
        if self._key_edge(0x79):
            self.cfg["mode"] = "static" if self.cfg["mode"] == "dynamic" else "dynamic"
            save_cfg(self.cfg)
            self._set_toast("模式：动态节奏引导" if self.cfg["mode"] == "dynamic" else "模式：静态轨迹参考", 1.8)
            changed = True

        # F11: toggle auto detect
        if self._key_edge(0x7A):
            self.cfg["auto_detect"] = not self.cfg["auto_detect"]
            save_cfg(self.cfg)
            self._set_toast("自动识枪：已开启" if self.cfg["auto_detect"] else "自动识枪：已关闭", 1.8)
            changed = True

        if alt_down:
            for wid, row in WEAPONS.items():
                if self._key_edge(ord(row["hotkey"][-1])):
                    self.cfg["weapon"] = wid
                    self._manual_override_until = time.perf_counter() + 2.5
                    save_cfg(self.cfg)
                    self._set_toast(f"切换枪械：{WEAPONS[wid]['name']}", 1.8)
                    changed = True
            # Alt+Up / Alt+Down -> scale
            if self._key_edge(0x26):
                self.cfg["scale"] = round(min(3.0, self.cfg["scale"] + 0.1), 2)
                save_cfg(self.cfg)
                self._set_toast(f"轨迹缩放：{self.cfg['scale']:.1f}x", 1.4)
                changed = True
            if self._key_edge(0x28):
                self.cfg["scale"] = round(max(0.35, self.cfg["scale"] - 0.1), 2)
                save_cfg(self.cfg)
                self._set_toast(f"轨迹缩放：{self.cfg['scale']:.1f}x", 1.4)
                changed = True

        if changed:
            self._write_state()
        return changed

    def _sample_bead_pos(self, weapon: dict, elapsed: float) -> tuple[float, float, float]:
        pts = weapon["points"]
        spinup = float(weapon.get("spinup", 0.0))
        if elapsed < spinup:
            return pts[0][0], pts[0][1], 0.0
        fire_t = elapsed - spinup
        shots_per_sec = float(weapon["rpm"]) / 60.0
        idx_f = fire_t * shots_per_sec
        max_idx = len(pts) - 1
        if idx_f >= max_idx:
            return pts[-1][0], pts[-1][1], 1.0
        i0 = int(math.floor(idx_f))
        frac = idx_f - i0
        x0, y0 = pts[i0]
        x1, y1 = pts[i0 + 1]
        return x0 + (x1 - x0) * frac, y0 + (y1 - y0) * frac, idx_f / max(1, max_idx)

    def _redraw_all(self) -> None:
        self.canvas.delete("all")
        if not self.cfg.get("visible", True):
            return

        w = WEAPONS[self.cfg["weapon"]]
        scale = float(self.cfg["scale"])
        cx = self.sw / 2.0 + int(self.cfg.get("offset_x", 0))
        cy = self.sh / 2.0 + int(self.cfg.get("offset_y", 0))
        pts = [(cx + dx * scale, cy + dy * scale) for dx, dy in w["points"]]
        accent = w["color"]

        # 1. Draw shadow/outline + glowing pull trajectory line
        flat = [coord for pt in pts for coord in pt]
        if len(flat) >= 4:
            self.canvas.create_line(*flat, fill="#090d16", width=5, smooth=True, capstyle=tk.ROUND)
            self.canvas.create_line(*flat, fill=accent, width=2.4, smooth=True, capstyle=tk.ROUND)

        # 2. Draw subtle turn/step nodes along the pull path
        for i, (px, py) in enumerate(pts):
            if i == 0:
                self.canvas.create_oval(px - 4, py - 4, px + 4, py + 4, fill="#ffffff", outline="#090d16", width=1.5)
            elif i % 3 == 0 or i == len(pts) - 1:
                r = 3.2 if i == len(pts) - 1 else 2.2
                self.canvas.create_oval(px - r, py - r, px + r, py + r, fill="#fde047" if i == len(pts) - 1 else accent, outline="#090d16", width=1)

        # 3. Dynamic guide bead when LMB is held
        if self.cfg["mode"] == "dynamic":
            if self._lmb_active:
                elapsed = max(0.0, time.perf_counter() - self._lmb_down_since)
                bx, by, progress = self._sample_bead_pos(w, elapsed)
                gx = cx + bx * scale
                gy = cy + by * scale
                # Progress highlight ring + bright target bead
                self.canvas.create_oval(gx - 11, gy - 11, gx + 11, gy + 11, outline="#fde047", width=2)
                self.canvas.create_oval(gx - 5.5, gy - 5.5, gx + 5.5, gy + 5.5, fill="#ff3b6b", outline="#ffffff", width=1.5)
                # Spin-up indicator for Havoc / Devotion
                if elapsed < float(w.get("spinup", 0.0)):
                    self.canvas.create_text(
                        cx, cy - 22, text="蓄力中...", fill="#fde047",
                        font=("Microsoft YaHei UI", 10, "bold")
                    )

        # 4. Compact top-center HUD pill
        if self.cfg.get("show_hud_pill", True):
            mode_txt = "动态引导" if self.cfg["mode"] == "dynamic" else "静态参考"
            auto_txt = "自动识枪:开" if self.cfg["auto_detect"] else "自动识枪:关"
            pill_text = f"✦ {w['name']}  |  {mode_txt}  |  {auto_txt}  |  缩放 {scale:.1f}x  |  F9显隐 F10动静 F11识枪"
            px = self.sw / 2.0
            py = 26
            self.canvas.create_rectangle(px - 315, py - 14, px + 315, py + 14, fill="#101526", outline=accent, width=1.2)
            self.canvas.create_text(px, py, text=pill_text, fill="#f8fafc", font=("Microsoft YaHei UI", 9, "bold"))

        # 5. Ephemeral toast banner
        if self._toast_text and time.perf_counter() < self._toast_until:
            tx = self.sw / 2.0
            ty = 56
            self.canvas.create_rectangle(tx - 160, ty - 13, tx + 160, ty + 13, fill="#1c1638", outline="#fde047", width=1.2)
            self.canvas.create_text(tx, ty, text=self._toast_text, fill="#fde047", font=("Microsoft YaHei UI", 9, "bold"))

    def _tick_60hz(self) -> None:
        if self._stop_event.is_set():
            return
        changed = self._poll_hotkeys()
        lmb_now = bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)
        if self.cfg["mode"] == "dynamic":
            if lmb_now and not self._lmb_active:
                self._lmb_active = True
                self._lmb_down_since = time.perf_counter()
                changed = True
            elif not lmb_now and self._lmb_active:
                self._lmb_active = False
                changed = True
            elif lmb_now and self._lmb_active:
                changed = True
        else:
            self._lmb_active = False

        if self._toast_text and time.perf_counter() >= self._toast_until:
            self._toast_text = ""
            changed = True

        if changed:
            self._redraw_all()
        self.root.after(16, self._tick_60hz)

    def _tick_config_sync(self) -> None:
        global WEAPONS
        if self._stop_event.is_set():
            return
        try:
            data = patterns.read()
            if data is not WEAPONS:
                WEAPONS = data
                self._redraw_all()
                self._write_state()
            if CFG_FILE.is_file():
                mt = CFG_FILE.stat().st_mtime
                if mt != self._cfg_mtime:
                    self._cfg_mtime = mt
                    self.cfg = load_cfg()
                    self.root.attributes("-alpha", self.cfg["opacity"])
                    self._redraw_all()
                    self._write_state()
        except Exception:
            pass
        self.root.after(500, self._tick_config_sync)

    def run(self) -> None:
        try:
            self.root.mainloop()
        finally:
            self._stop_event.set()
            self._ocr.close()
            try:
                if STATE_FILE.is_file():
                    STATE_FILE.unlink()
            except Exception:
                pass


def main():
    if not WEAPONS:
        raise SystemExit(patterns.error)
    if "--test-ocr" in sys.argv:
        res = run_ocr_once()
        sys.stdout.write(json.dumps(res, ensure_ascii=False) + "\n")
        return
    if "--selftest" in sys.argv:
        # Quick non-blocking verification: config + weapon matching + OCR engine init
        assert match_weapon_from_text("VK-47 平行步枪") == "flatline"
        assert match_weapon_from_text("R-301 卡宾枪") == "r301"
        assert match_weapon_from_text("哈沃克步枪") == "havoc"
        assert match_weapon_from_text("复仇女神") == "nemesis"
        cli = WinOcrClient()
        ok = cli.start()
        cli.close()
        print(json.dumps({"ok": True, "weapons": len(WEAPONS), "ocr_ready": ok}, ensure_ascii=False))
        return

    app = ApexRecoilOverlay()
    app.run()


if __name__ == "__main__":
    main()
