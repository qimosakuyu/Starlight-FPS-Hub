"""Backend manager for Apex Legends transparent recoil trajectory overlay."""
import json
import os
import pathlib
import subprocess
import sys
import time

from . import config as _cfg
from .apex_patterns import IDS, patterns

CREATE_NO_WINDOW = 0x08000000


def _overlay_script() -> pathlib.Path:
    return _cfg.BASE_DIR / "tools" / "apex_recoil_overlay.py"


def _cfg_file() -> pathlib.Path:
    return _cfg.BASE_DIR / "apex_recoil_cfg.json"


def _state_file() -> pathlib.Path:
    return _cfg.BASE_DIR / "apex_recoil_state.json"


DEFAULT_CFG = {
    "weapon": "havoc",
    "mode": "dynamic",
    "auto_detect": True,
    "visible": True,
    "scale": 1.0,
    "opacity": 0.82,
    "offset_x": 0,
    "offset_y": 0,
    "show_hud_pill": True,
    "ocr_interval_ms": 480,
    "roi": [0.72, 0.79, 0.99, 0.97],
}


def load_recoil_cfg() -> dict:
    cfg = dict(DEFAULT_CFG)
    cf = _cfg_file()
    if cf.is_file():
        try:
            raw = json.loads(cf.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                cfg.update(raw)
        except Exception:
            pass
    return _normalize_cfg(cfg)


def _normalize_cfg(cfg: dict) -> dict:
    if cfg.get("weapon") not in IDS:
        cfg["weapon"] = "havoc"
    if cfg.get("mode") not in ("dynamic", "static"):
        cfg["mode"] = "dynamic"
    cfg["scale"] = round(max(0.35, min(3.0, float(cfg.get("scale", 1.0)))), 2)
    cfg["opacity"] = round(max(0.20, min(1.0, float(cfg.get("opacity", 0.82)))), 2)
    cfg["offset_x"] = max(-400, min(400, int(cfg.get("offset_x", 0))))
    cfg["offset_y"] = max(-400, min(400, int(cfg.get("offset_y", 0))))
    cfg["auto_detect"] = bool(cfg.get("auto_detect", True))
    cfg["visible"] = bool(cfg.get("visible", True))
    cfg["show_hud_pill"] = bool(cfg.get("show_hud_pill", True))
    return cfg


def save_recoil_config(updates: dict) -> dict:
    cfg = load_recoil_cfg()
    if isinstance(updates, dict):
        for k in ("weapon", "mode", "auto_detect", "visible", "scale", "opacity", "offset_x", "offset_y", "show_hud_pill", "ocr_interval_ms", "roi"):
            if k in updates and updates[k] is not None:
                cfg[k] = updates[k]
    _normalize_cfg(cfg)
    _cfg_file().write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "cfg": cfg, "msg": "压枪轨迹悬浮窗配置已生效"}


def _find_overlay_pids() -> list[int]:
    try:
        r = subprocess.run(
            [
                "powershell", "-NoProfile", "-Command",
                "Get-CimInstance Win32_Process | Where-Object { ($_.Name -like 'python*') -and ($_.CommandLine -like '*apex_recoil_overlay.py*') } | Select-Object -ExpandProperty ProcessId",
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=6, creationflags=CREATE_NO_WINDOW,
        )
        pids = []
        for line in (r.stdout or "").splitlines():
            s = line.strip()
            if s.isdigit():
                pids.append(int(s))
        return pids
    except Exception:
        return []


def _read_live_state() -> dict:
    sf = _state_file()
    if not sf.is_file():
        return {}
    try:
        data = json.loads(sf.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_recoil_status() -> dict:
    pids = _find_overlay_pids()
    cfg = load_recoil_cfg()
    live = _read_live_state() if pids else {}
    return {
        "ok": True,
        "running": bool(pids),
        "pids": pids,
        "cfg": cfg,
        "live": live,
        "weapons": [dict(id=key, **{k: row[k] for k in ("name", "short", "hotkey", "rpm", "color", "points")})
                    for key, row in patterns.read().items()],
        "patterns_error": patterns.error,
    }


def _overlay_python(name: str) -> str:
    local = pathlib.Path(os.getenv("LOCALAPPDATA") or pathlib.Path.home() / "AppData" / "Local")
    for exe in (local / "Programs" / "Python" / "Python312" / name, pathlib.Path(sys.executable).with_name(name)):
        if exe.is_file():
            return str(exe)
    return sys.executable


def toggle_recoil_overlay(action: str = "toggle") -> dict:
    pids = _find_overlay_pids()
    act = (action or "toggle").lower().strip()
    if act == "toggle":
        act = "stop" if pids else "start"

    if act == "stop":
        for pid in pids:
            try:
                subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, timeout=5, creationflags=CREATE_NO_WINDOW)
            except Exception:
                pass
        sf = _state_file()
        if sf.is_file():
            try:
                sf.unlink()
            except Exception:
                pass
        return {"ok": True, "running": False, "msg": "已关闭 Apex 压枪轨迹悬浮窗"}

    # Start
    if pids:
        return {"ok": True, "running": True, "pids": pids, "msg": "Apex 压枪轨迹悬浮窗已在运行"}
    patterns.read()
    if patterns.error:
        return {"ok": False, "running": False, "error": "请先修复 apex_patterns.json"}
    script = _overlay_script()
    if not script.is_file():
        return {"ok": False, "running": False, "error": f"未找到悬浮窗脚本：{script}"}
    # Ensure config exists
    save_recoil_config(load_recoil_cfg())
    pyw = _overlay_python("pythonw.exe")
    try:
        p = subprocess.Popen(
            [pyw, "-X", "utf8", str(script)],
            cwd=str(_cfg.BASE_DIR),
            creationflags=CREATE_NO_WINDOW,
        )
        time.sleep(0.55)
        new_pids = _find_overlay_pids() or [p.pid]
        return {"ok": True, "running": True, "pids": new_pids, "msg": "已启动 Apex 压枪轨迹悬浮窗（无边框窗口模式可见）"}
    except Exception as exc:
        return {"ok": False, "running": False, "error": f"启动悬浮窗失败：{exc}"}


def test_recoil_ocr() -> dict:
    patterns.read()
    if patterns.error:
        return {"ok": False, "running": False, "error": "请先修复 apex_patterns.json"}
    script = _overlay_script()
    if not script.is_file():
        return {"ok": False, "error": f"未找到悬浮窗脚本：{script}"}
    py_exe = _overlay_python("python.exe")
    try:
        r = subprocess.run(
            [py_exe, "-X", "utf8", str(script), "--test-ocr"],
            cwd=str(_cfg.BASE_DIR),
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=15, creationflags=CREATE_NO_WINDOW,
        )
        out = (r.stdout or "").strip()
        if out:
            data = json.loads(out.splitlines()[-1])
            return data
        return {"ok": False, "error": (r.stderr or "OCR 无输出").strip()[:200]}
    except Exception as exc:
        return {"ok": False, "error": f"OCR 测试失败：{exc}"}
