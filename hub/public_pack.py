"""Build portable archives from explicit project inputs, never from a recursive copy."""
from datetime import datetime
import hashlib
import io
from pathlib import Path
import re
import zipfile

_ROOT = "Starlight-FPS-Hub/"
_LIST = "免费鸡蛋Mod清单.md"
_RUNTIME = [
    "server.py", "hub_services.py", "asterlink_auto.py", "bili_mod_radar.py",
    "ui/index.html", "hub/apex_patterns.json",
    *("hub/" + x + ".py" for x in (
        "__init__ apex apex_patterns apex_recoil automation config cs2 cs2_settings "
        "display_res exg http_api public_pack reinstall routes_auto routes_exg "
        "routes_games routes_system runtime"
    ).split()),
    *("ui/assets/" + x for x in (
        "core.js apex.js app.css app.js crosshair.js cs2.js exg.js radar-auto.js reinstall.js"
    ).split()),
]
_TOOLS = ["tools/" + x for x in (
    "apex_recoil_overlay.py", "cs2_auto_rgb.pyw", "vpkmod_bridge.ps1", "win_ocr_worker.ps1",
)]
_ASSETS = ["ui/manifest.webmanifest", "starlight.ico", "ui/assets/avatar.ico", "ui/assets/avatar.png"]
_TESTS = ["tests/test_" + x + ".py" for x in (
    "http_contract", "cloud_settings", "apex_increment", "radar", "crosshair", "readonly", "public_pack",
)]
_PRIVATE = re.compile(
    r'(?i)(?:[a-z]:[\\/]+(?:users[\\/]|DSH-|01_游戏)|[a-z]:[\\/]+[^"\r\n]*?\.dsh[\\/]'
    r'|bili[_]credential[.]json|(?:SESSDATA|bili_jct|DedeUserID)\s*=\s*[\w%]{4,}|(?<!\d)7656119\d{10}(?!\d))'
)


def _catalog(text):
    lines = ["# 免费鸡蛋 Mod 清单", ""]
    for block in re.split(r"(?m)^##\s+", text)[1:]:
        match = re.search(r"\bBV[0-9A-Za-z]{10}\b", block)
        if match:
            title = re.split(r"https?://|提取码|分享链接|密码|[|]", block.splitlines()[0], 1)[0].strip()
            title = re.sub(r"[<>\[\]!*]", "", title)
            lines.append(f"- {title} · https://www.bilibili.com/video/{match[0]}/")
    if len(lines) == 2:
        # An already exported catalog only has public links.
        lines.extend(re.findall(r"(?m)^- [^<>\n]*? · https://www\.bilibili\.com/video/BV\w{10}/$", text))
    return "\n".join(lines) + "\n"


def _portable(name, data, account):
    if name.endswith((".png", ".ico", ".exe")):
        return data
    text = data.decode("utf-8-sig").replace("\r\n", "\n")
    if name == _LIST:
        text = _catalog(text)
    elif name == "bili_mod_radar.py":
        text = re.sub(r"(?m)^DANIA_CRED_FILE\s*=.*$", "", text)
        text = re.sub(r"(?ms)^def _load_dania_cookie\(.*?^def get_json\(",
                      'def _load_dania_cookie() -> str:\n    return ""\n\n\ndef get_json(', text)
    elif name == "hub/cs2.py":
        text = re.sub(r'(?m)^PREFERRED_STEAM_ACCOUNT\s*=.*$', 'PREFERRED_STEAM_ACCOUNT = ""', text)
        text = re.sub(r'(?m)^(    roots = list\(getattr\(.*?_detect_steam_roots.*?\)\(\)\)) \+ \[Path.*$', r'\1', text)
        text = re.sub(r'(?im)^\s*r"(?!C:\\Program Files)[a-z]:\\[^"]*pwsh\.exe",\s*$', '', text)
    elif name == "hub/config.py":
        for key, value in {
            "EXG_DIR": 'BASE_DIR / "tools" / "EXG"',
            "ASTERLINK_EXE": 'BASE_DIR / "tools" / "asterlink.exe"',
            "SEVENZA_EXE": 'BASE_DIR / "tools" / "7za.exe"',
            "DEFAULT_CS2_ROOT": 'Path(os.environ.get("ProgramFiles(x86)", "Program Files (x86)")) / "Steam" / "steamapps" / "common" / "Counter-Strike Global Offensive"',
        }.items():
            text = re.sub(rf'(?m)^{key} = .*$', key + ' = ' + value, text)
        text = re.sub(r'(?ms)^    default_dl = \(\n.*?^    \)$', '    default_dl = str(Path.home() / "Downloads")', text)
        text = re.sub(r'(?m)^    return Path\(r"[A-Za-z]:\\.*Global Offensive"\)$', '    return DEFAULT_CS2_ROOT', text)
    elif name == "asterlink_auto.py":
        text = re.sub(r'(?m)^ASTERLINK_EXE = .*$', 'from hub.config import ASTERLINK_EXE', text)
    elif name == "tests/test_http_contract.py":
        text = re.sub(r'"[A-Za-z]:[\\/][^"\r\n]+"', 'str(self.tmp_root)', text)
    elif name == "ui/index.html":
        text = re.sub(r'(?i)\b[a-z]:\\[^"<·\r\n]*', "工具箱目录", text)
    elif name == "重装应急还原.bat":
        text = re.sub(r'(?m)^set "CS2_TARGET=.*$', lambda _: r'set "CS2_TARGET=%ProgramFiles(x86)%\Steam\steamapps\common\Counter-Strike Global Offensive\game\csgo\cfg"', text)
    if account:
        text = text.replace(account, "12345")
    if _PRIVATE.search(text):
        raise ValueError("private data detected")
    if name.endswith((".py", ".pyw")):
        compile(text, name, "exec")
    if name.endswith(".bat"):
        text = text.replace("chcp 65001", "chcp 936").replace("\r\n", "\n").replace("\n", "\r\n")
        return text.encode("gbk")
    return text.encode("utf-8-sig" if name.endswith(".ps1") else "utf-8")


def _input(base, name):
    p = base / name
    if p.resolve() != p or not p.is_file():
        raise ValueError("missing or linked input")
    return p.read_bytes()


def build_archive(base, *, source):
    base = Path(base).resolve()
    selected = _RUNTIME.copy()
    if source:
        selected.extend([*_TOOLS, *_ASSETS, _LIST])
        selected.extend(n for n in _TESTS if (base / n).is_file())
    else:
        selected.extend(n for n in [*_TOOLS, *_ASSETS, _LIST, "星光FPS工具箱.exe",
                                     "启动星光工具箱.bat", "重装应急还原.bat"] if (base / n).is_file())
    cs2 = _input(base, "hub/cs2.py").decode("utf-8-sig")
    match = re.search(r'''(?m)^PREFERRED_STEAM_ACCOUNT\s*=\s*["'](\d+)["']''', cs2)
    account = match[1] if match else ""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in selected:
            data = _portable(name, _input(base, name), account)
            z.writestr(_ROOT + name, data)
        z.writestr(_ROOT + "mods/", b"")
        z.writestr(_ROOT + ("README.md" if source else "给朋友的使用说明.txt"),
                   "# 星光 FPS 工具箱\n\nWindows，Python 3.10+。在解压目录运行 python server.py --launch-app。\n"
                   "服务地址 http://127.0.0.1:18766/ 。雷达使用匿名访问。首次使用先检查游戏与下载路径。\n"
                   "可选外部工具不随包分发。需要时自行放置于 tools 下的 EXG、asterlink.exe、7za.exe、SourceBox。\n"
                   "清单仅引用公开页面。发布前请自行核对素材与代码授权。\n")
    buf.seek(0)
    with zipfile.ZipFile(buf) as check:
        if check.testzip() or len(check.namelist()) != len(selected) + 2:
            raise ValueError("archive verification failed")
    return buf.getvalue(), len(selected) + 1


def export_source(base, *, source=True):
    try:
        base = Path(base).resolve()
        data, count = build_archive(base, source=source)
        out = base / "share_exports"
        if out.resolve() != out:
            raise ValueError("invalid destination")
        out.mkdir(exist_ok=True)
        label = "纯净开源包" if source else "朋友纯净分享包"
        target = out / f"Starlight-FPS-Hub_{label}_{datetime.now():%Y%m%d_%H%M%S_%f}.zip"
        digest = hashlib.sha256(data).hexdigest()
        with target.open("xb") as fp:
            fp.write(data)
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise ValueError("write verification failed")
        return {"ok": True, "path": str(target), "dir": str(out), "name": target.name,
                "size_mb": round(len(data) / 1048576, 2), "size": len(data), "sha256": digest,
                "file_count": count, "msg": f"已生成{label}，共 {count} 个文件"}
    except (OSError, ValueError, SyntaxError, zipfile.BadZipFile):
        return {"ok": False, "error": "打包失败，请检查源码是否齐全、隐私检查结果和输出目录权限"}
