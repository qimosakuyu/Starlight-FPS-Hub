"""Shared Apex display data. Keep the last complete revision during file edits."""
import json
from pathlib import Path
import re
from threading import Lock

IDS = ("havoc", "r301", "flatline", "r99", "nemesis", "car", "volt", "devotion",
       "spitfire", "alternator", "hemlok", "prowler", "rampage", "lstar", "re45", "p2020_akimbo")


def _validate(data):
    if not isinstance(data, dict) or set(data) != set(IDS):
        raise ValueError("Apex 轨迹表须含完整的 16 项")
    for key, row in data.items():
        if not isinstance(row, dict):
            raise ValueError(key)
        for field in ("name", "short", "hotkey", "color"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(field)
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", row["color"]) or not re.fullmatch(r"Alt\+[0-9A-Z]", row["hotkey"]):
            raise ValueError(key)
        if not isinstance(row.get("aliases"), list) or not all(isinstance(a, str) and a for a in row["aliases"]):
            raise ValueError(key)
        for field, minimum in (("rpm", 1), ("spinup", 0)):
            if type(row.get(field)) not in (float, int) or not minimum <= row[field] <= 10000:
                raise ValueError(field)
        points = row.get("points")
        if not isinstance(points, list) or not 2 <= len(points) <= 2048 or points[0] != [0, 0]:
            raise ValueError(key)
        for point in points:
            if not isinstance(point, list) or len(point) != 2 or not all(
                type(value) in (float, int) and abs(value) <= 4096 for value in point
            ):
                raise ValueError(key)
    if len({row["hotkey"] for row in data.values()}) != len(IDS):
        raise ValueError("快捷键冲突")


class PatternStore:
    def __init__(self, path):
        self.path = path
        self.lock = Lock()
        self.version = None
        self.data = {}
        self.error = ""

    def read(self):
        with self.lock:
            try:
                stat = self.path.stat()
                version = (stat.st_mtime_ns, stat.st_size)
                if version != self.version:
                    candidate = json.loads(self.path.read_text(encoding="utf-8-sig"))
                    _validate(candidate)
                    self.data = {key: candidate[key] for key in IDS}
                    self.version = version
                self.error = ""
            except (OSError, ValueError, RecursionError):
                self.error = "轨迹文件不可用" + ("，沿用上次有效数据" if self.data else "，请检查 apex_patterns.json")
            return self.data


patterns = PatternStore(Path(__file__).with_suffix(".json"))
