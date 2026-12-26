"""Reinstall backup/restore, launch options, overview status & desktop shortcut."""
from datetime import datetime
import json
import os
import shutil
import subprocess
import webbrowser
from pathlib import Path

from . import apex as _apex
from . import config as _cfg
from . import cs2 as _cs2
from .config import (
    APEX_DIR,
    ASTERLINK_EXE,
    DEFAULT_LAUNCH,
    EXG_DIR,
    get_cs2_root,
    backup_file,
    copy_to_clipboard,
    set_readonly,
)
from .apex import get_apex_status
from .cs2 import _is_process_running, get_cs2_status

def get_launch_options() -> dict:
    if _cfg.LAUNCH_FILE.exists():
        try:
            return json.loads(_cfg.LAUNCH_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    _cfg.LAUNCH_FILE.write_text(json.dumps(DEFAULT_LAUNCH, ensure_ascii=False, indent=2), encoding="utf-8")
    return dict(DEFAULT_LAUNCH)


def get_reinstall_status() -> dict:
    return {
        "ok": True,
        "apex_vc_bk": (_cfg.REINSTALL_DIR / "apex" / "videoconfig.txt").exists(),
        "apex_sc_bk": (_cfg.REINSTALL_DIR / "apex" / "settings.cfg").exists(),
        "cs2_autoexec_bk": (_cfg.REINSTALL_DIR / "cs2" / "autoexec.cfg").exists(),
        "cs2_exgtools_bk": (_cfg.REINSTALL_DIR / "cs2" / "exgtools").exists(),
        "launch_options": get_launch_options(),
        "backup_dir": str(_cfg.REINSTALL_DIR),
    }


def do_reinstall_backup() -> dict:
    copied = []
    for fname in ("videoconfig.txt", "settings.cfg"):
        src = APEX_DIR / fname
        if src.exists():
            dst = _cfg.REINSTALL_DIR / "apex" / fname
            shutil.copy2(src, dst)
            set_readonly(dst, False)
            copied.append(f"Apex/{fname}")
    cs2_cfg = get_cs2_root() / "game" / "csgo" / "cfg"
    if (cs2_cfg / "autoexec.cfg").exists():
        shutil.copy2(cs2_cfg / "autoexec.cfg", _cfg.REINSTALL_DIR / "cs2" / "autoexec.cfg")
        copied.append("CS2/autoexec.cfg")
    if (cs2_cfg / "exgtools").exists():
        dst_exg = _cfg.REINSTALL_DIR / "cs2" / "exgtools"
        if dst_exg.exists():
            shutil.rmtree(dst_exg)
        shutil.copytree(cs2_cfg / "exgtools", dst_exg)
        copied.append("CS2/exgtools/")
    return {"ok": True, "copied": copied, "msg": f"全量备份完成，共备份 {len(copied)} 项到 {_cfg.REINSTALL_DIR}"}


def do_reinstall_restore() -> dict:
    restored = []
    APEX_DIR.mkdir(parents=True, exist_ok=True)
    for fname in ("videoconfig.txt", "settings.cfg"):
        src = _cfg.REINSTALL_DIR / "apex" / fname
        dst = APEX_DIR / fname
        if src.exists():
            was_ro = dst.exists() and (not os.access(dst, os.W_OK))
            if dst.exists():
                backup_file(dst, APEX_DIR / "backup_old", "pre_restore_")
                set_readonly(dst, False)
            try:
                shutil.copy2(src, dst)
                set_readonly(dst, True)
            except Exception:
                if dst.exists() and was_ro:
                    set_readonly(dst, True)
                raise
            restored.append(f"Apex/{fname}(只读)")
    cs2_cfg = get_cs2_root() / "game" / "csgo" / "cfg"
    if cs2_cfg.parent.exists():
        cs2_cfg.mkdir(parents=True, exist_ok=True)
        src_ae = _cfg.REINSTALL_DIR / "cs2" / "autoexec.cfg"
        if src_ae.exists():
            backup_file(cs2_cfg / "autoexec.cfg", _cfg.BACKUPS_DIR / "cs2_restore")
            shutil.copy2(src_ae, cs2_cfg / "autoexec.cfg")
            restored.append("CS2/autoexec.cfg")
        src_exg = _cfg.REINSTALL_DIR / "cs2" / "exgtools"
        if src_exg.exists():
            dst_exg = cs2_cfg / "exgtools"
            dst_exg.mkdir(parents=True, exist_ok=True)
            for f in src_exg.glob("*.cfg"):
                if (dst_exg / f.name).exists():
                    backup_file(dst_exg / f.name, _cfg.BACKUPS_DIR / "exgtools_pre_restore")
                shutil.copy2(f, dst_exg / f.name)
            restored.append("CS2/exgtools/")
    return {"ok": True, "restored": restored, "msg": f"重装还原完成：{', '.join(restored) or '无可用备份'}"}


def get_overview_status() -> dict:
    ap = get_apex_status()
    cs = get_cs2_status()
    aster_running = _is_process_running("asterlink.exe")
    return {
        "ok": True,
        "apex_readonly": ap.get("video_readonly") and ap.get("settings_readonly"),
        "apex_res": f"{ap['video'].get('defaultres')}x{ap['video'].get('defaultresheight')}",
        "cs2_pure": cs.get("is_pure", True),
        "cs2_mods_count": len(cs.get("mods", [])),
        "asterlink_running": aster_running,
    }


def open_target(target: str) -> dict:
    if target == "mods":
        os.startfile(str(_cfg.MODS_DIR))
    elif target == "apex":
        APEX_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(str(APEX_DIR))
    elif target == "cs2_cfg":
        os.startfile(str(get_cs2_root() / "game" / "csgo" / "cfg"))
    elif target == "asterlink":
        if ASTERLINK_EXE.exists():
            subprocess.Popen([str(ASTERLINK_EXE)], cwd=str(ASTERLINK_EXE.parent))
        else:
            return {"ok": False, "error": "未找到文析助手主程序"}
    elif target == "exg_map_cleaner":
        exe = EXG_DIR / "tools" / "map_cleaner_8" / "Cs2MapCleaner.exe"
        if exe.exists():
            subprocess.Popen([str(exe)], cwd=str(exe.parent))
            return {"ok": True, "msg": "已启动 EXG 地图清理工具"}
        return {"ok": False, "error": f"未找到 {exe}"}
    elif target == "exg_res_check":
        exe = EXG_DIR / "tools" / "res_pack_check_10" / "Cs2ResPackCheck.exe"
        if exe.exists():
            subprocess.Popen([str(exe)], cwd=str(exe.parent))
            return {"ok": True, "msg": "已启动 EXG 资源包体检工具"}
        return {"ok": False, "error": f"未找到 {exe}"}
    elif target == "exg_vmem":
        exe = EXG_DIR / "exg_assistant_change_vmem.exe"
        if exe.exists():
            subprocess.Popen([str(exe)], cwd=str(exe.parent))
            return {"ok": True, "msg": "已启动 EXG 虚拟内存调整工具"}
        return {"ok": False, "error": f"未找到 {exe}"}
    elif target.startswith("copy:"):
        copy_to_clipboard(target[5:])
    elif target.startswith("http"):
        webbrowser.open(target)
    return {"ok": True}


def create_desktop_shortcut() -> dict:
    desktop = Path(os.path.expandvars(r"%USERPROFILE%\Desktop"))
    lnk = desktop / "星光FPS工具箱.lnk"
    exe = _cfg.BASE_DIR / "星光FPS工具箱.exe"
    ico = _cfg.BASE_DIR / "starlight.ico"
    ps = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{lnk}'); "
        f"$s.TargetPath = '{exe}'; "
        f"$s.WorkingDirectory = '{_cfg.BASE_DIR}'; "
        f"$s.IconLocation = '{ico},0'; "
        "$s.Save()"
    )
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    if res.returncode == 0 and lnk.exists():
        return {"ok": True, "msg": f"已创建桌面快捷方式：{lnk}"}
    return {"ok": False, "error": res.stderr.strip() or "创建快捷方式失败"}


def export_friend_share_pack() -> dict:
    from .public_pack import export_source
    return export_source(_cfg.BASE_DIR, source=False)


# --- Core Config Snapshot & One-Step Rollback ---
def _sha256_file(path: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _snapshot_targets(game: str) -> tuple[list[tuple[str, Path]], str]:
    g = str(game or "").lower()
    if g == "apex":
        return [
            ("videoconfig.txt", APEX_DIR / "videoconfig.txt"),
            ("settings.cfg", APEX_DIR / "settings.cfg"),
        ], ""
    if g == "cs2":
        from . import cs2 as cs2_mod
        items = [("autoexec.cfg", get_cs2_root() / "game" / "csgo" / "cfg" / "autoexec.cfg")]
        found = cs2_mod._find_cs2_cloud_account_dir()
        acc_id = ""
        if found:
            acc_id, u730 = found
            items.extend([
                ("cs2_video.txt", u730 / "local" / "cfg" / "cs2_video.txt"),
                ("cs2_user_keys_local.vcfg", u730 / "local" / "cfg" / "cs2_user_keys_0_slot0.vcfg"),
                ("cs2_user_keys_remote.vcfg", u730 / "remote" / "cs2_user_keys.vcfg"),
            ])
        return items, acc_id
    return [], ""


def create_game_snapshot(game: str) -> dict:
    g = str(game or "").lower()
    if g not in ("apex", "cs2"):
        return {"ok": False, "error": "仅支持 apex 或 cs2 快照"}
    targets, acc_id = _snapshot_targets(g)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    snap_dir = _cfg.BACKUPS_DIR / "snapshots" / g / ts
    snap_dir.mkdir(parents=True, exist_ok=True)
    files_meta = []
    missing = []
    for name, src in targets:
        if src.is_file():
            dst = snap_dir / name
            shutil.copy2(src, dst)
            set_readonly(dst, False)
            files_meta.append({
                "name": name,
                "target": str(src),
                "sha256": _sha256_file(dst),
                "readonly": not os.access(src, os.W_OK),
            })
        else:
            missing.append(name)
    manifest = {
        "game": g,
        "id": ts,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "account_id": acc_id,
        "files": files_meta,
        "missing": missing,
    }
    (snap_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "snapshot": manifest, "msg": f"已创建 {g.upper()} 核心配置快照（{len(files_meta)} 个文件）"}


def list_game_snapshots(game: str) -> dict:
    g = str(game or "").lower()
    if g not in ("apex", "cs2"):
        return {"ok": False, "error": "仅支持 apex 或 cs2"}
    root = _cfg.BACKUPS_DIR / "snapshots" / g
    snaps = []
    if root.is_dir():
        for d in sorted(root.iterdir(), reverse=True):
            mf = d / "manifest.json"
            if mf.is_file():
                try:
                    snaps.append(json.loads(mf.read_text(encoding="utf-8")))
                except Exception:
                    pass
    return {"ok": True, "game": g, "snapshots": snaps[:12]}


def rollback_latest_snapshot(game: str) -> dict:
    g = str(game or "").lower()
    lst = list_game_snapshots(g)
    if not lst.get("ok") or not lst.get("snapshots"):
        return {"ok": False, "error": f"尚未创建任何 {g.upper()} 快照，无法回滚"}
    latest = lst["snapshots"][0]
    snap_dir = _cfg.BACKUPS_DIR / "snapshots" / g / latest["id"]
    files = latest.get("files") or []
    if not files:
        return {"ok": False, "error": "最近一次快照不含可恢复文件"}

    # Pre-verify all snapshot files & hashes before mutating anything
    for fm in files:
        sf = snap_dir / fm["name"]
        if not sf.is_file():
            return {"ok": False, "error": f"快照文件缺失：{fm['name']}，已中止回滚"}
        if fm.get("sha256") and _sha256_file(sf) != fm["sha256"]:
            return {"ok": False, "error": f"快照校验失败：{fm['name']} 哈希不匹配，已中止回滚"}

    # Backup current state before rollback
    pre_bk = _cfg.BACKUPS_DIR / f"pre_rollback_{g}"
    restored = []
    for fm in files:
        sf = snap_dir / fm["name"]
        dst = Path(fm["target"])
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.is_file():
            backup_file(dst, pre_bk)
            set_readonly(dst, False)
        shutil.copy2(sf, dst)
        if fm.get("readonly"):
            set_readonly(dst, True)
        restored.append(fm["name"])
    return {
        "ok": True,
        "snapshot_id": latest["id"],
        "restored": restored,
        "msg": f"已回滚至 {latest['created_at']} 快照（{', '.join(restored)}）",
    }
