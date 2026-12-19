"""CS2 quick config, vpkmod metadata/unpacker, SourceBox launcher & mod mounting."""
import base64
import hashlib
import json
import os
import re
import shutil
import struct
import threading
import time
import subprocess
import zipfile
import tempfile
from datetime import datetime
from pathlib import Path

from . import config as _cfg
from . import cs2_settings as _settings
from .config import (
    SEVENZA_EXE,
    backup_file,
    copy_to_clipboard,
    get_cs2_root,
    load_hub_cfg,
    set_readonly,
)


def _build_starlight_rgb_block(mode: str = "f11") -> str:
    colors = [6, 10, 11, 9, 7, 5, 8, 3, 4]
    lines = [
        "// STARLIGHT_RGB_HUD_START",
        "// STARLIGHT_RGB_MODE:f11",
        "// 9色高反差霓虹炫彩HUD（仅绑定冷门键 F11，配合后台静默脚本全自动高速变色，全按键恢复纯原版）",
        'alias "sl_hud_next" "sl_hud_1"',
    ]
    for i, c in enumerate(colors, 1):
        nxt = 1 if i == len(colors) else i + 1
        lines.append(f'alias "sl_hud_{i}" "cl_hud_color {c}; alias sl_hud_next sl_hud_{nxt}"')
    lines += [
        'bind "f11" "sl_hud_next"',
        'bind "w" "+forward"',
        'bind "s" "+back"',
        'bind "a" "+left"',
        'bind "d" "+right"',
        'bind "space" "+jump"',
        'bind "shift" "+sprint"',
        'bind "r" "+reload"',
        'bind "f" "+lookatweapon"',
        'bind "e" "+use"',
        'bind "q" "lastinv"',
        'bind "mouse2" "+attack2"',
        'bind "mwheelup" "+jump"',
        'bind "mwheeldown" "+jump"',
        'bind "mouse_x" "yaw"',
        'bind "mouse_y" "pitch"',
    ]
    lines.append("// STARLIGHT_RGB_HUD_END")
    return "\n".join(lines)


def parse_cs2_quick(ae_txt: str) -> dict:
    def num(key, default):
        m = re.search(rf'^{re.escape(key)}\s+([-\d.]+)', ae_txt, flags=re.MULTILINE)
        return m.group(1) if m else default

    return {
        "vm_fov": num("viewmodel_fov", "68"),
        "vm_x": num("viewmodel_offset_x", "2.3"),
        "vm_y": num("viewmodel_offset_y", "0.36"),
        "vm_z": num("viewmodel_offset_z", "-1.31"),
        "rgb_fire": ("// STARLIGHT_RGB_HUD_START" in ae_txt or 'bind "mouse1" "+sl_fire"' in ae_txt),
        "rgb_hud": ("// STARLIGHT_RGB_HUD_START" in ae_txt or 'bind "mouse1" "+sl_fire"' in ae_txt),
        "rgb_mode": ("keys" if ("// STARLIGHT_RGB_HUD_START" in ae_txt or 'bind "mouse1" "+sl_fire"' in ae_txt) else "off"),
        "jumpthrow_n": ('alias "+sl_jt"' in ae_txt),
        "thirdperson_v": ('bind "v" "togglethirdperson"' in ae_txt),
        "wheel_jump_both": ('bind "mwheelup" "+jump"' in ae_txt and 'bind "mwheeldown" "+jump"' in ae_txt),
    }


def save_cs2_quick(q: dict) -> dict:
    ae = get_cs2_root() / "game" / "csgo" / "cfg" / "autoexec.cfg"
    if not ae.exists():
        return {"ok": False, "error": "未找到 CS2 autoexec.cfg"}
    baseline = ae.read_bytes()
    txt = baseline.decode("utf-8").replace("\r\n", "\n")

    def sub_num(key, val):
        nonlocal txt
        if re.search(rf'^{re.escape(key)}\s+.*$', txt, flags=re.MULTILINE):
            txt = re.sub(rf'^{re.escape(key)}\s+.*$', f"{key} {val}", txt, flags=re.MULTILINE)
        else:
            txt = txt.rstrip() + f"\n{key} {val}\n"

    sub_num("viewmodel_fov", q.get("vm_fov", "68"))
    sub_num("viewmodel_offset_x", q.get("vm_x", "2.3"))
    sub_num("viewmodel_offset_y", q.get("vm_y", "0.36"))
    sub_num("viewmodel_offset_z", q.get("vm_z", "-1.31"))

    # Toggleable jumpthrow snippet (safe block)
    txt = re.sub(r"\n// STARLIGHT_JT_START.*?// STARLIGHT_JT_END\n?", "\n", txt, flags=re.DOTALL)
    if q.get("jumpthrow_n"):
        jt = """
// STARLIGHT_JT_START
alias "+sl_jt" "+jump"
alias "-sl_jt" "-attack; -jump"
bind "n" "+sl_jt"
// STARLIGHT_JT_END
"""
        txt = txt.rstrip() + "\n" + jt

    # Toggleable thirdperson snippet
    txt = re.sub(r'\nbind "v" "togglethirdperson"\r?\n?', "\n", txt)
    if q.get("thirdperson_v"):
        txt = txt.rstrip() + '\nbind "v" "togglethirdperson"\n'

    if "rgb_mode" in q or "rgb_hud" in q or "rgb_fire" in q:
        mode = str(q.get("rgb_mode") or "").strip().lower()
        if mode == "mouse":
            mode = "keys"
        if mode not in ("off", "keys"):
            mode = "keys" if bool(q.get("rgb_hud", q.get("rgb_fire", False))) else "off"
        txt = re.sub(r"\r?\n?// STARLIGHT_RGB_HUD_START.*?// STARLIGHT_RGB_HUD_END\r?\n?", "\n", txt, flags=re.DOTALL)
        txt = re.sub(r'\r?\n?// STARLIGHT_RGB_HUD\s*\([^\n]*\r?\n(?:alias[^\n]*\r?\n)*bind "mouse1" "\+sl_fire"\r?\n?', "\n", txt)
        if mode in ("keys", "mouse"):
            txt = txt.rstrip() + "\n\n" + _build_starlight_rgb_block(mode) + "\n"

    return save_cfg_text(ae, txt, baseline)



VPK_MAGIC = b"\x34\x12\xaa\x55"
LZ4_FRAME_MAGIC = b"\x04\x22\x4d\x18"


def _is_process_running(exe_name: str) -> bool:
    import ctypes
    from ctypes import wintypes
    TH32CS_SNAPPROCESS = 0x00000002
    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]
    k32 = ctypes.windll.kernel32
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == wintypes.HANDLE(-1).value:
        return False
    try:
        pe = PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        want = exe_name.lower()
        if k32.Process32FirstW(snap, ctypes.byref(pe)):
            while True:
                if pe.szExeFile.lower() == want:
                    return True
                if not k32.Process32NextW(snap, ctypes.byref(pe)):
                    break
        return False
    finally:
        k32.CloseHandle(snap)


def _is_cs2_running() -> bool:
    return _is_process_running("cs2.exe")


def _dec_lz4_block(src: bytes) -> bytes:
    out = bytearray()
    i = 0
    n = len(src)
    while i < n:
        tok = src[i]
        i += 1
        lit_len = tok >> 4
        if lit_len == 15:
            while i < n:
                b = src[i]
                i += 1
                lit_len += b
                if b != 255:
                    break
        out.extend(src[i : i + lit_len])
        i += lit_len
        if i >= n:
            break
        off = src[i] | (src[i + 1] << 8)
        i += 2
        if off <= 0 or off > len(out):
            raise ValueError("LZ4 数据偏移异常")
        m_len = (tok & 0x0F) + 4
        if m_len == 19:
            while i < n:
                b = src[i]
                i += 1
                m_len += b
                if b != 255:
                    break
        start = len(out) - off
        if off >= m_len:
            out.extend(out[start : start + m_len])
        else:
            for k in range(m_len):
                out.append(out[start + k])
    return bytes(out)


def _decompress_vpkmod_stream(data: bytes, max_out_bytes: int = 0) -> bytes:
    if not data.startswith(b"MOD\x01"):
        raise ValueError("不是有效的 SourceBox .vpkmod 文件（缺少 MOD 文件头）")
    pos = data.find(LZ4_FRAME_MAGIC, 0, 128)
    if pos == -1:
        raise ValueError("未找到 .vpkmod 内部 LZ4 压缩流")
    if max_out_bytes == 0:
        try:
            import lz4.frame  # type: ignore
            return lz4.frame.decompress(data[pos:])
        except Exception:
            pass

    pos += 4
    flg = data[pos]
    pos += 2  # flg + bd
    b_cksum = (flg >> 4) & 1
    c_size = (flg >> 3) & 1
    dict_id = flg & 1
    if c_size:
        pos += 8
    if dict_id:
        pos += 4
    pos += 1  # header checksum

    out = bytearray()
    n = len(data)
    while pos + 4 <= n:
        bsz = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        if bsz == 0:
            break
        uncomp = (bsz & 0x80000000) != 0
        sz = bsz & 0x7FFFFFFF
        chunk = data[pos : pos + sz]
        pos += sz
        if b_cksum:
            pos += 4
        dec = chunk if uncomp else _dec_lz4_block(chunk)
        out.extend(dec)
        if max_out_bytes and len(out) >= max_out_bytes:
            break
    return bytes(out)


_VPKMOD_META_CACHE: dict = {}
_MOD_APPLY_LOCK = threading.Lock()
VPKMOD_STATE_FILE = _cfg.BASE_DIR / "vpkmod_state.json"
VPKMOD_BRIDGE_PS1 = _cfg.BASE_DIR / "tools" / "vpkmod_bridge.ps1"
_CREATE_NO_WINDOW = 0x08000000


def _parse_vpkmod_header(data: bytes) -> tuple[int, list[int]]:
    if len(data) < 16 or not data.startswith(b"MOD\x01"):
        return 0, []
    try:
        appid = struct.unpack_from("<Q", data, 4)[0]
        cnt = struct.unpack_from("<I", data, 12)[0]
        if cnt > 64 or 16 + cnt * 8 > len(data):
            return int(appid), []
        wids = [int(struct.unpack_from("<Q", data, 16 + 8 * i)[0]) for i in range(cnt)]
        return int(appid), wids
    except Exception:
        return 0, []


def _extract_first_vpk_marker(vpk_head: bytes) -> str:
    try:
        if len(vpk_head) < 28 or vpk_head[:4] != VPK_MAGIC:
            return ""
        sig, ver, tree_sz = struct.unpack_from("<3I", vpk_head, 0)
        if sig != 0x55AA1234 or ver not in (1, 2):
            return ""
        pos = 28
        end = min(len(vpk_head), 28 + tree_sz)

        def rstr(buf: bytes, p: int):
            z = buf.find(b"\x00", p, end)
            if z == -1:
                return None, end
            return buf[p:z].decode("utf-8", "replace"), z + 1

        fallback = ""
        while pos < end:
            ext, pos = rstr(vpk_head, pos)
            if not ext:
                break
            while pos < end:
                path, pos = rstr(vpk_head, pos)
                if not path:
                    break
                while pos < end:
                    name, pos = rstr(vpk_head, pos)
                    if not name:
                        break
                    if pos + 18 > end:
                        return fallback
                    _crc, preload = struct.unpack_from("<IH", vpk_head, pos)
                    pos += 18 + preload
                    if ext != "patch" and path and path != " ":
                        seg = path.strip("/").split("/")[-1]
                        if seg and len(seg) >= 4 and seg not in ("models", "materials", "weapons", "sounds", "particles", "animation"):
                            return seg
                        if not fallback and name and len(name) >= 5:
                            fallback = name
        return fallback
    except Exception:
        return ""


def peek_vpkmod_meta(src_path: Path) -> dict:
    try:
        st = src_path.stat()
        key = (str(src_path), st.st_size, int(st.st_mtime))
        cached = _VPKMOD_META_CACHE.get(key)
        if cached is not None:
            return dict(cached)
        with src_path.open("rb") as fh:
            raw_head = fh.read(262144)
        appid, wids = _parse_vpkmod_header(raw_head)
        head = _decompress_vpkmod_stream(raw_head, max_out_bytes=200000)
        vpk_off = head.find(VPK_MAGIC)
        meta_zone = head[:vpk_off] if vpk_off != -1 else head
        marker = _extract_first_vpk_marker(head[vpk_off:]) if vpk_off != -1 else ""
        thumb_b64 = ""
        soi = meta_zone.find(b"\xff\xd8\xff")
        if soi != -1:
            eoi = meta_zone.rfind(b"\xff\xd9")
            if eoi > soi and (eoi + 2 - soi) < 150000:
                thumb_b64 = "data:image/jpeg;base64," + base64.b64encode(meta_zone[soi : eoi + 2]).decode("ascii")
        txt_zone = meta_zone[:soi] if soi != -1 else meta_zone[:256]
        parts = [
            m.decode("utf-8", "ignore").strip()
            for m in re.findall(rb"[\x20-\x7e\xe4-\xe9][\x20-\x7e\x80-\xbf\xe4-\xe9]{2,}", txt_zone)
        ]
        title = parts[0].lstrip("< ") if parts else ""
        res = {
            "is_vpkmod": True,
            "title": title,
            "thumb": thumb_b64,
            "appid": appid or 730,
            "workshop_ids": wids,
            "marker": marker,
        }
        _VPKMOD_META_CACHE[key] = res
        return dict(res)
    except Exception:
        return {"is_vpkmod": True, "title": "", "thumb": "", "appid": 730, "workshop_ids": [], "marker": ""}


def _find_workshop_vpk_dir(appid: int, workshop_id: int) -> Path | None:
    cs2_root = get_cs2_root()
    candidates = []
    # Derive SteamLibrary root from cs2_root (.../steamapps/common/Counter-Strike Global Offensive)
    try:
        steamapps = cs2_root.parent.parent
        if steamapps.name.lower() == "steamapps":
            candidates.append(steamapps / "workshop" / "content" / str(appid) / str(workshop_id))
    except Exception:
        pass
    for root in _cfg._detect_steam_roots():
        candidates.append(root / "steamapps" / "workshop" / "content" / str(appid) / str(workshop_id))
    seen = set()
    for d in candidates:
        k = str(d).lower()
        if k in seen:
            continue
        seen.add(k)
        vpk = d / f"{workshop_id}_dir.vpk"
        if vpk.is_file():
            return vpk
    return None


def _vpk_contains_marker(vpk_dir_path: Path | None, marker: str) -> bool:
    if not vpk_dir_path or not vpk_dir_path.is_file() or not marker:
        return False
    try:
        return marker.encode("utf-8") in vpk_dir_path.read_bytes()
    except Exception:
        return False


def load_vpkmod_state() -> dict:
    default = {"enabled_mods": [], "workshops": {}, "auto_reapply": True}
    if not VPKMOD_STATE_FILE.exists():
        return default
    try:
        data = json.loads(VPKMOD_STATE_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {
                "enabled_mods": list(data.get("enabled_mods") or []),
                "workshops": dict(data.get("workshops") or {}),
                "auto_reapply": bool(data.get("auto_reapply", True)),
            }
    except Exception:
        pass
    return default


def save_vpkmod_state(state: dict) -> None:
    VPKMOD_STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _find_pwsh_exe() -> str:
    for cand in (
        shutil.which("pwsh"),

        r"C:\Program Files\PowerShell\7\pwsh.exe",
    ):
        if cand and Path(cand).exists():
            return str(cand)
    return "pwsh"


def _run_vpkmod_bridge(action: str, appid: int = 730, workshop_id: int = 0, mod_paths: list[str] | None = None, workshop_ids: list[int] | None = None, timeout: int = 240) -> dict:
    if not VPKMOD_BRIDGE_PS1.exists():
        return {"ok": False, "error": f"缺少无头缝合脚本：{VPKMOD_BRIDGE_PS1}"}
    pwsh = _find_pwsh_exe()
    cmd = [pwsh, "-STA", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(VPKMOD_BRIDGE_PS1), "-Action", action, "-AppId", str(appid)]
    tmp_json = None
    try:
        if workshop_id:
            cmd += ["-WorkshopId", str(workshop_id)]
        if workshop_ids:
            cmd += ["-WorkshopIds", ",".join(str(x) for x in workshop_ids)]
        if mod_paths is not None:
            tmp_dir = _cfg.BASE_DIR / "logs"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            tmp_json = tmp_dir / f"_vpkmod_req_{int(time.time() * 1000)}.json"
            tmp_json.write_text(json.dumps(mod_paths, ensure_ascii=False), encoding="utf-8")
            cmd += ["-ModPathsJson", str(tmp_json)]
        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=_CREATE_NO_WINDOW,
        )
        parsed = None
        for line in reversed((r.stdout or "").splitlines()):
            if line.startswith("RESULT_JSON:"):
                parsed = json.loads(line[len("RESULT_JSON:"):].strip())
                break
        if parsed is not None:
            return parsed
        err = (r.stderr or r.stdout or f"exit={r.returncode}").strip()
        return {"ok": False, "error": f"vpkmod 引擎异常：{err[:400]}"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Mod 缝合超时（超过 240 秒），请重试"}
    except Exception as e:
        return {"ok": False, "error": f"调用 vpkmod 引擎失败：{e}"}
    finally:
        if tmp_json and tmp_json.exists():
            try:
                tmp_json.unlink()
            except Exception:
                pass


def unpack_vpkmod(src_path: Path, out_vpk_path: Path) -> dict:
    try:
        data = src_path.read_bytes()
        dec = _decompress_vpkmod_stream(data, max_out_bytes=0)
        vpk_off = dec.find(VPK_MAGIC)
        if vpk_off == -1:
            return {"ok": False, "error": f"{src_path.name} 解压后未找到标准 VPK 文件头"}
        vpk_bytes = dec[vpk_off:]
        if len(vpk_bytes) < 28:
            return {"ok": False, "error": f"{src_path.name} 内部 VPK 数据不完整"}
        sig, ver, tree_sz, fd_sz, amd5_sz, omd5_sz, sig_sz = struct.unpack_from("<7I", vpk_bytes, 0)
        if sig != 0x55AA1234 or ver not in (1, 2):
            return {"ok": False, "error": f"{src_path.name} VPK 版本头异常 (ver={ver})"}
        if ver == 2:
            expected = 28 + tree_sz + fd_sz + amd5_sz + omd5_sz + sig_sz
            if expected != len(vpk_bytes):
                return {"ok": False, "error": f"{src_path.name} 校验长度不一致 ({len(vpk_bytes)} != {expected})"}
        out_vpk_path.parent.mkdir(parents=True, exist_ok=True)
        out_vpk_path.write_bytes(vpk_bytes)
        return {"ok": True, "size": len(vpk_bytes), "ver": ver}
    except Exception as e:
        return {"ok": False, "error": f"解包 {src_path.name} 失败：{e}"}


SOURCEBOX_DIR = _cfg.BASE_DIR / "tools" / "SourceBox"
SOURCEBOX_BAT = SOURCEBOX_DIR / "启动 SourceBox.bat"
SOURCEBOX_EXE = SOURCEBOX_DIR / "SourceBox.exe"


def launch_sourcebox_for_mod(mod_name: str = "") -> dict:
    if not SOURCEBOX_DIR.exists():
        return {"ok": False, "error": "内置 SourceBox 目录不存在，请检查 tools/SourceBox"}
    if mod_name:
        target = _cfg.MODS_DIR / mod_name
        if target.exists():
            copy_to_clipboard(str(target))
    try:
        if SOURCEBOX_BAT.exists():
            subprocess.Popen(["cmd", "/c", "start", "", str(SOURCEBOX_BAT)], cwd=str(SOURCEBOX_DIR))
        elif SOURCEBOX_EXE.exists():
            subprocess.Popen([str(SOURCEBOX_EXE)], cwd=str(SOURCEBOX_DIR))
        else:
            return {"ok": False, "error": "未找到 SourceBox 启动程序"}
    except Exception as e:
        return {"ok": False, "error": f"启动 SourceBox 失败：{e}"}
    tip = f"（已复制 {mod_name} 路径到剪贴板，在 SourceBox 导入安装即可）" if mod_name else ""
    return {"ok": True, "msg": f"已启动内置 SourceBox 缝合安装器{tip}"}


def _resolve_mod_vpkmod_files(mod_path: Path) -> list[Path]:
    if mod_path.is_file():
        return [mod_path] if mod_path.suffix.lower() == ".vpkmod" else []
    if mod_path.is_dir():
        return [x for x in sorted(mod_path.rglob("*.vpkmod")) if x.is_file()]
    return []


def get_cs2_status() -> dict:
    root = get_cs2_root()
    autoexec = root / "game" / "csgo" / "cfg" / "autoexec.cfg"
    ae_txt = autoexec.read_text(encoding="utf-8", errors="replace") if autoexec.exists() else ""
    gi = root / "game" / "csgo" / "gameinfo.gi"
    gi_txt = gi.read_text(encoding="utf-8", errors="replace") if gi.exists() else ""
    gi_mounted = re.findall(r"// STARLIGHT_MOD:([^\r\n]+)", gi_txt)
    vpk_state = load_vpkmod_state()
    state_enabled = set(vpk_state.get("enabled_mods") or [])
    mod_exts = {".vpk", ".vpkmod"}
    mods = []
    active_vpkmods = []
    needs_reapply_mods = []
    for p in sorted(_cfg.MODS_DIR.iterdir()):
        if p.is_dir() or p.suffix.lower() in mod_exts:
            item_info = {
                "name": p.name,
                "is_dir": p.is_dir(),
                "enabled": p.name in gi_mounted,
                "is_vpkmod": False,
                "title": "",
                "thumb": "",
                "workshop_ids": [],
                "workshop_ready": True,
                "active_in_vpk": False,
                "needs_reapply": False,
                "load_mode": "gameinfo",
            }
            vpkmods = _resolve_mod_vpkmod_files(p)
            if vpkmods:
                meta = peek_vpkmod_meta(vpkmods[0])
                item_info.update(meta)
                item_info["load_mode"] = "vpkmod"
                wids = meta.get("workshop_ids") or []
                appid = meta.get("appid") or 730
                marker = meta.get("marker") or ""
                ws_paths = [(_wid, _find_workshop_vpk_dir(appid, _wid)) for _wid in wids]
                item_info["workshop_ready"] = bool(ws_paths) and all(vp is not None for _, vp in ws_paths)
                in_vpk = bool(ws_paths) and any(_vpk_contains_marker(vp, marker) for _, vp in ws_paths if vp is not None)
                item_info["active_in_vpk"] = in_vpk
                if in_vpk:
                    item_info["enabled"] = True
                    active_vpkmods.append(p.name)
                elif p.name in state_enabled:
                    item_info["enabled"] = True
                    item_info["needs_reapply"] = True
                    needs_reapply_mods.append(p.name)
            mods.append(item_info)
    mounted = list(dict.fromkeys(gi_mounted + active_vpkmods))
    cfg = load_hub_cfg()
    return {
        "ok": True,
        "cs2_root": str(root),
        "autoexec": ae_txt,
        "quick": parse_cs2_quick(ae_txt),
        "gameinfo_exists": gi.exists(),
        "mounted": mounted,
        "is_pure": len(mounted) == 0,
        "mods": mods,
        "mods_dir": str(_cfg.MODS_DIR),
        "download_dir": cfg["download_dir"],
        "vpkmod_auto_reapply": bool(vpk_state.get("auto_reapply", True)),
        "needs_reapply_mods": needs_reapply_mods,
    }


def scan_downloads_for_mods(dl_dir_str: str) -> dict:
    dl = Path(dl_dir_str)
    if not dl.exists():
        return {"ok": False, "error": f"目录不存在：{dl_dir_str}", "files": []}
    exts = {".zip", ".7z", ".rar", ".vpk", ".vpkmod"}
    found = []
    for f in sorted(dl.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if f.name.startswith("."):
            continue
        if f.is_file() and f.suffix.lower() in exts:
            st_f = f.stat()
            found.append({
                "name": f.name,
                "path": str(f),
                "size_mb": round(st_f.st_size / (1024 * 1024), 2),
                "mtime": datetime.fromtimestamp(st_f.st_mtime).strftime("%Y-%m-%d %H:%M"),
            })
        elif f.is_dir():
            has_mod = any(x.suffix.lower() in exts for x in f.rglob("*"))
            if has_mod:
                st_f = f.stat()
                found.append({
                    "name": f"[文件夹] {f.name}",
                    "path": str(f),
                    "size_mb": 0,
                    "mtime": datetime.fromtimestamp(st_f.st_mtime).strftime("%Y-%m-%d %H:%M"),
                })
        if len(found) >= 25:
            break
    return {"ok": True, "files": found}


def _safe_extract_zip(zf: zipfile.ZipFile, dest_folder: Path) -> None:
    base = dest_folder.resolve()
    for info in zf.infolist():
        raw_name = info.filename.replace("\\", "/")
        if not raw_name or raw_name.startswith("/") or re.match(r"^[A-Za-z]:", raw_name):
            raise ValueError(f"压缩包包含非法绝对路径：{info.filename}")
        parts = Path(raw_name).parts
        if any(part == ".." for part in parts):
            raise ValueError(f"压缩包包含路径穿越成员：{info.filename}")
        target = (base / raw_name).resolve()
        if target != base and not target.is_relative_to(base):
            raise ValueError(f"压缩包成员越界：{info.filename}")
    zf.extractall(dest_folder)


def _mod_target_name(src: Path) -> str:
    return src.name if src.is_dir() or src.suffix.lower() in (".vpk", ".vpkmod") else src.stem


def _is_valid_mod_name(name: str) -> bool:
    return bool(name) and name not in (".", "..") and "/" not in name and "\\" not in name


def import_mod_archive(file_path_str: str, *, automatic=False, overwrite=False) -> dict:
    src = Path(file_path_str)
    if not automatic:
        return _import_into(src, _cfg.MODS_DIR, allow_overwrite=bool(overwrite))
    # Stage on the same volume. Windows rename refuses a concurrent destination.
    name = _mod_target_name(src)
    dest = _cfg.MODS_DIR / name
    if not _is_valid_mod_name(name):
        return {"ok": False, "error": "模组名称无效，取消自动入库"}
    if dest.exists():
        return {"ok": False, "duplicate": True, "error": f"同名模组已存在（{name}），已保留原模组"}
    with tempfile.TemporaryDirectory(dir=_cfg.MODS_DIR.parent, prefix=".import-") as folder:
        root = Path(folder)
        result = _import_into(src, root, allow_overwrite=False)
        if not result.get("ok"):
            return result
        staged = root / name
        from .automation import cs2_archive
        if not cs2_archive(staged, SEVENZA_EXE):
            return {"ok": False, "error": "未找到可入库的 CS2 模组文件"}
        if dest.exists():
            return {"ok": False, "duplicate": True, "error": f"同名模组已存在（{name}），已保留原模组"}
        try:
            staged.rename(dest)
        except FileExistsError:
            return {"ok": False, "duplicate": True, "error": f"同名模组已存在（{name}），已保留原模组"}
        return result


def _import_into(src, library, *, allow_overwrite=False):
    if not src.exists():
        return {"ok": False, "error": "文件不存在"}
    target_name = _mod_target_name(src)
    if not _is_valid_mod_name(target_name):
        return {"ok": False, "error": "模组名称无效"}
    library = Path(library)
    library.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        dst = library / src.name
        if dst.exists():
            if not allow_overwrite:
                return {"ok": False, "duplicate": True, "error": f"同名目录已存在（{src.name}），已保留原模组"}
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
        return {"ok": True, "msg": f"已导入 Mod 文件夹：{src.name}"}
    if src.suffix.lower() in (".vpk", ".vpkmod"):
        dst = library / src.name
        if dst.exists() and not allow_overwrite:
            return {"ok": False, "duplicate": True, "error": f"同名模组已存在（{src.name}），已保留原模组"}
        tmp = library / f".{src.name}.{os.getpid()}.tmp"
        try:
            shutil.copy2(src, tmp)
            if allow_overwrite:
                os.replace(tmp, dst)
            else:
                tmp.rename(dst)
        except FileExistsError:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
            return {"ok": False, "duplicate": True, "error": f"同名模组已存在（{src.name}），已保留原模组"}
        except Exception:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
            raise
        return {"ok": True, "msg": f"已导入 Mod 包：{src.name}"}

    dest_folder = library / src.stem
    if dest_folder.exists() and not allow_overwrite:
        return {"ok": False, "duplicate": True, "error": f"同名模组目录已存在（{dest_folder.name}），已保留原模组"}

    with tempfile.TemporaryDirectory(dir=library.parent, prefix=".extract-") as stage_root:
        stage_dir = Path(stage_root) / dest_folder.name
        stage_dir.mkdir(parents=True, exist_ok=True)
        if src.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(src, "r") as zf:
                    _safe_extract_zip(zf, stage_dir)
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
            except zipfile.BadZipFile:
                return {"ok": False, "error": "压缩包已损坏，无法解压"}
        elif SEVENZA_EXE.exists():
            res = subprocess.run([str(SEVENZA_EXE), "x", f"-o{stage_dir}", "-y", str(src)], capture_output=True)
            if res.returncode != 0:
                return {"ok": False, "error": "解压失败，可能是加密包或不支持的格式"}
        else:
            return {"ok": False, "error": "未找到 7z 工具，仅支持直接导入 .zip 或 .vpk"}

        entries = list(stage_dir.iterdir())
        if len(entries) == 1 and entries[0].is_dir():
            sub = entries[0]
            if any(x.suffix.lower() in (".vpk", ".vpkmod") for x in sub.iterdir()):
                for item in sub.iterdir():
                    shutil.move(str(item), str(stage_dir / item.name))
                sub.rmdir()

        if dest_folder.exists():
            if not allow_overwrite:
                return {"ok": False, "duplicate": True, "error": f"同名模组目录已存在（{dest_folder.name}），已保留原模组"}
            shutil.rmtree(dest_folder)
        try:
            stage_dir.rename(dest_folder)
        except FileExistsError:
            return {"ok": False, "duplicate": True, "error": f"同名模组目录已存在（{dest_folder.name}），已保留原模组"}
    return {"ok": True, "msg": f"已自动解压并导入 Mod：{dest_folder.name}"}



def _safe_mount_dirname(name: str) -> str:
    h = hashlib.md5(name.encode("utf-8")).hexdigest()[:8]
    return f"mod_{h}"


def apply_cs2_mods(enabled_names: list, pure_mode: bool = False) -> dict:
    with _MOD_APPLY_LOCK:
        return _apply_cs2_mods_locked(enabled_names, pure_mode=pure_mode)


def _apply_cs2_mods_locked(enabled_names: list, pure_mode: bool = False) -> dict:
    if _is_cs2_running():
        return {"ok": False, "error": "检测到 CS2 正在运行，请先关闭游戏再切换 Mod 或纯净模式"}
    root = get_cs2_root()
    gi = root / "game" / "csgo" / "gameinfo.gi"
    if not gi.exists():
        return {"ok": False, "error": f"未找到 {gi}"}
    orig_bk = _cfg.BACKUPS_DIR / "gameinfo.gi.orig"
    if not orig_bk.exists():
        shutil.copy2(gi, orig_bk)
    backup_file(gi, _cfg.BACKUPS_DIR / "gameinfo_history")

    state = load_vpkmod_state()
    prev_workshops = dict(state.get("workshops") or {})

    # Collect all known workshop IDs from state and current mods folder for clean restore
    known_wids: dict[int, int] = {}
    for wid_str, info in prev_workshops.items():
        if str(wid_str).isdigit():
            known_wids[int(wid_str)] = int(info.get("appid", 730))
    for p in _cfg.MODS_DIR.iterdir():
        for vf in _resolve_mod_vpkmod_files(p):
            meta = peek_vpkmod_meta(vf)
            for wid in meta.get("workshop_ids") or []:
                known_wids.setdefault(int(wid), int(meta.get("appid", 730)))

    set_readonly(gi, False)
    if pure_mode or not enabled_names:
        shutil.copy2(orig_bk, gi)
        restored_ws = []
        restore_errors = []
        for wid, appid in known_wids.items():
            if _find_workshop_vpk_dir(appid, wid) is None:
                continue
            r = _run_vpkmod_bridge("restore", appid=appid, workshop_id=wid, timeout=120)
            if r.get("ok"):
                if r.get("restored"):
                    restored_ws.append(r.get("display_name") or str(wid))
            else:
                restore_errors.append(r.get("error") or str(wid))
        state["enabled_mods"] = []
        state["workshops"] = {}
        save_vpkmod_state(state)
        if restore_errors:
            return {"ok": False, "error": f"gameinfo.gi 已恢复，但创意工坊还原失败：{'；'.join(restore_errors)}"}
        ws_tip = f"（并还原了创意工坊：{'、'.join(restored_ws)}）" if restored_ws else ""
        return {"ok": True, "msg": f"已切回纯净模式{ws_tip}，可安全启动 CS2 / 打官匹"}

    # Split selected mods into .vpkmod (direct workshop stitch) vs standard .vpk/folder (gameinfo.gi)
    ws_groups: dict[tuple[int, int], list[tuple[str, Path, str]]] = {}
    std_names: list[str] = []
    selected_vpkmod_names: list[str] = []

    for name in enabled_names:
        src = _cfg.MODS_DIR / name
        if not src.exists():
            continue
        vpkmods = _resolve_mod_vpkmod_files(src)
        if vpkmods:
            selected_vpkmod_names.append(name)
            for vf in vpkmods:
                meta = peek_vpkmod_meta(vf)
                appid = int(meta.get("appid") or 730)
                wids = meta.get("workshop_ids") or []
                marker = meta.get("marker") or ""
                if not wids:
                    return {"ok": False, "error": f"{name} 未标注目标创意工坊 ID，无法自动缝合"}
                for wid in wids:
                    if _find_workshop_vpk_dir(appid, int(wid)) is None:
                        return {
                            "ok": False,
                            "error": f"{name} 依赖的 Steam 创意工坊资源包 (ID: {wid}) 尚未下载，请先在 Steam 订阅或进一次对应社区服下载后再加载",
                        }
                    ws_groups.setdefault((appid, int(wid)), []).append((name, vf, marker))
        else:
            std_names.append(name)

    # 1) Install .vpkmod groups directly via SourceBox headless bridge
    new_workshops: dict[str, dict] = {}
    installed_ws_msgs: list[str] = []
    target_wids = {wid for (_, wid) in ws_groups.keys()}

    # Restore any previously-patched workshop that no longer has enabled .vpkmod
    for old_wid_str, old_info in prev_workshops.items():
        if str(old_wid_str).isdigit():
            old_wid = int(old_wid_str)
            if old_wid not in target_wids:
                old_appid = int(old_info.get("appid", 730))
                if _find_workshop_vpk_dir(old_appid, old_wid) is not None:
                    _run_vpkmod_bridge("restore", appid=old_appid, workshop_id=old_wid, timeout=120)

    for (appid, wid), entries in ws_groups.items():
        mod_paths = [str(vf) for _, vf, _ in entries]
        r = _run_vpkmod_bridge("install", appid=appid, workshop_id=wid, mod_paths=mod_paths, timeout=240)
        if not r.get("ok"):
            return {"ok": False, "error": f"直接加载 .vpkmod 失败（工坊 {wid}）：{r.get('error', '未知错误')}"}
        disp = r.get("display_name") or str(wid)
        vpk_path = Path(r.get("vpk_path") or "") if r.get("vpk_path") else _find_workshop_vpk_dir(appid, wid)
        markers = [m for _, _, m in entries if m]
        if markers and vpk_path and not any(_vpk_contains_marker(vpk_path, m) for m in markers):
            return {"ok": False, "error": f"缝合完成但未在 {disp} 中检测到 Mod 资产标记，请检查 Mod 包完整性"}
        new_workshops[str(wid)] = {
            "appid": appid,
            "workshop_id": wid,
            "display_name": disp,
            "vpk_path": str(vpk_path) if vpk_path else "",
            "mods": list(dict.fromkeys(n for n, _, _ in entries)),
            "markers": markers,
            "mtime": r.get("mtime", 0),
            "size": r.get("size", 0),
            "installed_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        installed_ws_msgs.append(f"{disp} ({wid})")

    state["enabled_mods"] = selected_vpkmod_names
    state["workshops"] = new_workshops
    save_vpkmod_state(state)

    # 2) Mount standard .vpk / folder mods via gameinfo.gi (or keep gameinfo.gi pure if none)
    base_txt = orig_bk.read_text(encoding="utf-8", errors="replace")
    mount_root = root / "game" / "csgo_starlight_mods"
    insert_lines = []

    for name in std_names:
        src = _cfg.MODS_DIR / name
        if not src.exists():
            continue
        mount_root.mkdir(parents=True, exist_ok=True)
        dst = mount_root / _safe_mount_dirname(name)
        if dst.exists():
            shutil.rmtree(dst, ignore_errors=True)
        dst.mkdir(parents=True, exist_ok=True)
        pak_out = dst / "pak01_dir.vpk"

        if src.is_file():
            if src.read_bytes()[:4] != VPK_MAGIC:
                return {"ok": False, "error": f"{src.name} 不是标准 CS2 VPK 文件，已阻止挂载防止游戏闪退"}
            shutil.copy2(src, pak_out)
        else:
            copied_valid = False
            for item in src.rglob("*"):
                if item.is_file():
                    rel = item.relative_to(src)
                    (dst / rel.parent).mkdir(parents=True, exist_ok=True)
                    shutil.copy2(item, dst / rel)
                    if item.suffix.lower() == ".vpk" and item.read_bytes()[:4] == VPK_MAGIC:
                        copied_valid = True
            if not copied_valid and not (pak_out.exists() and pak_out.read_bytes()[:4] == VPK_MAGIC):
                return {"ok": False, "error": f"{name} 目录内未找到标准 VPK 或 .vpkmod，已阻止挂载"}

        if not (pak_out.exists() and pak_out.read_bytes()[:4] == VPK_MAGIC):
            return {"ok": False, "error": f"{name} 生成的 pak01_dir.vpk 校验未通过，已阻止写入 gameinfo.gi"}

        rel_game = f"csgo_starlight_mods/{dst.name}"
        insert_lines.append(f"\t\t\tGame\t{rel_game}\t// STARLIGHT_MOD:{name}")

    if insert_lines:
        block = "\n".join(insert_lines) + "\n"
        new_txt, n = re.subn(r"(\t+Game\t+csgo\r?\n)", block + r"\1", base_txt, count=1)
        if n == 0:
            return {"ok": False, "error": "未能定位 gameinfo.gi 中的 SearchPaths，已放弃修改"}
        set_readonly(gi, False)
        gi.write_text(new_txt, encoding="utf-8")
    else:
        shutil.copy2(orig_bk, gi)

    parts = []
    if selected_vpkmod_names:
        parts.append(f"已直接缝合加载 {len(selected_vpkmod_names)} 个 .vpkmod（目标：{'、'.join(installed_ws_msgs)}）")
    if insert_lines:
        parts.append(f"已挂载 {len(insert_lines)} 个标准 VPK")
    if not parts:
        return {"ok": True, "msg": "未选中有效 Mod，已保持纯净模式"}
    return {"ok": True, "msg": "；".join(parts) + "，直接启动 CS2 即可使用"}


def check_and_reapply_vpkmods(force: bool = False) -> dict:
    """Auto-heal enabled .vpkmod entries if Steam Workshop updated and wiped them."""
    if _is_cs2_running():
        return {"ok": True, "skipped": "cs2_running", "msg": "CS2 运行中，暂不自动重装"}
    state = load_vpkmod_state()
    enabled = list(state.get("enabled_mods") or [])
    if not enabled:
        return {"ok": True, "skipped": "no_enabled", "msg": "当前无启用的 .vpkmod"}
    if not force and not state.get("auto_reapply", True):
        return {"ok": True, "skipped": "disabled", "msg": "已关闭自动守护"}

    need = force
    if not need:
        for wid_str, info in (state.get("workshops") or {}).items():
            vp = Path(info.get("vpk_path") or "") if info.get("vpk_path") else None
            markers = info.get("markers") or []
            if vp and markers and vp.is_file():
                if not any(_vpk_contains_marker(vp, m) for m in markers):
                    need = True
                    break
    if not need:
        return {"ok": True, "reapplied": False, "msg": "所有已启用 Mod 均保持生效"}
    res = apply_cs2_mods(enabled, pure_mode=False)
    res["reapplied"] = bool(res.get("ok"))
    return res


def ensure_cs2_gsi_config(port: int = 18766) -> dict:
    """Write Valve official CS2 Game State Integration cfg so hub detects in-game state safely."""
    try:
        cs2_root = get_cs2_root()
        cfg_dir = cs2_root / "game" / "csgo" / "cfg"
        if not cfg_dir.exists():
            return {"ok": False, "written": False, "reason": "cs2_cfg_dir_missing"}
        gsi_file = cfg_dir / "gamestate_integration_starlight.cfg"
        uri = "http" + f"://127.0.0.1:{port}/api/cs2/gsi"
        content = (
            '"Starlight FPS Hub GSI"\n'
            '{\n'
            f'    "uri" "{uri}"\n'
            '    "timeout" "5.0"\n'
            '    "buffer"  "0.1"\n'
            '    "throttle" "0.2"\n'
            '    "heartbeat" "5.0"\n'
            '    "data"\n'
            '    {\n'
            '        "provider" "1"\n'
            '        "map"      "1"\n'
            '        "player_id" "1"\n'
            '    }\n'
            '}\n'
        )
        if gsi_file.exists() and gsi_file.read_text(encoding="utf-8", errors="replace") == content:
            return {"ok": True, "written": False, "path": str(gsi_file)}
        gsi_file.write_text(content, encoding="utf-8")
        return {"ok": True, "written": True, "path": str(gsi_file)}
    except Exception as e:
        return {"ok": False, "written": False, "error": str(e)}


def _allowed_cs2_cfg_entries() -> list:
    entries, seen = [], set()
    sys_skip = re.compile(r"^(gamemode_|server|perftest|config_default|valve|listenserver|controller|trustedlaunch)", re.I)
    def add_item(p: Path, label: str, group: str):
        rp = str(p.resolve()) if p.exists() else str(p)
        k = rp.lower()
        if k in seen or not p.is_file():
            return
        seen.add(k)
        st = p.stat()
        entries.append({"label": label, "group": group, "path": rp, "size": st.st_size, "mtime": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")})
    d = get_cs2_root() / "game" / "csgo" / "cfg"
    if d.exists():
        if (d / "autoexec.cfg").exists():
            add_item(d / "autoexec.cfg", "autoexec.cfg (主配置)", "CS2 游戏目录")
        for f in sorted(d.rglob("*.cfg")):
            if f.name.lower() != "autoexec.cfg" and not sys_skip.match(f.name):
                add_item(f, f.relative_to(d).as_posix(), "CS2 游戏目录")
    roots = list(getattr(_cfg, "_detect_steam_roots", lambda: [])())
    ufs = ("cs2_video.txt", "cs2_user_keys_0_slot0.vcfg", "cs2_user_convars_0_slot0.vcfg")
    best, best_t = None, -1.0
    for sr in roots:
        ud = Path(sr) / "userdata"
        if not ud.exists(): continue
        for acc in ud.iterdir():
            lc = acc / "730" / "local" / "cfg"
            if not lc.exists(): continue
            for uf in ufs:
                fp = lc / uf
                if fp.is_file() and fp.stat().st_mtime > best_t:
                    best_t, best = fp.stat().st_mtime, (acc.name, lc)
    if best:
        for uf in ufs:
            add_item(best[1] / uf, f"{uf} (账号 {best[0]})", "Steam 本地配置")
        rem = best[1].parent.parent / "remote"
        for rf in ("cs2_user_keys.vcfg", "cs2_user_convars.vcfg"):
            add_item(rem / rf, f"{rf} (云存档 {best[0]})", "Steam 云存档")
    return entries

def list_cs2_cfgs() -> list:
    return _allowed_cs2_cfg_entries()

def read_cs2_cfg(path_str: str) -> dict:
    allowed = {c["path"].lower(): c for c in _allowed_cs2_cfg_entries()}
    k = str(Path(path_str).resolve()).lower() if path_str else ""
    if k not in allowed:
        return {"ok": False, "error": "该文件不在 CS2 CFG 白名单目录内"}
    return {"ok": True, "item": allowed[k], "content": Path(allowed[k]["path"]).read_text(encoding="utf-8", errors="replace")}

def _check_cs2_mouse_axis_safe(filename: str, content: str) -> str | None:
    fn = filename.lower()
    if fn.endswith(".cfg"):
        for m in re.finditer(r'^\s*bind\s+"?(mouse_x|mouse_y)"?\s+"?([^"\r\n]+)"?', content, flags=re.MULTILINE | re.IGNORECASE):
            axis = m.group(1).lower()
            val = m.group(2).strip().lower()
            expected = "yaw" if axis == "mouse_x" else "pitch"
            if val != expected:
                return f"安全拦截：{axis} 只允许绑定纯 {expected}，检测到「{m.group(2).strip()}」"
    elif "user_keys" in fn and fn.endswith(".vcfg"):
        for m in re.finditer(r'"(MOUSE_X|MOUSE_Y)"\s+"([^"]*)"', content, flags=re.IGNORECASE):
            axis = m.group(1).upper()
            val = m.group(2).strip().lower()
            expected = "yaw" if axis == "MOUSE_X" else "pitch"
            if val != expected:
                return f"安全拦截：{axis} 只允许绑定纯 {expected}，检测到「{m.group(2).strip()}」"
    return None


def save_cs2_cfg(path_str: str, content: str) -> dict:
    allowed = {c["path"].lower(): c for c in _allowed_cs2_cfg_entries()}
    k = str(Path(path_str).resolve()).lower() if path_str else ""
    if k not in allowed:
        return {"ok": False, "error": "该文件不在 CS2 CFG 白名单目录内，已拒绝写入"}
    p = Path(allowed[k]["path"])
    return save_cfg_text(p, content)


def save_cfg_text(p, content, baseline=None):
    if not isinstance(content, str):
        return {"ok": False, "error": "配置格式错误"}
    err = _check_cs2_mouse_axis_safe(p.name, content)
    if err:
        return {"ok": False, "error": err}
    try:
        with _cloud_lock:
            if baseline is None and p.exists():
                baseline = p.read_bytes()
            folder = "cs2_autoexec" if p.name.lower() == "autoexec.cfg" else "cs2_cfg"
            _settings.commit({p: (baseline, content.encode("utf-8"))}, folder)
        return {"ok": True, "msg": f"已备份并保存：{p.name}"}
    except (OSError, ValueError):
        return {"ok": False, "error": "写入或校验失败，请检查文件权限与外部修改"}


PREFERRED_STEAM_ACCOUNT = ""


def list_cs2_steam_accounts() -> list:
    roots = list(getattr(_cfg, "_detect_steam_roots", lambda: [])())
    seen = set()
    accounts = []
    for sr in roots:
        ud = Path(sr) / "userdata"
        if not ud.exists():
            continue
        for acc in ud.iterdir():
            u730 = acc / "730"
            if not u730.is_dir():
                continue
            key = str(u730.resolve()).lower()
            if key in seen:
                continue
            seen.add(key)
            conv = u730 / "remote" / "cs2_user_convars.vcfg"
            vid = u730 / "local" / "cfg" / "cs2_video.txt"
            if conv.is_file() or vid.is_file():
                mtime = max(
                    conv.stat().st_mtime if conv.is_file() else 0.0,
                    vid.stat().st_mtime if vid.is_file() else 0.0,
                )
                accounts.append((acc.name, u730, mtime))
    accounts.sort(key=lambda x: (x[0] == PREFERRED_STEAM_ACCOUNT, x[2]), reverse=True)
    return accounts


def _find_cs2_cloud_account_dir(account_id: str | None = None):
    accounts = list_cs2_steam_accounts()
    if account_id:
        for aid, u730, _ in accounts:
            if aid == str(account_id):
                return (aid, u730)
        return None
    if accounts:
        return (accounts[0][0], accounts[0][1])
    return None


CS2_VIDEO_META = {
    "setting.defaultres": ("分辨率宽度", "分辨率与显示"),
    "setting.defaultresheight": ("分辨率高度", "分辨率与显示"),
    "setting.aspectratiomode": ("纵横比模式 (0=4:3, 1=16:9, 2=16:10)", "分辨率与显示"),
    "setting.fullscreen": ("全屏模式 (0=窗口/无边, 1=独占全屏)", "分辨率与显示"),
    "setting.nowindowborder": ("无边框窗口 (0=有边, 1=无边)", "分辨率与显示"),
    "setting.coop_fullscreen": ("全屏窗口化 (0=关, 1=开)", "分辨率与显示"),
    "setting.fullscreen_min_on_focus_loss": ("切屏自动最小化 (0=关, 1=开)", "分辨率与显示"),
    "setting.refreshrate_numerator": ("刷新率分子 (0=自动)", "分辨率与显示"),
    "setting.refreshrate_denominator": ("刷新率分母 (0=自动)", "分辨率与显示"),
    "setting.monitor_index": ("显示器编号", "分辨率与显示"),
    "setting.high_dpi": ("高 DPI 缩放", "分辨率与显示"),
    "setting.mat_vsync": ("垂直同步 V-Sync (0=关, 1=开)", "帧率与延迟"),
    "setting.r_low_latency": ("NVIDIA Reflex 低延迟 (0=关, 1=开, 2=开+增强)", "帧率与延迟"),
    "setting.videocfg_fsr_detail": ("FSR 超分辨率 (0=关/最高画质, 1=极高, 2=均衡, 3=性能)", "帧率与延迟"),
    "setting.msaa_samples": ("多重采样抗锯齿 MSAA (0=关, 2=2x, 4=4x, 8=8x)", "画质与特效"),
    "setting.r_csgo_cmaa_enable": ("CMAA2 抗锯齿 (0=关, 1=开)", "画质与特效"),
    "setting.videocfg_shadow_quality": ("全局阴影效果 (0=低, 1=中, 2=高, 3=极高)", "画质与特效"),
    "setting.videocfg_dynamic_shadows": ("动态阴影 (0=仅太阳, 1=全部)", "画质与特效"),
    "setting.videocfg_texture_detail": ("模型/贴图细节 (0=低, 1=中, 2=高)", "画质与特效"),
    "setting.r_texturefilteringquality": ("贴图过滤模式 (0=双线性, 1=三线性, 2=2x, 3=4x, 4=8x, 5=16x)", "画质与特效"),
    "setting.shaderquality": ("光影细节 Shader (0=低, 1=高)", "画质与特效"),
    "setting.videocfg_particle_detail": ("粒子细节 (0=低, 1=中, 2=高, 3=极高)", "画质与特效"),
    "setting.videocfg_ao_detail": ("环境光遮蔽 AO (0=关, 1=中, 2=高)", "画质与特效"),
    "setting.videocfg_hdr_detail": ("高动态范围 HDR (3=性能, -1=品质)", "画质与特效"),
    "setting.videocfg_parallax_detail": ("视差贴图细节 (0=关, 1=开)", "画质与特效"),
    "setting.cpu_level": ("CPU 性能档位 (0-3)", "底层引擎"),
    "setting.gpu_level": ("GPU 性能档位 (0-3)", "底层引擎"),
    "setting.gpu_mem_level": ("显存档位 (0-3)", "底层引擎"),
    "setting.knowndevice": ("已知显卡标记", "底层引擎"),
    "Autoconfig": ("自动画质配置等级", "底层引擎"),
    "Version": ("视频配置版本号", "底层引擎"),
    "VendorID": ("显卡厂商 ID", "底层引擎"),
    "DeviceID": ("显卡设备 ID", "底层引擎"),
}


def _classify_cs2_convar(k: str) -> str:
    kl = k.lower()
    if "crosshair" in kl or "sniper" in kl:
        return "准星与狙击"
    if any(w in kl for w in ("sens", "mouse", "m_", "zoom", "duck", "speed", "option_", "joy", "silencer", "buy", "loadout", "lefthand", "viewmodel")):
        return "手感与操控"
    if any(w in kl for w in ("radar", "hud", "telemetry", "spec_", "avatar", "ping", "build_info", "showfps")):
        return "HUD 与雷达"
    if any(w in kl for w in ("snd_", "voice", "volume", "audio", "voip", "mute")):
        return "音频与语音"
    if any(w in kl for w in ("fps", "r_", "mat_", "net_", "rate", "cl_interp", "cl_predict", "buffer", "cam_", "c_")):
        return "网络与画面"
    return "其他参数"


def get_cs2_cloud_settings(account_id: str | None = None) -> dict:
    found = _find_cs2_cloud_account_dir(account_id)
    if not found:
        return {"ok": False, "error": "未找到 Steam CS2 云存档目录"}
    acc_id, u730 = found
    convars = _settings.read_pairs(u730 / "remote" / "cs2_user_convars.vcfg", "convars")
    bmap = _settings.read_pairs(u730 / "remote" / "cs2_user_keys.vcfg", "bindings")
    video_path = u730 / "local" / "cfg" / "cs2_video.txt"
    machine_path = u730 / "local" / "cfg" / "cs2_machine_convars.vcfg"
    video_raw = _settings.read_pairs(video_path, "video.cfg")
    machine_raw = _settings.read_pairs(machine_path, "convars")

    video_all = []
    for k, v in video_raw.items():
        label, group = CS2_VIDEO_META.get(k, (k, "其他视频项"))
        video_all.append({"key": k, "value": v, "label": label, "group": group})

    CS2_CONVAR_LABELS = {
        "sensitivity": "鼠标灵敏度",
        "zoom_sensitivity_ratio": "狙击开镜灵敏度倍率",
        "cl_crosshairstyle": "准星风格 (4=经典静态)",
        "cl_crosshairsize": "准星线长度",
        "cl_crosshairthickness": "准星线粗细",
        "cl_crosshairgap": "准星中心间隙",
        "cl_crosshair_gap": "准星中心间隙",
        "cl_crosshairalpha": "准星透明度 (0-255)",
        "cl_crosshairdot": "准星中心点",
        "cl_crosshair_t": "T 字形准星",
        "cl_crosshair_drawoutline": "准星黑色描边开关",
        "cl_crosshair_outlinethickness": "准星描边厚度",
        "cl_crosshair_recoil": "准星跟随压枪弹道",
        "cl_crosshaircolor": "准星预设色 (5=自定义RGB)",
        "cl_crosshaircolor_r": "准星颜色 R",
        "cl_crosshaircolor_g": "准星颜色 G",
        "cl_crosshaircolor_b": "准星颜色 B",
        "cl_crosshair_sniper_width": "狙击开镜十字线宽",
        "cl_prefer_lefthanded": "默认左手持枪",
        "viewmodel_fov": "持枪视野 FOV (54-68)",
        "viewmodel_offset_x": "持枪左右偏移 X",
        "viewmodel_offset_y": "持枪前后偏移 Y",
        "viewmodel_offset_z": "持枪上下偏移 Z",
        "option_duck_method": "蹲下方式 (false=长按, true=切换)",
        "option_speed_method": "静步方式 (false=长按, true=切换)",
        "cl_silencer_mode": "右键卸消音 (0=禁用防误触)",
        "cl_sniper_auto_rezoom": "狙击开枪后自动重开镜",
        "cl_showloadout": "常驻显示右下角装备栏",
        "cl_use_opens_buy_menu": "按 E 打开购买菜单",
        "con_enable": "启用开发者控制台 (~)",
        "cl_radar_always_centered": "雷达始终以自己为中心",
        "cl_radar_scale": "雷达地图缩放比例",
        "cl_radar_rotate": "雷达随视角旋转",
        "cl_hud_radar_scale": "雷达框体大小",
        "cl_hud_color": "HUD 主题颜色编号",
        "r_drawtracers_firstperson": "第一人称子弹曳光",
        "r_show_build_info": "左下角游戏版本水印",
        "fps_max": "对局最高帧率上限 (0=不限)",
        "fps_max_ui": "主菜单帧率上限",
        "volume": "游戏主音量 (0-1)",
        "snd_voipvolume": "队友语音音量",
        "snd_mute_losefocus": "切屏后台静音",
        "cl_net_buffer_ticks": "网络平滑缓冲帧 (0=最低延迟)",
        "cl_hud_telemetry_frametime_show": "显示帧时间/FPS 监控",
        "cl_hud_telemetry_ping_show": "显示延迟 Ping 监控",
        "cl_hud_telemetry_net_misdelivery_show": "显示丢包率监控",
    }
    convars_all = [
        {"key": k, "value": v, "label": CS2_CONVAR_LABELS.get(k.lower(), ""), "group": _classify_cs2_convar(k)}
        for k, v in sorted(convars.items(), key=lambda x: x[0].lower())
    ]
    machine_all = [
        {"key": k, "value": v, "label": CS2_CONVAR_LABELS.get(k.lower(), ""), "group": _classify_cs2_convar(k)}
        for k, v in sorted(machine_raw.items(), key=lambda x: x[0].lower())
    ]

    return {
        "ok": True,
        "account_id": acc_id,
        "accounts": [a[0] for a in list_cs2_steam_accounts()],
        "convars": convars,
        "convars_all": convars_all,
        "video": video_raw,
        "video_all": video_all,
        "machine_convars": machine_raw,
        "machine_convars_all": machine_all,
        "bindings": [{"key": k, "cmd": v} for k, v in bmap.items()],
        "paths": {
            "remote_convars": str(u730 / "remote" / "cs2_user_convars.vcfg"),
            "remote_keys": str(u730 / "remote" / "cs2_user_keys.vcfg"),
            "video": str(video_path),
            "machine_convars": str(machine_path),
        },
    }


_cloud_lock = threading.RLock()
_axes = {"mouse_x": "yaw", "mouse_y": "pitch"}
_protected = {"mouse1", "z", *_axes}


def _clean_pairs(values):
    if not isinstance(values, dict):
        raise ValueError("配置项格式错误")
    result = {}
    for key, value in values.items():
        k, v = str(key).strip(), str(value).strip()
        if (not k or not isinstance(key, str) or value is None or re.search(r'["\r\n\0]', k)
                or not re.fullmatch(r'(?:[^"\\\r\n\0]|\\[^\r\n\0])*', v)):
            raise ValueError("配置项含非法引号或换行，已中止写入")
        result[k] = v
    return result


def _binding_edits(payload):
    bindings = payload.get("bindings")
    if not isinstance(bindings, list) or not bindings:
        raise ValueError("拒绝写入空键位表，避免清空现有 CS2 键位")
    removed = payload.get("deleted_keys", [])
    if not isinstance(removed, list) or not all(isinstance(k, str) for k in removed):
        raise ValueError("删除键位列表格式错误")
    deleted = {k.strip().lower() for k in removed} - _protected
    updates = {}
    seen = set()
    for item in bindings:
        if not isinstance(item, dict) or not isinstance(item.get("key"), str):
            raise ValueError("键位格式错误")
        k, v = next(iter(_clean_pairs({item.get("key", ""): item.get("cmd", "")}).items()))
        key = k.lower()
        if key in seen or key in deleted:
            raise ValueError("存在重复或同时删除的键位，请检查键位表")
        seen.add(key)
        if key in _axes and v.lower() != _axes[key]:
            raise ValueError(f"安全拦截：{key} 只允许绑定纯 {_axes[key]}")
        if key in ("mouse1", "z"):
            continue  # Preserve each file's original protected commands.
        if not v:
            raise ValueError("键位指令不能为空，请用删除按钮移除")
        updates[k] = v
    return updates, deleted


def _save_cloud(payload, u730):
    local = u730 / "local" / "cfg"
    remote = u730 / "remote"
    changes = {}
    summary = []
    groups = [
        ("convars", "云端+本地参数", "convars", [remote / "cs2_user_convars.vcfg", local / "cs2_user_convars_0_slot0.vcfg"]),
        ("video", "视频设置", "video.cfg", [local / "cs2_video.txt"]),
        ("machine_convars", "本机参数", "convars", [local / "cs2_machine_convars.vcfg"]),
    ]
    for field, label, section, files in groups:
        if not payload.get(field):
            continue
        edits = _clean_pairs(payload[field])
        for path in files:
            original = path.read_bytes()
            text = _settings.update_section(original.decode(), section, edits)
            changes[path] = original, text.encode()
        summary.append(f"{label}({len(edits)}项)")

    if "bindings" in payload or payload.get("deleted_keys"):
        updates, deleted = _binding_edits(payload)
        for path in (remote / "cs2_user_keys.vcfg", local / "cs2_user_keys_0_slot0.vcfg"):
            original = path.read_bytes()
            text = original.decode()
            analog = _settings.section(text, "analogbindings")
            edits = {k: v for k, v in updates.items() if k.lower() not in _axes}
            if analog:
                text = _settings.update_section(text, "analogbindings", {k.upper(): v for k, v in _axes.items()})
            primary = _settings.section(text, "bindings")
            for key, value in _axes.items():
                if not analog or (primary and re.search(rf'^[ \t]*"{key}"', primary['body'], re.I | re.M)):
                    edits[key.upper()] = value
            text = _settings.update_section(text, "bindings", edits, deleted)
            if _check_cs2_mouse_axis_safe(path.name, text):
                raise ValueError("鼠标轴绑定异常，已中止写入")
            changes[path] = original, text.encode()
        summary.append(f"云端+本地键位（删除 {len(deleted)} 项，保留 MOUSE1、Z 和鼠标轴）")

    _settings.commit(changes, "cs2_cloud")
    return {"ok": True, "msg": "已保存 " + ("、".join(summary) or "无改动")}


def _cloud_action(payload, direction):
    with _cloud_lock:
        if _is_cs2_running():
            return {"ok": False, "error": "检测到 CS2 正在运行，请先关闭游戏再修改云存档，防止退出时被覆盖"}
        found = _find_cs2_cloud_account_dir(payload.get("account_id"))
        if not found:
            return {"ok": False, "error": "未找到指定 Steam CS2 存档目录"}
        _, u730 = found
        try:
            if direction == "save":
                return _save_cloud(payload, u730)
            ae = get_cs2_root() / "game" / "csgo" / "cfg" / "autoexec.cfg"
            original = ae.read_bytes() if ae.is_file() else None
            raw = original or b""
            text = raw.decode("utf-8-sig")
            if direction == "export":
                user = _settings.read_pairs(u730 / "remote" / "cs2_user_convars.vcfg", "convars")
                if not user:
                    raise ValueError("未找到云端参数，已中止导出")
                machine = _settings.read_pairs(u730 / "local" / "cfg" / "cs2_machine_convars.vcfg", "convars")
                output, count = _settings.make_autoexec(text, {**machine, **user})
                encoding = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
                _settings.commit({ae: (original, output.encode(encoding))}, "cs2_autoexec")
                return {"ok": True, "msg": f"已导出 {count} 项到 autoexec.cfg", "count": count}
            if direction == "import":
                edits = _settings.parse_commands(text)
                if not edits:
                    raise ValueError("autoexec.cfg 中未找到可导入的数值或开关")
                user = _settings.read_pairs(u730 / "remote" / "cs2_user_convars.vcfg", "convars")
                machine = _settings.read_pairs(u730 / "local" / "cfg" / "cs2_machine_convars.vcfg", "convars")
                local_keys = {k.lower() for k in machine} - {k.lower() for k in user}
                result = _save_cloud({
                    "convars": {k: v for k, v in edits.items() if k not in local_keys},
                    "machine_convars": {k: v for k, v in edits.items() if k in local_keys},
                }, u730)
                return {**result, "count": len(edits)}
            raise ValueError("请选择导入或导出")
        except UnicodeError:
            return {"ok": False, "error": "无法读取 UTF-8 配置，已中止写入"}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except OSError:
            return {"ok": False, "error": "读写配置失败，请检查文件是否齐全、只读或被占用"}


def save_cs2_cloud_settings(payload: dict) -> dict:
    return _cloud_action(payload, "save")


def sync_cs2_autoexec(payload: dict) -> dict:
    direction = payload.get("direction")
    if direction not in ("export", "import"):
        return {"ok": False, "error": "请选择导入或导出"}
    return _cloud_action(payload, direction)
