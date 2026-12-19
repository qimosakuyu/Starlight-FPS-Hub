"""Root paths, atomic hub_config.json RMW, Steam/CS2 detection & file helpers."""
import json
import os
import stat
import re
import shutil
import subprocess
import threading
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
MODS_DIR = BASE_DIR / "mods"
BACKUPS_DIR = BASE_DIR / "backups"
REINSTALL_DIR = BASE_DIR / "reinstall_backup"
LAUNCH_FILE = REINSTALL_DIR / "launch_options.json"
HUB_CFG_FILE = BASE_DIR / "hub_config.json"
EXG_DIR = BASE_DIR / "tools" / "EXG"
EXG_SERVER_JSON = EXG_DIR / "server.json"
EXG_CONFIG_JSON = EXG_DIR / "exg_assistant.json"
APEX_DIR = Path(os.path.expandvars(r"%USERPROFILE%\Saved Games\Respawn\Apex\local"))
ASTERLINK_EXE = BASE_DIR / "tools" / "asterlink.exe"
SEVENZA_EXE = BASE_DIR / "tools" / "7za.exe"
DEFAULT_CS2_ROOT = Path(os.environ.get("ProgramFiles(x86)", "Program Files (x86)")) / "Steam" / "steamapps" / "common" / "Counter-Strike Global Offensive"
DEFAULT_LAUNCH = {
    "apex": "-novid -fullscreen +fps_max 0 +cl_showfps 1",
    "cs2": "-novid -high +exec autoexec.cfg",
}


def init_paths(base_dir: Path) -> None:
    global BASE_DIR, MODS_DIR, BACKUPS_DIR, REINSTALL_DIR, LAUNCH_FILE, HUB_CFG_FILE
    BASE_DIR = Path(base_dir).resolve()
    MODS_DIR = BASE_DIR / "mods"
    BACKUPS_DIR = BASE_DIR / "backups"
    REINSTALL_DIR = BASE_DIR / "reinstall_backup"
    LAUNCH_FILE = REINSTALL_DIR / "launch_options.json"
    HUB_CFG_FILE = BASE_DIR / "hub_config.json"
    for d in (MODS_DIR, BACKUPS_DIR, REINSTALL_DIR / "apex", REINSTALL_DIR / "cs2"):
        d.mkdir(parents=True, exist_ok=True)


def load_hub_cfg() -> dict:
    default_dl = str(Path.home() / "Downloads")
    if HUB_CFG_FILE.exists():
        try:
            d = json.loads(HUB_CFG_FILE.read_text(encoding="utf-8"))
            d.setdefault("download_dir", default_dl)
            d.setdefault("auto_watch", True)
            d.setdefault("parse_wait", 5.5)
            d.setdefault("favorites", [])
            d.setdefault("custom_servers", [])
            d.setdefault("asterlink_cal", {})
            d.setdefault("ui_prefs", {
                "onboarding_done": True,
                "visible_mods": {"exg": True, "apex": True, "cs2": True, "radar": True, "reinstall": True},
                "queue_slot": "vip",
                "exg_auto_sec": 3,
                "exg_auto_on": True,
            })
            return d
        except Exception:
            pass
    return {
        "download_dir": default_dl,
        "auto_watch": True,
        "parse_wait": 5.5,
        "favorites": [],
        "custom_servers": [],
        "asterlink_cal": {},
        "ui_prefs": {
            "onboarding_done": True,
            "visible_mods": {"exg": True, "apex": True, "cs2": True, "radar": True, "reinstall": True},
            "queue_slot": "vip",
            "exg_auto_sec": 3,
            "exg_auto_on": True,
        },
    }


_CFG_LOCK = threading.Lock()
_BATCH_QUERY_LOCK = threading.Lock()


def _atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, path)


def save_hub_cfg(cfg: dict):
    with _CFG_LOCK:
        _atomic_write_json(HUB_CFG_FILE, cfg)


def update_config(mutator):
    """Thread-safe read-modify-write for hub_config.json; refuses to clobber corrupt JSON."""
    with _CFG_LOCK:
        if HUB_CFG_FILE.exists():
            raw = HUB_CFG_FILE.read_text(encoding="utf-8")
            try:
                cfg = json.loads(raw)
            except Exception as exc:
                raise ValueError(f"配置文件 hub_config.json 已损坏，已拒绝覆盖：{exc}") from exc
            if not isinstance(cfg, dict):
                raise ValueError("配置文件 hub_config.json 格式异常（非 JSON 对象）")
        else:
            cfg = load_hub_cfg()
        mutator(cfg)
        _atomic_write_json(HUB_CFG_FILE, cfg)
        return cfg


def _detect_steam_roots() -> list:
    roots = []
    candidates = [
        Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Steam",
        Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Steam",
    ]
    for drv in "CDEFGHIJKLMN":
        candidates.append(Path(f"{drv}:/SteamLibrary"))
        candidates.append(Path(f"{drv}:/Steam"))
    for c in candidates:
        if c.exists() and c not in roots:
            roots.append(c)
        vdf = c / "steamapps" / "libraryfolders.vdf"
        if vdf.exists():
            try:
                vtxt = vdf.read_text(encoding="utf-8", errors="replace")
                for m in re.findall(r'"path"\s+"([^"]+)"', vtxt):
                    cleaned = m.replace("\\\\", "\\")
                    lp = Path(cleaned)
                    if lp.exists() and lp not in roots:
                        roots.append(lp)
            except Exception:
                pass
    return roots


def get_cs2_root() -> Path:
    cfg = load_hub_cfg()
    custom_cs2 = (cfg.get("cs2_path") or "").strip()
    if custom_cs2:
        p = Path(custom_cs2)
        if p.exists():
            return p
    for root in _detect_steam_roots():
        cand = root / "steamapps" / "common" / "Counter-Strike Global Offensive"
        if (cand / "game" / "csgo" / "gameinfo.gi").exists() or cand.exists():
            return cand
    return DEFAULT_CS2_ROOT

def set_readonly(path: Path, readonly: bool):
    if not path.exists():
        return
    mode = stat.S_IREAD if readonly else (stat.S_IREAD | stat.S_IWRITE)
    os.chmod(path, mode)


def is_readonly(path: Path) -> bool:
    if not path.exists():
        return False
    return not os.access(path, os.W_OK)


def backup_file(src: Path, dest_dir: Path, prefix: str = ""):
    if not src.exists():
        return None
    dest_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    dst = dest_dir / f"{prefix}{src.stem}_{ts}{src.suffix}"
    idx = 1
    while dst.exists():
        dst = dest_dir / f"{prefix}{src.stem}_{ts}_{idx}{src.suffix}"
        idx += 1
    shutil.copy2(src, dst)
    set_readonly(dst, False)
    return str(dst)


def copy_to_clipboard(text: str):
    p = subprocess.Popen(["clip"], stdin=subprocess.PIPE)
    p.communicate(input=text.encode("utf-16le"))


def sync_avatar_icons(base_dir: Path | None = None) -> dict:
    """Sync custom avatar image (png/jpg/webp) into multi-size .ico & starlight.ico."""
    root = Path(base_dir).resolve() if base_dir else BASE_DIR
    assets_dir = root / "ui" / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    target_png = assets_dir / "avatar.png"
    target_ico = assets_dir / "avatar.ico"
    root_ico = root / "starlight.ico"

    candidates = [
        target_png,
        assets_dir / "avatar.jpg",
        assets_dir / "avatar.webp",
        root / "avatar.png",
        root / "avatar.jpg",
        root / "avatar.webp",
        root / "头像.png",
        root / "头像.jpg",
    ]
    src_img = None
    newest_mtime = -1.0
    for c in candidates:
        if c.exists() and c.is_file():
            mt = c.stat().st_mtime
            if mt > newest_mtime:
                newest_mtime = mt
                src_img = c

    if src_img is None:
        return {"ok": True, "synced": False, "reason": "no_avatar_source"}

    try:
        from PIL import Image, ImageDraw
        with Image.open(src_img) as im:
            im = im.convert("RGBA")
            w, h = im.size
            side = min(w, h)
            left = (w - side) // 2
            top = (h - side) // 2
            sq = im.crop((left, top, left + side, top + side))

            if src_img.resolve() != target_png.resolve() or not target_png.exists():
                sq.resize((512, 512), Image.Resampling.LANCZOS).save(target_png, format="PNG")

            need_ico = (
                not target_ico.exists()
                or not root_ico.exists()
                or target_png.stat().st_mtime > target_ico.stat().st_mtime
                or target_png.stat().st_mtime > root_ico.stat().st_mtime
            )
            if need_ico:
                ico_base = sq.resize((256, 256), Image.Resampling.LANCZOS)
                mask = Image.new("L", (256, 256), 0)
                draw = ImageDraw.Draw(mask)
                draw.rounded_rectangle((0, 0, 255, 255), radius=54, fill=255)
                rounded = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
                rounded.paste(ico_base, (0, 0), mask)
                sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
                rounded.save(target_ico, format="ICO", sizes=sizes)
                shutil.copy2(target_ico, root_ico)
        return {"ok": True, "synced": True, "source": str(src_img)}
    except Exception as e:
        return {"ok": False, "synced": False, "error": str(e)}
