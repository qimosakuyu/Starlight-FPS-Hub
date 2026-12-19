"""CS2 flat KeyValues sections, transactional writes and limited autoexec exchange."""
from pathlib import Path
import re
import tempfile

from . import config


def section(text, name):
    return re.search(rf'"{re.escape(name)}"\s*\{{(?P<body>.*?)(?=^[ \t]*\}})', text, re.M | re.S | re.I)


_PAIR = re.compile(r'^[ \t]*"([^"\r\n]+)"[ \t]+"((?:\\.|[^"\\\r\n])*)"[^\r\n]*(?:\r?\n|$)', re.M)


def read_pairs(path: Path, name):
    if not path.is_file():
        return {}
    match = section(path.read_text(encoding='utf-8'), name)
    if not match:
        return {}
    return {m[1]: m[2] for m in _PAIR.finditer(match['body'])}


def update_section(text, name, edits, deleted=()):
    match = section(text, name)
    if not match:
        raise ValueError(f"缺少 {name} 节点，已中止写入")
    values = {k.lower(): (k, v) for k, v in edits.items()}
    seen = set()

    def replace(row):
        key = row[1].lower()
        if key in deleted:
            return ''
        if key not in values:
            return row[0]
        seen.add(key)
        return row[0][:row.start(2)-row.start()] + values[key][1] + row[0][row.end(2)-row.start():]

    body = _PAIR.sub(replace, match['body'])
    indent = '\t' if name == 'video.cfg' else '\t\t'
    newline = '\r\n' if '\r\n' in text else '\n'
    for key, (k, v) in values.items():
        if key not in seen:
            body += f'{indent}"{k}"\t\t"{v}"{newline}'
    return text[:match.start('body')] + body + text[match.end('body'):]


def atomic_write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        staged.write_bytes(data)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def commit(changes, folder):
    """Back up every original before the first replace. Roll back completed writes on failure."""
    changed = {}
    for path, (before, after) in changes.items():
        if before != after:
            changed[path] = (before, after)
            if before is not None:
                dest = config.backup_file(path, config.BACKUPS_DIR / folder)
                if not dest or Path(dest).read_bytes() != before:
                    raise ValueError("原文件有变化或备份校验失败，请重新加载")
    done = []
    try:
        for path, (before, after) in changed.items():
            if (path.read_bytes() if path.exists() else None) != before:
                raise ValueError("配置已在外部修改，请重新加载")
            atomic_write(path, after)
            done.append(path)
            if path.read_bytes() != after:
                raise ValueError("配置写后校验失败")
    except (OSError, ValueError):
        failed = False
        for path in reversed(done):
            try:
                original, ours = changed[path]
                if path.read_bytes() != ours:
                    failed = True
                elif original is not None:
                    atomic_write(path, original)
                else:
                    path.unlink()
            except OSError:
                failed = True
        if failed:
            raise ValueError(f"部分文件回滚失败，请检查 backups/{folder} 备份")
        raise


_ALLOWED = set("""
sensitivity zoom_sensitivity_ratio m_pitch m_yaw option_duck_method option_speed_method
cl_prefer_lefthanded cl_silencer_mode cl_sniper_auto_rezoom cl_showloadout cl_use_opens_buy_menu
viewmodel_fov viewmodel_offset_x viewmodel_offset_y viewmodel_offset_z con_enable
cl_radar_always_centered cl_radar_scale cl_radar_rotate cl_hud_radar_scale cl_hud_color
r_drawtracers_firstperson r_show_build_info fps_max fps_max_ui volume snd_voipvolume
snd_mute_losefocus cl_net_buffer_ticks cl_hud_telemetry_frametime_show
cl_hud_telemetry_ping_show cl_hud_telemetry_net_misdelivery_show
""".split())
_START = '// STARLIGHT_CLOUD_BEGIN'
_END = '// STARLIGHT_CLOUD_END'


def allowed(key, value):
    return (key in _ALLOWED or re.fullmatch(r'cl_(?:grenade)?crosshair[a-z0-9_]*', key)) and re.fullmatch(
        r'(?i:true|false)|[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)', value)


def parse_commands(text):
    """Only read standalone numeric/boolean assignments. Never evaluate aliases, binds or exec."""
    result = {}
    for line in text.splitlines():
        # Mask quoted separators and comments by tokenizing complete quoted strings.
        tokens = re.findall(r'"(?:\\.|[^"\\])*"|//.*|[^";/]+|.', line)
        parts = ['']
        for token in tokens:
            if token == '"':
                parts = []
                break
            if token.startswith('//'):
                break
            if token == ';':
                parts.append('')
            else:
                parts[-1] += token
        for part in parts:
            match = re.fullmatch(r'\s*("[\w]+"|[\w]+)\s+("[^"]*"|[^"\s]+)\s*', part)
            if match:
                key, value = match[1].strip('"').lower(), match[2].strip('"')
                if allowed(key, value):
                    result[key] = value
    return result


def make_autoexec(text, values):
    lines = [f'{k.lower()} "{v}"' for k, v in sorted(values.items()) if allowed(k.lower(), v)]
    if not lines:
        raise ValueError("未找到可导出的参数")
    newline = '\r\n' if '\r\n' in text else '\n'
    block = newline.join([_START, *lines, _END, ''])
    if _START in text or _END in text:
        old = re.search(rf'^{_START}\r?\n.*?^{_END}(?:\r?\n|$)', text, re.M | re.S)
        if not old or text.count(_START) != 1 or text.count(_END) != 1:
            raise ValueError("autoexec 同步标记不完整或重复，已中止写入")
        text = text[:old.start()] + text[old.end():]
    if text and not text.endswith('\n'):
        text += newline
    return text + block, len(lines)
