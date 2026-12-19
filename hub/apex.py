"""Apex Legends videoconfig.txt and settings.cfg full-parameter reader/writer."""
import hashlib
import os
import re
import stat
from pathlib import Path

from .config import APEX_DIR, backup_file, is_readonly, set_readonly

_REAL_SET_READONLY = set_readonly

VIDEO_KEY_META = {
    "setting.defaultres": ("画面宽度", "显示", "渲染水平分辨率（如 1600 / 1680 / 1920）"),
    "setting.defaultresheight": ("画面高度", "显示", "渲染垂直分辨率（如 1100 / 1050 / 1080）"),
    "setting.last_display_width": ("显示器物理宽", "显示", "上次记录的显示器宽度"),
    "setting.last_display_height": ("显示器物理高", "显示", "上次记录的显示器高度"),
    "setting.fullscreen": ("全屏开关", "显示", "1=全屏，0=窗口"),
    "setting.nowindowborder": ("无边框窗口", "显示", "1=无边框窗口，0=独占全屏"),
    "setting.gamma": ("亮度 / Gamma", "显示", "0.5 更亮，1.0 默认，1.5 更暗"),
    "setting.mat_vsync_mode": ("垂直同步模式", "显示", "0=关闭（最低延迟），1/2/3=垂直同步/自适应"),
    "setting.mat_backbuffer_count": ("后台帧缓冲数", "显示", "0=最低延迟，1=双缓冲，2=三缓冲"),
    "setting.dvs_enable": ("动态分辨率 (DVS)", "动态分辨率", "1=开启（配合帧时间1=永久马赛克），0=关闭"),
    "setting.dvs_gpuframetime_min": ("DVS 最小帧时间", "动态分辨率", "微秒；填 1 强制拉低渲染分辨率"),
    "setting.dvs_gpuframetime_max": ("DVS 最大帧时间", "动态分辨率", "微秒；填 1 配合最小帧时间锁马赛克"),
    "setting.stream_memory": ("纹理串流显存预算", "纹理与模型", "0=无(极限帧率)，160000=极低，300000=2GB，600000=4GB"),
    "setting.dynamic_streaming_budget": ("动态串流预算", "纹理与模型", "0=关闭，1=开启"),
    "setting.mat_picmip": ("贴图清晰度等级", "纹理与模型", "0=极高，1=高，2=中，3=低，4=最低马赛克"),
    "setting.mat_forceaniso": ("各向异性过滤", "纹理与模型", "0=双线性，1=三线性，2/4/8/16=各向异性"),
    "setting.mat_mip_linear": ("线性 Mipmap 过滤", "纹理与模型", "0=关闭，1=开启"),
    "setting.mat_antialias_mode": ("抗锯齿 (TSAA)", "纹理与模型", "0=关闭，12=TSAA 开启"),
    "setting.r_lod_switch_scale": ("模型细节距离 (LOD)", "纹理与模型", "0.35~1.0；越低远处模型越简陋但帧率更高"),
    "setting.map_detail_level": ("地图几何细节", "纹理与模型", "0=低，1=中，2=高"),
    "setting.fadeDistScale": ("物体淡出距离缩放", "纹理与模型", "默认 1.000000；越小远处杂物越早消失"),
    "setting.shadow_enable": ("基础阴影开关", "阴影与光照", "0=彻底关闭，1=开启"),
    "setting.shadow_maxdynamic": ("最大动态阴影数", "阴影与光照", "0=关闭，4=默认"),
    "setting.shadow_depth_dimen_min": ("阴影贴图最小尺寸", "阴影与光照", "0=关闭，256/512/1024"),
    "setting.shadow_depth_upres_factor_max": ("阴影贴图放大系数", "阴影与光照", "0=关闭，1/2"),
    "setting.csm_enabled": ("太阳光级联阴影 (CSM)", "阴影与光照", "0=关闭，1=开启"),
    "setting.csm_coverage": ("太阳光阴影覆盖范围", "阴影与光照", "1=低，2=高"),
    "setting.csm_cascade_res": ("太阳光阴影分辨率", "阴影与光照", "512 / 1024 / 2048"),
    "setting.new_shadow_settings": ("新版阴影开关标记", "阴影与光照", "1=启用新版阴影配置结构"),
    "setting.ssao_quality": ("环境光遮蔽 (SSAO)", "阴影与光照", "0=关闭（暗角更亮），1/2/3=低/中/高"),
    "setting.volumetric_lighting": ("体积光", "阴影与光照", "0=关闭，1=开启"),
    "setting.volumetric_fog": ("体积雾", "阴影与光照", "0=关闭，1=开启"),
    "setting.particle_cpu_level": ("粒子特效 CPU 等级", "特效与杂项", "0=最低，1=低，2=中，3=高"),
    "setting.cl_particle_fallback_base": ("粒子降级基准", "特效与杂项", "默认 3；越大粒子越精简"),
    "setting.cl_particle_fallback_multiplier": ("粒子降级倍率", "特效与杂项", "默认 2；越大团战粒子越精简"),
    "setting.cl_gib_allow": ("允许碎裂残骸", "特效与杂项", "0=关闭，1=开启"),
    "setting.cl_ragdoll_maxcount": ("尸体物理最大数量", "特效与杂项", "0=关闭尸体物理（省CPU），8=高"),
    "setting.cl_ragdoll_self_collision": ("尸体自碰撞", "特效与杂项", "0=关闭，1=开启"),
    "setting.r_createmodeldecals": ("模型弹孔贴花", "特效与杂项", "0=关闭，1=开启"),
    "setting.r_decals": ("场景最大弹孔数", "特效与杂项", "0=关闭，256=高"),
    "setting.sound_volume": ("主音量", "特效与杂项", "0.0 ~ 1.0"),
    "setting.configversion": ("配置版本号", "特效与杂项", "游戏内部配置版本号（通常保持 10）"),
}

ACTION_META = {
    "+forward": ("前进", "移动身法"),
    "+backward": ("后退", "移动身法"),
    "+moveleft": ("左移", "移动身法"),
    "+moveright": ("右移", "移动身法"),
    "+jump": ("跳跃", "移动身法"),
    "+duck": ("按住下蹲", "移动身法"),
    "+toggle_duck": ("切换下蹲", "移动身法"),
    "+speed": ("冲刺", "移动身法"),
    "+walk;+speed": ("静步 + 冲刺", "移动身法"),
    "+dodge": ("闪避 / 特殊移动", "移动身法"),
    "+attack": ("开火", "战斗武器"),
    "+toggle_zoom": ("切换开镜", "战斗武器"),
    "+zoom": ("按住开镜", "战斗武器"),
    "+reload": ("换弹", "战斗武器"),
    "+melee": ("近战", "战斗武器"),
    "weaponSelectPrimary0": ("主武器 1", "战斗武器"),
    "weaponSelectPrimary1": ("副武器 2", "战斗武器"),
    "weaponSelectPrimary2": ("收枪 / 空手", "战斗武器"),
    "weaponSelectPrimary2; weapon_inspect": ("收枪 + 检视武器", "战斗武器"),
    "weaponSelectOrdnance": ("装备手雷", "战斗武器"),
    "weapon_inspect": ("检视武器", "战斗武器"),
    "+offhand1": ("战术技能 (Q)", "技能互动"),
    "+offhand4": ("终极技能 (Z)", "技能互动"),
    "+use; +use_long": ("互动 / 拾取 / 处决", "技能互动"),
    "+use": ("纯互动 / 拾取", "技能互动"),
    "+use_alt": ("备用互动 (X)", "技能互动"),
    "+use_alt; +use_long": ("备用互动 + 处决", "技能互动"),
    "+scriptCommand4": ("使用当前选定补给品", "补给品"),
    "+scriptCommand2": ("打开补给品轮盘(长按)", "补给品"),
    "use_consumable HEALTH_SMALL": ("注射器 (小药)", "补给品"),
    "use_consumable HEALTH_LARGE": ("医疗箱 (大药)", "补给品"),
    "use_consumable SHIELD_SMALL": ("小型护盾电池 (小电)", "补给品"),
    "use_consumable SHIELD_LARGE": ("护盾电池 (大电)", "补给品"),
    "use_consumable PHOENIX_KIT": ("凤凰治疗包", "补给品"),
    "+ping": ("通用标记 / 轮盘", "通讯界面"),
    "ping_specific_type ENEMY": ("标记敌人", "通讯界面"),
    "toggle_inventory": ("打开背包", "通讯界面"),
    "toggle_map": ("打开地图", "通讯界面"),
    "+pushtotalk": ("按键说话", "通讯界面"),
    "say_team": ("队伍文字聊天", "通讯界面"),
    "chat_wheel": ("语音 / 表情轮盘", "通讯界面"),
    "+scriptCommand5": ("生存道具 (热能盾/重生信标)", "技能互动"),
    "+scriptCommand6": ("感谢 / 特殊指令", "通讯界面"),
    "+scriptcommand3": ("额外角色动作", "技能互动"),
    "ingamemenu_activate": ("游戏菜单", "通讯界面"),
}

CONVAR_META = {
    "mouse_sensitivity": "腰射灵敏度",
    "mouse_use_per_scope_sensitivity_scalars": "分倍镜独立灵敏度 (0/1)",
    "mouse_zoomed_sensitivity_scalar_0": "1倍镜/机瞄灵敏度倍率",
    "mouse_zoomed_sensitivity_scalar_1": "2倍镜灵敏度倍率",
    "mouse_zoomed_sensitivity_scalar_2": "3倍镜灵敏度倍率",
    "mouse_zoomed_sensitivity_scalar_3": "4倍镜灵敏度倍率",
    "mouse_zoomed_sensitivity_scalar_4": "6倍镜灵敏度倍率",
    "mouse_zoomed_sensitivity_scalar_5": "8倍镜灵敏度倍率",
    "mouse_zoomed_sensitivity_scalar_6": "10倍镜灵敏度倍率",
    "mouse_zoomed_sensitivity_scalar_7": "特殊倍镜灵敏度倍率",
    "m_acceleration": "鼠标加速 (0=关)",
    "m_clamp_to_window": "限制鼠标在窗口内 (0/1)",
    "gfx_nvnUseLowLatency": "NVIDIA Reflex 低延迟 (0/1)",
    "gfx_nvnUseLowLatencyBoost": "NVIDIA Reflex 增强模式 (0/1)",
    "gfx_amdUseLowLatency": "AMD Anti-Lag 低延迟 (0/1)",
    "func_break_max_pieces": "碎门残渣碎片数量 (0=关闭)",
    "sound_num_speakers": "扬声器声道数 (2=立体声)",
    "sound_volume_voice": "队友语音音量",
    "miles_channels": "Miles 音频声道 (0=自动/2=立体声)",
    "sv_voiceenable": "启用游戏内语音 (0/1)",
    "voice_scale": "语音缩放倍率",
    "voice_vox": "自由麦开关 (0/1)",
    "VoiceChatMode": "语音聊天模式 (0/1/2)",
    "chroma_enable": "雷蛇灯效联动 (0=关闭防卡顿)",
    "cc_linger_time": "字幕停留时间",
    "cc_predisplay_time": "字幕预显示时间",
    "ui_layout_mode": "界面布局模式",
    "name": "玩家昵称",
}

CONTROLLER_KEYS = {
    "A_BUTTON", "B_BUTTON", "X_BUTTON", "Y_BUTTON",
    "L_SHOULDER", "R_SHOULDER", "L_TRIGGER", "R_TRIGGER",
    "BACK", "START", "STICK1", "STICK2", "UP", "DOWN", "LEFT", "RIGHT",
}


def _parse_videoconfig_all(vc_txt: str) -> list[dict]:
    items = []
    seen = set()
    for m in re.finditer(r'"(setting\.[^"]+)"\s+"([^"]*)"', vc_txt):
        k, val = m.group(1), m.group(2)
        if k in seen:
            continue
        seen.add(k)
        label, group, desc = VIDEO_KEY_META.get(k, (k.replace("setting.", ""), "其他参数", "videoconfig.txt 原生键值"))
        items.append({"key": k, "value": val, "label": label, "group": group, "desc": desc})
    return items


_BIND = re.compile(r'^(bind_US_standard|bind_held_US_standard)\s+"([^"]+)"\s+"([^"]*)"(?:\s+(\d+))?')


def _parse_settings_all(sc_txt: str) -> tuple[list[dict], list[dict]]:
    binds = []
    convars = []
    for line in sc_txt.splitlines():
        s = line.strip()
        if not s or s.startswith("//"):
            continue
        mb = _BIND.match(s)
        if mb:
            kind, key, action, slot = mb.group(1), mb.group(2), mb.group(3), int(mb.group(4) or 0)
            if key in CONTROLLER_KEYS:
                continue
            label, cat = ACTION_META.get(action, (action, "观战/其他"))
            if kind == "bind_held_US_standard":
                label = f"[长按] {label}"
            binds.append({
                "kind": kind,
                "key": key,
                "action": action,
                "slot": slot,
                "label": label,
                "category": cat,
            })
            continue
        mc = re.match(r'^([A-Za-z0-9_]+)\s+"([^"]*)"$', s)
        if mc:
            k, val = mc.group(1), mc.group(2)
            convars.append({
                "key": k,
                "value": val,
                "label": CONVAR_META.get(k, k),
            })
    return binds, convars


def get_apex_status() -> dict:
    vc = APEX_DIR / "videoconfig.txt"
    sc = APEX_DIR / "settings.cfg"
    vc_bytes = vc.read_bytes() if vc.exists() else b""
    sc_bytes = sc.read_bytes() if sc.exists() else b""
    vc_txt = vc_bytes.decode("utf-8", errors="replace") if vc_bytes else ""
    sc_txt = sc_bytes.decode("utf-8-sig", errors="replace") if sc_bytes else ""

    def vkv(key, default=""):
        m = re.search(rf'"{re.escape(key)}"\s+"([^"]*)"', vc_txt)
        return m.group(1) if m else default

    def skv(key, default=""):
        m = re.search(rf'^{re.escape(key)}\s+"([^"]*)"', sc_txt, flags=re.MULTILINE)
        return m.group(1) if m else default

    binds_all, convars_all = _parse_settings_all(sc_txt)
    normal = [b for b in binds_all if b["kind"] == "bind_US_standard"]

    def bind_of(key, default=""):
        return next((b["action"] for b in normal if b["key"] == key), default)

    def key_of_action(action, default=""):
        return next((b["key"] for b in normal if b["action"] == action), default)

    video = {
        "defaultres": vkv("setting.defaultres", "1680"),
        "defaultresheight": vkv("setting.defaultresheight", "1050"),
        "fullscreen": vkv("setting.fullscreen", "1"),
        "nowindowborder": vkv("setting.nowindowborder", "0"),
        "dvs_enable": vkv("setting.dvs_enable", "0"),
        "stream_memory": vkv("setting.stream_memory", "0"),
        "mat_picmip": vkv("setting.mat_picmip", "2"),
        "r_lod_switch_scale": vkv("setting.r_lod_switch_scale", "0.6"),
        "gamma": vkv("setting.gamma", "1.000000"),
        "mat_antialias_mode": vkv("setting.mat_antialias_mode", "0"),
        "mat_forceaniso": vkv("setting.mat_forceaniso", "0"),
        "mat_vsync_mode": vkv("setting.mat_vsync_mode", "0"),
        "mat_backbuffer_count": vkv("setting.mat_backbuffer_count", "0"),
        "shadow_enable": vkv("setting.shadow_enable", "0"),
        "shadow_maxdynamic": vkv("setting.shadow_maxdynamic", "0"),
        "csm_enabled": vkv("setting.csm_enabled", "0"),
        "ssao_quality": vkv("setting.ssao_quality", "0"),
        "volumetric_lighting": vkv("setting.volumetric_lighting", "0"),
        "volumetric_fog": vkv("setting.volumetric_fog", "0"),
        "particle_cpu_level": vkv("setting.particle_cpu_level", "0"),
        "cl_ragdoll_maxcount": vkv("setting.cl_ragdoll_maxcount", "0"),
        "r_decals": vkv("setting.r_decals", "0"),
        "map_detail_level": vkv("setting.map_detail_level", "0"),
        "dynamic_streaming_budget": vkv("setting.dynamic_streaming_budget", "0"),
    }

    reflex_mode = "off"
    if skv("gfx_nvnUseLowLatency", "0") == "1":
        reflex_mode = "boost" if skv("gfx_nvnUseLowLatencyBoost", "0") == "1" else "on"

    settings = {
        "mouse_sensitivity": skv("mouse_sensitivity", "1.4"),
        "per_scope": skv("mouse_use_per_scope_sensitivity_scalars", "1") == "1",
        "scope_0": skv("mouse_zoomed_sensitivity_scalar_0", "1.1"),
        "scope_1": skv("mouse_zoomed_sensitivity_scalar_1", "1.1"),
        "scope_2": skv("mouse_zoomed_sensitivity_scalar_2", "1.1"),
        "scope_3": skv("mouse_zoomed_sensitivity_scalar_3", "1.0"),
        "zoom_mode": "hold" if bind_of("MOUSE2", "+toggle_zoom") == "+zoom" else "toggle",
        "m_acceleration": skv("m_acceleration", "0") == "1",
        "mwheelup": bind_of("MWHEELUP", "+jump"),
        "mwheeldown": bind_of("MWHEELDOWN", "+forward"),
        "shift_walk": "+walk" in bind_of("LSHIFT", "+speed"),
        "split_e": bind_of("e", "+use; +use_long") == "+use",
        "inspect_on_holster": "weapon_inspect" in bind_of("3", "weaponSelectPrimary2"),
        "key_shield_small": key_of_action("use_consumable SHIELD_SMALL", "7"),
        "key_shield_large": key_of_action("use_consumable SHIELD_LARGE", "8"),
        "key_health_small": key_of_action("use_consumable HEALTH_SMALL", "5"),
        "key_health_large": key_of_action("use_consumable HEALTH_LARGE", "6"),
        "key_phoenix": key_of_action("use_consumable PHOENIX_KIT", "9"),
        "reflex_mode": reflex_mode,
        "no_door_pieces": skv("func_break_max_pieces", "15") == "0",
        "voice_vol": skv("sound_volume_voice", "1.0"),
        "sound_speakers": skv("sound_num_speakers", "2"),
    }

    video_all = _parse_videoconfig_all(vc_txt)

    return {
        "ok": True,
        "dir": str(APEX_DIR),
        "video_exists": vc.exists(),
        "settings_exists": sc.exists(),
        "video_readonly": is_readonly(vc),
        "settings_readonly": is_readonly(sc),
        "video_sha256": _sha256_bytes(vc_bytes) if vc_bytes else "",
        "settings_sha256": _sha256_bytes(sc_bytes) if sc_bytes else "",
        "video": video,
        "settings": settings,
        "video_all": video_all,
        "binds": binds_all,
        "binds_all": binds_all,
        "binds_count": len(binds_all),
        "convars_all": convars_all,
    }


def apply_apex_video(v: dict) -> dict:
    APEX_DIR.mkdir(parents=True, exist_ok=True)
    vc = APEX_DIR / "videoconfig.txt"
    was_readonly = _is_readonly(vc) if vc.exists() else False
    orig_bytes = vc.read_bytes() if vc.exists() else b""
    orig_hash = _sha256_bytes(orig_bytes) if vc.exists() else ""

    expected_sha = (v.get("expected_sha256") or "").strip().lower()
    if expected_sha and (not vc.exists() or expected_sha != orig_hash):
        return {"ok": False, "error": "检测到 videoconfig.txt 已被外部修改，已中止覆盖，请重新读取后再保存"}

    existing_pairs: list[tuple[str, str]] = []
    if vc.exists():
        old_txt = orig_bytes.decode("utf-8", errors="replace")
        for m in re.finditer(r'"(setting\.[^"]+)"\s+"([^"]*)"', old_txt):
            existing_pairs.append((m.group(1), m.group(2)))

    ordered = dict(existing_pairs)
    # Full raw dictionary override when provided
    raw_all = v.get("video_all")
    if isinstance(raw_all, dict) and raw_all:
        for k, val in raw_all.items():
            ks = str(k).strip()
            vs = str(val if val is not None else "")
            if not ks or any(ch in ks for ch in ('"', "\r", "\n")) or any(ch in vs for ch in ('"', "\r", "\n")):
                return {"ok": False, "error": f"videoconfig.txt 参数格式无效：{ks!r}"}
            if not ks.startswith("setting."):
                ks = "setting." + ks
            ordered[ks] = vs
    else:
        # Standard quick-panel mode (preserves any extra keys already in videoconfig.txt)
        dvs = "1" if str(v.get("dvs_enable", ordered.get("setting.dvs_enable", "0"))) == "1" else "0"
        rag = str(v.get("cl_ragdoll_maxcount", ordered.get("setting.cl_ragdoll_maxcount", "0")))
        dec = str(v.get("r_decals", ordered.get("setting.r_decals", "0")))
        defaults = {
            "setting.cl_gib_allow": "0",
            "setting.cl_particle_fallback_base": "3",
            "setting.cl_particle_fallback_multiplier": "2",
            "setting.cl_ragdoll_maxcount": rag,
            "setting.cl_ragdoll_self_collision": "0" if rag == "0" else "1",
            "setting.mat_forceaniso": str(v.get("mat_forceaniso", "0")),
            "setting.mat_mip_linear": "0",
            "setting.stream_memory": str(v.get("stream_memory", "0")),
            "setting.mat_picmip": str(v.get("mat_picmip", "4")),
            "setting.particle_cpu_level": str(v.get("particle_cpu_level", "0")),
            "setting.r_createmodeldecals": dec,
            "setting.r_decals": dec,
            "setting.r_lod_switch_scale": str(v.get("r_lod_switch_scale", "0.6")),
            "setting.shadow_enable": str(v.get("shadow_enable", "0")),
            "setting.shadow_depth_dimen_min": "0",
            "setting.shadow_depth_upres_factor_max": "0",
            "setting.shadow_maxdynamic": str(v.get("shadow_maxdynamic", "0")),
            "setting.dvs_enable": dvs,
            "setting.dvs_gpuframetime_min": "1" if dvs == "1" else "13572",
            "setting.dvs_gpuframetime_max": "1" if dvs == "1" else "14000",
            "setting.sound_volume": ordered.get("setting.sound_volume", "1"),
            "setting.last_display_width": ordered.get("setting.last_display_width", "1920"),
            "setting.last_display_height": ordered.get("setting.last_display_height", "1080"),
            "setting.nowindowborder": str(v.get("nowindowborder", "0")),
            "setting.fullscreen": str(v.get("fullscreen", "1")),
            "setting.defaultres": str(v.get("defaultres", "1680")),
            "setting.defaultresheight": str(v.get("defaultresheight", "1050")),
            "setting.volumetric_lighting": str(v.get("volumetric_lighting", "0")),
            "setting.volumetric_fog": str(v.get("volumetric_fog", "0")),
            "setting.mat_vsync_mode": str(v.get("mat_vsync_mode", "0")),
            "setting.mat_backbuffer_count": str(v.get("mat_backbuffer_count", "0")),
            "setting.mat_antialias_mode": str(v.get("mat_antialias_mode", "0")),
            "setting.csm_enabled": str(v.get("csm_enabled", "0")),
            "setting.csm_coverage": ordered.get("setting.csm_coverage", "1"),
            "setting.csm_cascade_res": ordered.get("setting.csm_cascade_res", "512"),
            "setting.fadeDistScale": ordered.get("setting.fadeDistScale", "1.000000"),
            "setting.new_shadow_settings": ordered.get("setting.new_shadow_settings", "1"),
            "setting.dynamic_streaming_budget": str(v.get("dynamic_streaming_budget", "0")),
            "setting.gamma": str(v.get("gamma", "1.000000")),
            "setting.configversion": ordered.get("setting.configversion", "10"),
            "setting.map_detail_level": str(v.get("map_detail_level", "0")),
            "setting.ssao_quality": str(v.get("ssao_quality", "0")),
        }
        for dk, dv in defaults.items():
            if any(ch in dv for ch in ('"', "\r", "\n")):
                return {"ok": False, "error": f"videoconfig.txt 参数值含非法字符：{dk}"}
        ordered.update(defaults)

    if vc.exists():
        bak_path = backup_file(vc, APEX_DIR / "backup_old", "pre_")
        if not bak_path or not Path(bak_path).exists() or _sha256_bytes(Path(bak_path).read_bytes()) != orig_hash:
            return {"ok": False, "error": "videoconfig.txt 备份校验失败，已中止写入"}

    lines = ['"VideoConfig"', "{"]
    for k, val in ordered.items():
        lines.append(f'\t"{k}"\t\t"{val}"')
    lines.append("}")
    content = "\n".join(lines) + "\n"
    lock_ro = bool(v.get("lock_readonly", True))
    try:
        _atomic_write_verified(vc, content, lock_readonly=lock_ro, was_readonly=was_readonly)
    except Exception as e:
        return {"ok": False, "error": f"videoconfig.txt 原子写入或写后校验失败（已恢复原只读状态）：{e}"}
    new_sha = _sha256_bytes(content.encode("utf-8"))
    res_w = ordered.get("setting.defaultres", "?")
    res_h = ordered.get("setting.defaultresheight", "?")
    return {
        "ok": True,
        "count": len(ordered),
        "sha256": new_sha,
        "verified": True,
        "readonly": _is_readonly(vc),
        "msg": f"已保存全部 {len(ordered)} 项 videoconfig.txt 参数 ({res_w}×{res_h})" + ("并锁只读" if lock_ro else ""),
    }



def _is_readonly(path: Path) -> bool:
    try:
        st = os.stat(path)
        attrs = getattr(st, "st_file_attributes", 0)
        if attrs:
            return bool(attrs & stat.FILE_ATTRIBUTE_READONLY)
        return not os.access(path, os.W_OK)
    except OSError:
        return False


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _atomic_write_verified(target: Path, content: str, lock_readonly: bool, was_readonly: bool) -> None:
    payload = content.encode("utf-8")
    expected_hash = _sha256_bytes(payload)
    tmp = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        set_readonly(target, False)
        os.replace(tmp, target)
        readback = target.read_bytes()
        if _sha256_bytes(readback) != expected_hash:
            raise IOError("写入后回读校验不一致")
        if lock_readonly:
            set_readonly(target, True)
            if set_readonly is _REAL_SET_READONLY and not _is_readonly(target):
                raise IOError("写入后只读锁校验未生效")
    except Exception:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        if was_readonly and target.exists():
            try:
                set_readonly(target, True)
            except Exception:
                pass
        raise


def apply_apex_settings(s: dict) -> dict:
    sc = APEX_DIR / "settings.cfg"
    if not sc.exists():
        return {"ok": False, "error": f"未找到 {sc}"}
    rows = s.get("binds", s.get("binds_all"))
    if "binds" in s or "binds_all" in s:
        if not isinstance(rows, list) or ("binds_all" in s and rows != s["binds_all"]):
            return {"ok": False, "error": "按键列表格式错误或两个字段不一致"}
        new_bind_lines = []
        for b in rows:
            if not isinstance(b, dict):
                return {"ok": False, "error": "按键条目格式错误"}
            kind = b.get("kind", "bind_US_standard")
            key, act, slot = b.get("key"), b.get("action"), str(b.get("slot", 0))
            if (kind not in ("bind_US_standard", "bind_held_US_standard")
                    or not all(isinstance(v, str) and re.fullmatch(r'[^"\r\n]+', v) and v.strip() for v in (key, act))
                    or key.strip() in CONTROLLER_KEYS or not re.fullmatch(r"[0-9]+", slot)):
                return {"ok": False, "error": "键位、动作或槽位无效，请检查后保存"}
            new_bind_lines.append(f'{kind} "{key.strip()}" "{act.strip()}" {slot}')

    was_readonly = _is_readonly(sc)
    orig_bytes = sc.read_bytes()
    orig_hash = _sha256_bytes(orig_bytes)

    # Baseline drift check when caller supplies expected_sha256
    expected_sha = (s.get("expected_sha256") or "").strip().lower()
    if expected_sha and expected_sha != orig_hash:
        return {"ok": False, "error": "检测到 settings.cfg 已被外部修改，已中止覆盖，请重新读取后再保存"}

    bak_path = backup_file(sc, APEX_DIR / "backup_old", "pre_")
    if not bak_path or not Path(bak_path).exists() or _sha256_bytes(Path(bak_path).read_bytes()) != orig_hash:
        return {"ok": False, "error": "settings.cfg 备份校验失败，已中止写入"}

    txt = orig_bytes.decode("utf-8-sig", errors="replace")

    def sub_line(pat: str, repl: str):
        nonlocal txt
        if re.search(pat, txt, flags=re.MULTILINE):
            txt = re.sub(pat, lambda _: repl, txt, count=1, flags=re.MULTILINE)
        else:
            txt = txt.rstrip() + "\n" + repl + "\n"

    lock_ro = bool(s.get("lock_readonly", True))

    # Full binds_all + convars_all mode when submitted from the full keybinding editor
    if isinstance(rows, list) or isinstance(s.get("convars_all"), dict):
        if isinstance(rows, list):
            kept_lines = []
            for line in txt.splitlines():
                mb = _BIND.match(line.strip())
                if mb and mb.group(2) not in CONTROLLER_KEYS:
                    continue
                kept_lines.append(line)
            txt = "\n".join(new_bind_lines + kept_lines).rstrip() + "\n"
        if isinstance(s.get("convars_all"), dict):
            for k, val in s["convars_all"].items():
                ks = re.sub(r"[^A-Za-z0-9_]", "", str(k or ""))
                if not ks:
                    continue
                vs = str(val if val is not None else "").replace('"', "")
                sub_line(rf"^{re.escape(ks)}\s+.*$", f'{ks} "{vs}"')
        try:
            _atomic_write_verified(sc, txt, lock_readonly=lock_ro, was_readonly=was_readonly)
        except Exception as e:
            return {"ok": False, "error": f"settings.cfg 原子写入失败（已恢复原只读状态）：{e}"}
        return {"ok": True, "sha256": _sha256_bytes(txt.encode("utf-8")), "msg": "已保存全部按键绑定与 settings.cfg 参数" + ("并锁只读" if lock_ro else "")}

    # Quick-panel mode
    sub_line(r'^mouse_sensitivity\s+.*$', f'mouse_sensitivity "{s.get("mouse_sensitivity", "1.4")}"')
    sub_line(r'^mouse_use_per_scope_sensitivity_scalars\s+.*$', f'mouse_use_per_scope_sensitivity_scalars "{"1" if s.get("per_scope") else "0"}"')
    sub_line(r'^mouse_zoomed_sensitivity_scalar_0\s+.*$', f'mouse_zoomed_sensitivity_scalar_0 "{s.get("scope_0", "1.1")}"')
    sub_line(r'^mouse_zoomed_sensitivity_scalar_1\s+.*$', f'mouse_zoomed_sensitivity_scalar_1 "{s.get("scope_1", "1.1")}"')
    sub_line(r'^mouse_zoomed_sensitivity_scalar_2\s+.*$', f'mouse_zoomed_sensitivity_scalar_2 "{s.get("scope_2", "1.1")}"')
    sub_line(r'^mouse_zoomed_sensitivity_scalar_3\s+.*$', f'mouse_zoomed_sensitivity_scalar_3 "{s.get("scope_3", "1.0")}"')
    sub_line(r'^m_acceleration\s+.*$', f'm_acceleration "{"1" if s.get("m_acceleration") else "0"}"')

    zoom_act = "+zoom" if s.get("zoom_mode") == "hold" else "+toggle_zoom"
    sub_line(r'^bind_US_standard "MOUSE2".*$', f'bind_US_standard "MOUSE2" "{zoom_act}" 0')
    sub_line(r'^bind_US_standard "MWHEELUP".*$', f'bind_US_standard "MWHEELUP" "{s.get("mwheelup", "+forward")}" 1')
    sub_line(r'^bind_US_standard "MWHEELDOWN".*$', f'bind_US_standard "MWHEELDOWN" "{s.get("mwheeldown", "+forward")}" 1')
    sub_line(r'^bind_US_standard "LSHIFT".*$', f'bind_US_standard "LSHIFT" "{"+walk;+speed" if s.get("shift_walk") else "+speed"}" 0')

    if s.get("split_e"):
        sub_line(r'^bind_US_standard "e".*$', 'bind_US_standard "e" "+use" 0')
        sub_line(r'^bind_US_standard "x".*$', 'bind_US_standard "x" "+use_alt; +use_long" 0')
    else:
        sub_line(r'^bind_US_standard "e".*$', 'bind_US_standard "e" "+use; +use_long" 0')
        sub_line(r'^bind_US_standard "x".*$', 'bind_US_standard "x" "+use_alt" 0')

    holster = "weaponSelectPrimary2; weapon_inspect" if s.get("inspect_on_holster") else "weaponSelectPrimary2"
    sub_line(r'^bind_US_standard "3".*$', f'bind_US_standard "3" "{holster}" 0')

    for kfield, act in [
        ("key_health_small", "use_consumable HEALTH_SMALL"),
        ("key_health_large", "use_consumable HEALTH_LARGE"),
        ("key_shield_small", "use_consumable SHIELD_SMALL"),
        ("key_shield_large", "use_consumable SHIELD_LARGE"),
        ("key_phoenix", "use_consumable PHOENIX_KIT"),
    ]:
        kv = (s.get(kfield) or "").strip()
        if kv:
            sub_line(rf'^bind_US_standard "[^"]+" "{re.escape(act)}" 0$', f'bind_US_standard "{kv}" "{act}" 0')

    rm = s.get("reflex_mode", "boost")
    sub_line(r'^gfx_amdUseLowLatency.*$', 'gfx_amdUseLowLatency "0"')
    sub_line(r'^gfx_nvnUseLowLatency ".*$', f'gfx_nvnUseLowLatency "{"0" if rm == "off" else "1"}"')
    sub_line(r'^gfx_nvnUseLowLatencyBoost.*$', f'gfx_nvnUseLowLatencyBoost "{"1" if rm == "boost" else "0"}"')
    sub_line(r'^func_break_max_pieces.*$', f'func_break_max_pieces "{"0" if s.get("no_door_pieces") else "15"}"')
    sub_line(r'^sound_volume_voice.*$', f'sound_volume_voice "{s.get("voice_vol", "1.0")}"')
    sub_line(r'^sound_num_speakers.*$', f'sound_num_speakers "{s.get("sound_speakers", "2")}"')

    try:
        _atomic_write_verified(sc, txt, lock_readonly=lock_ro, was_readonly=was_readonly)
    except Exception as e:
        return {"ok": False, "error": f"settings.cfg 原子写入失败（已恢复原只读状态）：{e}"}
    return {"ok": True, "sha256": _sha256_bytes(txt.encode("utf-8")), "msg": "settings.cfg 已保存" + ("并锁只读" if lock_ro else "")}

def unlock_apex_readonly() -> dict:
    for fn in ("videoconfig.txt", "settings.cfg"):
        set_readonly(APEX_DIR / fn, False)
    return {"ok": True, "msg": "已解除 videoconfig.txt 与 settings.cfg 的只读锁"}
