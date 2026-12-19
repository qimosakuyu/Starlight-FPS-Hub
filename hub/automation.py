"""Local dispatch ledger. URLs, extraction codes and comments never enter the ledger."""
import hashlib
import json
import re
import threading
import unicodedata
from datetime import datetime
from urllib.parse import urlsplit, urlunsplit


def normalize_link(link):
    s = str(link or "").strip()
    match = re.fullmatch(r"(https?://\S+)\s+(?:提取码|口令|密码|码)[：:\s]*([a-z0-9]{4,8})", s, re.I)
    if not match:
        return s
    parts = urlsplit(match[1])
    if re.search(r"(^|&)pwd=", parts.query, re.I):
        return match[1]
    return urlunsplit(parts._replace(query=(parts.query + "&" if parts.query else "") + "pwd=" + match[2]))


def link_id(link):
    return hashlib.sha256(normalize_link(link).encode()).hexdigest()


def signature(text):
    value = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"免费鸡蛋|限时免费|反恐精英|csgo|cs2|vpkmod|vpk|mod|皮肤|模组|[\W_]", "", value)


def matches(item, name):
    bv = item.get("bvid", "")
    if bv and bv in name:
        return True
    a, b = signature(item.get("title", "")), signature(name)
    return bool(a and b and (a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a))))


def mark_local(items, root):
    names = []
    if root.is_dir():
        for path in root.iterdir():
            if path.name.startswith("."):
                continue
            if path.is_dir():
                files = [p.stem for p in path.rglob("*") if p.is_file() and p.suffix.lower() in (".vpk", ".vpkmod")]
                if files:
                    names.append(path.name)
                    names.extend(files)
            elif path.suffix.lower() in (".vpk", ".vpkmod"):
                names.append(path.stem)
    for item in items:
        item["in_library"] = any(matches(item, name) for name in names)
    return items


class DispatchQueue:
    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        self.links = {}
        try:
            self.rows = json.loads(path.read_text("utf-8")) if path.exists() else {}
            if not isinstance(self.rows, dict) or not all(
                    isinstance(row, dict) and "state" in row and row.get("id") == key
                    for key, row in self.rows.items()):
                raise ValueError("malformed queue")
        except (ValueError, OSError):
            # Keep a damaged ledger untouched until a successful backup on next write.
            self.rows = {}
            self.needs_backup = True
        for row in self.rows.values():
            if row["state"] in ("queued", "sending"):
                row.update(state="failed", message="上次派发中断，请核对后重试")

    def save(self):
        if getattr(self, "needs_backup", False):
            from shutil import copy2
            copy2(self.path, self.path.with_suffix(datetime.now().strftime(".bak-%Y%m%d-%H%M%S-%f")))
            self.needs_backup = False
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.rows, ensure_ascii=False), encoding="utf-8")
        temp.replace(self.path)

    def snapshot(self):
        with self.lock:
            return [row.copy() for row in reversed(self.rows.values())]

    def enqueue(self, candidates):
        accepted = []
        with self.lock:
            for link, item in candidates:
                key = link_id(link)
                prev = self.rows.get(key, {})
                if prev.get("state") in ("queued", "sending", "sent", "imported") or item.get("in_library"):
                    continue
                self.links[key] = link
                self.rows.pop(key, None)
                self.rows[key] = dict(id=key, title=item.get("title") or "手动派发",
                                      bvid=item.get("bvid", ""), state="queued", sent_at="",
                                      imported=False, attempts=prev.get("attempts", 0), message="")
                accepted.append(key)
            if accepted:
                self.save()
        return accepted

    def dispatch(self, key, send):
        with self.lock:
            row = self.rows[key]
            row.update(state="sending", sent_at=datetime.now().isoformat(timespec="seconds"),
                       attempts=row["attempts"] + 1)
            self.save()
        try:
            result = send(self.links[key])
        except Exception:
            result = {"ok": False, "error": "文析助手派发异常，请检查窗口和坐标"}
        with self.lock:
            if row["state"] == "sending":
                row.update(state="sent" if result.get("ok") else "failed",
                           message=result.get("error", ""))
            if row["state"] != "failed":
                self.links.pop(key, None)
            self.save()
        return result

    def record_import(self, name, success):
        with self.lock:
            hits = [row for row in self.rows.values()
                    if row["state"] in ("sending", "sent") and matches(row, name)]
            if len(hits) == 1:
                hits[0].update(state="imported" if success else "failed", imported=success,
                               message="" if success else "自动入库失败，请核对下载文件")
                self.save()

    def interrupt(self, keys):
        with self.lock:
            for key in keys:
                if self.rows[key]["state"] in ("sending", "queued"):
                    self.rows[key].update(state="failed", message="派发中断，请核对后重试")
            self.save()

def cs2_archive(path, sevenza):
    """Require a recognizable CS2 package. Unknown formats stay in downloads."""
    import subprocess
    import zipfile

    suffix = path.suffix.lower()
    if path.is_dir():
        return any(p.is_file() and p.suffix.lower() in (".vpk", ".vpkmod") for p in path.rglob("*"))
    if suffix in (".vpk", ".vpkmod"):
        return True
    try:
        if suffix == ".zip":
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
        elif suffix in (".7z", ".rar") and sevenza.is_file():
            output = subprocess.run([str(sevenza), "l", "-slt", "-sccUTF-8", "-p-", str(path)],
                                    capture_output=True, timeout=15, stdin=subprocess.DEVNULL)
            if output.returncode:
                return False
            names = [line[7:] for line in output.stdout.decode("utf-8", "replace").splitlines()
                     if line.startswith("Path = ")]
        else:
            return False
        return any(name.lower().endswith((".vpk", ".vpkmod"))
                   for name in names)
    except (OSError, subprocess.SubprocessError, ValueError, zipfile.BadZipFile):
        return False
