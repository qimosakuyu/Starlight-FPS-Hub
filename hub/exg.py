"""EXG server list, live meta, maps, A2S query, batch query and wheels."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import socket
import ssl
import threading
import time
import urllib.request
from datetime import datetime

from . import config as _cfg
from .cs2 import get_cs2_root
from .config import (
    EXG_CONFIG_JSON,
    EXG_DIR,
    EXG_SERVER_JSON,
    backup_file,
    load_hub_cfg,
    save_hub_cfg,
    update_config,
)

_BATCH_QUERY_LOCK = threading.Lock()


def _base_dir():
    return _cfg.BASE_DIR


def _read_cstr(data: bytes, offset: int):
    end = data.find(b"\x00", offset)
    if end == -1:
        return "", len(data)
    return data[offset:end].decode("utf-8", errors="replace"), end + 1


def query_a2s(ip: str, port: int, timeout: float = 0.85) -> dict:
    payload = b"\xff\xff\xff\xffTSource Engine Query\x00"
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    t0 = time.perf_counter()
    try:
        sock.sendto(payload, (ip, int(port)))
        resp, _ = sock.recvfrom(4096)
        if len(resp) >= 9 and resp[4] == 0x41:
            challenge = resp[5:9]
            t0 = time.perf_counter()
            sock.sendto(payload + challenge, (ip, int(port)))
            resp, _ = sock.recvfrom(4096)
        ping_ms = int((time.perf_counter() - t0) * 1000)
        if len(resp) < 6 or resp[4] != 0x49:
            return {"ok": False, "error": "非标准A2S响应"}
        pos = 6
        name, pos = _read_cstr(resp, pos)
        map_name, pos = _read_cstr(resp, pos)
        _, pos = _read_cstr(resp, pos)
        _, pos = _read_cstr(resp, pos)
        pos += 2
        if pos + 2 >= len(resp):
            return {"ok": False, "error": "A2S响应包截断"}
        players = resp[pos]
        max_players = resp[pos + 1]
        bots = resp[pos + 2]
        if max_players <= 0:
            return {"ok": False, "error": "A2S最大人数无效(0)"}
        return {
            "ok": True,
            "name": name,
            "map": map_name,
            "players": players,
            "max_players": max_players,
            "bots": bots,
            "ping_ms": ping_ms,
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}
    finally:
        sock.close()



EXG_LIVE_CACHE = _cfg.BASE_DIR / "exg_live_cache.json"
EXG_API_9000 = "https://list.darkrp.cn:9000"
EXG_API_6514 = "https://list.darkrp.cn:6514"


def _exg_get_json(url: str, timeout: float = 4.5):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers={"User-Agent": "Dart/3.0"})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def get_exg_live_meta() -> dict:
    people = {}
    notices = []
    err = ""
    try:
        people = _exg_get_json(EXG_API_6514 + "/PublicApi/PeopleCount", timeout=4.0)
    except Exception as e:
        err = str(e)
    try:
        raw_n = _exg_get_json(EXG_API_6514 + "/PublicApi/GlobalNotifications", timeout=4.5)
        if isinstance(raw_n, list):
            for it in raw_n[:6]:
                notices.append({
                    "title": it.get("Title", ""),
                    "text": it.get("Text", ""),
                    "time": str(it.get("Time", ""))[:10],
                })
    except Exception as e:
        if not err:
            err = str(e)
    return {"ok": bool(people or notices), "people": people, "notices": notices, "error": err}


def get_exg_maps() -> dict:
    try:
        raw = _exg_get_json(EXG_API_9000 + "/ServerList/CurrentCs2MapStatus", timeout=6.0)
        maps = []
        if isinstance(raw, list):
            for m in raw:
                maps.append({
                    "name": m.get("Name", ""),
                    "cn": m.get("CnName", ""),
                    "workshop_id": m.get("WorkshopId", 0),
                    "last_run": str(m.get("LastRun", ""))[:16].replace("T", " "),
                    "cd_min": m.get("CooldownMinute", 0),
                    "allow": bool(m.get("Allow", True)),
                    "tag": m.get("ZeTagStr", ""),
                    "diff": m.get("DifficultyName", ""),
                })
        return {"ok": True, "count": len(maps), "maps": maps}
    except Exception as e:
        return {"ok": False, "count": 0, "maps": [], "error": str(e)}


def load_exg_servers() -> dict:
    cfg = load_hub_cfg()
    favs = set(cfg.get("favorites") or [])
    out = []
    updated = ""
    source = "local"
    server_entries = []
    try:
        live_list = _exg_get_json(EXG_API_9000 + "/ServerList/CurrentStatus", timeout=4.5)
        if isinstance(live_list, list) and live_list:
            server_entries = live_list
            updated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            source = "live"
            try:
                EXG_LIVE_CACHE.write_text(
                    json.dumps({"lastUpdateTime": updated, "serverList": live_list}, ensure_ascii=False),
                    encoding="utf-8",
                )
            except Exception:
                pass
    except Exception:
        pass

    if not server_entries:
        for cand in (EXG_LIVE_CACHE, EXG_SERVER_JSON):
            if cand.exists():
                try:
                    raw = json.loads(cand.read_text(encoding="utf-8"))
                    updated = raw.get("lastUpdateTime", "")
                    server_entries = raw.get("serverList", [])
                    if server_entries:
                        break
                except Exception:
                    pass

    if server_entries:
        try:
            for entry in server_entries:
                sv = entry.get("Server") or {}
                st = entry.get("Status") or {}
                sid = sv.get("Id") or f"{sv.get('Ip')}:{sv.get('Port')}"
                out.append({
                    "id": sid,
                    "name": sv.get("DisplayNameCN") or sv.get("DisplayName") or "",
                    "ip": sv.get("Ip", ""),
                    "port": sv.get("Port", 27015),
                    "region": sv.get("Region", ""),
                    "category": sv.get("Category", "cs2"),
                    "map": st.get("Map", ""),
                    "map_cn": st.get("MapDisplayName", ""),
                    "difficulty": st.get("MapDifficulty", ""),
                    "workshop_id": st.get("MapWorkshopId") or sv.get("WorkshopId") or 0,
                    "players": st.get("CurrentPlayers", 0),
                    "max_players": st.get("MaxPlayers", 64),
                    "full_title": st.get("FullTitle", ""),
                    "favorite": sid in favs,
                    "custom": False,
                })
        except Exception as e:
            return {"ok": False, "servers": [], "updated": "", "error": str(e)}

    for cs in cfg.get("custom_servers") or []:
        sid = cs.get("id") or f"{cs.get('ip')}:{cs.get('port')}"
        out.append({
            "id": sid,
            "name": cs.get("name") or sid,
            "ip": cs.get("ip", ""),
            "port": int(cs.get("port", 27015)),
            "region": cs.get("region") or "自定义",
            "category": "cs2",
            "map": "",
            "map_cn": "",
            "difficulty": "",
            "workshop_id": 0,
            "players": 0,
            "max_players": 64,
            "full_title": "",
            "favorite": sid in favs,
            "custom": True,
        })

    out.sort(key=lambda x: (0 if x.get("favorite") else 1))
    return {"ok": True, "servers": out, "updated": updated, "source": source}


def batch_query_servers(servers: list) -> dict:
    if not _BATCH_QUERY_LOCK.acquire(blocking=False):
        return {"ok": False, "_busy": True, "error": "已有批量测速正在进行，请稍候"}
    try:
        targets = [s for s in servers if s.get("ip")]
        results = {}
        max_workers = 10
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            it = iter(targets)
            in_flight = {}
            for _ in range(min(max_workers, len(targets))):
                s = next(it, None)
                if s is not None:
                    in_flight[pool.submit(query_a2s, s["ip"], s["port"], 1.3)] = s["id"]
            while in_flight:
                done = next(as_completed(list(in_flight.keys())))
                sid = in_flight.pop(done)
                try:
                    results[sid] = done.result()
                except Exception as e:
                    results[sid] = {"ok": False, "error": str(e)}
                nxt = next(it, None)
                if nxt is not None:
                    in_flight[pool.submit(query_a2s, nxt["ip"], nxt["port"], 1.3)] = nxt["id"]
        return {"ok": True, "results": results}
    finally:
        _BATCH_QUERY_LOCK.release()


def toggle_favorite_server(sid: str) -> dict:
    def _mut(cfg):
        favs = set(cfg.get("favorites") or [])
        if sid in favs:
            favs.remove(sid)
        else:
            favs.add(sid)
        cfg["favorites"] = sorted(favs)
    cfg = update_config(_mut)
    return {"ok": True, "favorites": cfg["favorites"]}


def add_custom_server(name: str, ip: str, port: int, region: str = "自定义") -> dict:
    ip = ip.strip()
    if not ip:
        return {"ok": False, "error": "服务器 IP 不能为空"}
    sid = f"custom_{ip}_{int(port)}"
    entry = {"id": sid, "name": (name or f"{ip}:{port}").strip(), "ip": ip, "port": int(port), "region": region or "自定义"}
    def _mut(cfg):
        csl = [x for x in (cfg.get("custom_servers") or []) if x.get("id") != sid]
        csl.append(entry)
        cfg["custom_servers"] = csl
    update_config(_mut)
    return {"ok": True, "msg": f"已添加服务器：{name or ip}"}


def list_exg_wheels() -> dict:
    wdir = get_cs2_root() / "game" / "csgo" / "cfg" / "exgtools"
    if not wdir.exists():
        return {"ok": False, "dir": str(wdir), "files": []}
    files = []
    for f in sorted(wdir.glob("*.cfg")):
        try:
            content = f.read_text(encoding="utf-8", errors="replace")
        except Exception:
            content = ""
        files.append({"name": f.name, "content": content})
    return {"ok": True, "dir": str(wdir), "files": files}


def save_exg_wheel(name: str, content: str) -> dict:
    if "/" in name or "\\" in name or not name.endswith(".cfg"):
        return {"ok": False, "error": "非法文件名"}
    wdir = get_cs2_root() / "game" / "csgo" / "cfg" / "exgtools"
    wdir.mkdir(parents=True, exist_ok=True)
    target = wdir / name
    backup_file(target, _cfg.BACKUPS_DIR / "exgtools")
    target.write_text(content, encoding="utf-8")
    return {"ok": True, "path": str(target)}


