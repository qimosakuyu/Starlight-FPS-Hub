#!/usr/bin/env python3
"""Compatibility facade for Starlight FPS Hub modular backend services (hub/*)."""
import subprocess
import sys
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from hub import config as _config  # noqa: E402
init_paths = _config.init_paths  # Writable servers opt in after import.

from hub import apex as _apex  # noqa: E402
from hub import apex_recoil as _apex_recoil  # noqa: E402
from hub import cs2 as _cs2  # noqa: E402
from hub import exg as _exg  # noqa: E402
from hub import reinstall as _reinstall  # noqa: E402

# Re-export path & default constants
MODS_DIR = _config.MODS_DIR
BACKUPS_DIR = _config.BACKUPS_DIR
REINSTALL_DIR = _config.REINSTALL_DIR
LAUNCH_FILE = _config.LAUNCH_FILE
HUB_CFG_FILE = _config.HUB_CFG_FILE
EXG_DIR = _config.EXG_DIR
EXG_SERVER_JSON = _config.EXG_SERVER_JSON
EXG_CONFIG_JSON = _config.EXG_CONFIG_JSON
APEX_DIR = _config.APEX_DIR
ASTERLINK_EXE = _config.ASTERLINK_EXE
SEVENZA_EXE = _config.SEVENZA_EXE
DEFAULT_CS2_ROOT = _config.DEFAULT_CS2_ROOT
DEFAULT_LAUNCH = _config.DEFAULT_LAUNCH

# Config & file helpers
load_hub_cfg = _config.load_hub_cfg
save_hub_cfg = _config.save_hub_cfg
update_config = _config.update_config
_detect_steam_roots = _config._detect_steam_roots
get_cs2_root = _config.get_cs2_root
set_readonly = _config.set_readonly
is_readonly = _config.is_readonly
backup_file = _config.backup_file
copy_to_clipboard = _config.copy_to_clipboard

# EXG
_read_cstr = _exg._read_cstr
query_a2s = _exg.query_a2s
_exg_get_json = _exg._exg_get_json
get_exg_live_meta = _exg.get_exg_live_meta
get_exg_maps = _exg.get_exg_maps
load_exg_servers = _exg.load_exg_servers
batch_query_servers = _exg.batch_query_servers
toggle_favorite_server = _exg.toggle_favorite_server
add_custom_server = _exg.add_custom_server
list_exg_wheels = _exg.list_exg_wheels
save_exg_wheel = _exg.save_exg_wheel

# Apex
get_apex_status = _apex.get_apex_status
apply_apex_video = _apex.apply_apex_video
apply_apex_settings = _apex.apply_apex_settings
get_apex_recoil_status = _apex_recoil.get_recoil_status
save_apex_recoil_config = _apex_recoil.save_recoil_config
toggle_apex_recoil_overlay = _apex_recoil.toggle_recoil_overlay
test_apex_recoil_ocr = _apex_recoil.test_recoil_ocr

# CS2 & Mod
VPK_MAGIC = _cs2.VPK_MAGIC
LZ4_FRAME_MAGIC = _cs2.LZ4_FRAME_MAGIC
SOURCEBOX_DIR = _cs2.SOURCEBOX_DIR
SOURCEBOX_BAT = _cs2.SOURCEBOX_BAT
SOURCEBOX_EXE = _cs2.SOURCEBOX_EXE
parse_cs2_quick = _cs2.parse_cs2_quick
save_cs2_quick = _cs2.save_cs2_quick
list_cs2_cfgs = _cs2.list_cs2_cfgs
read_cs2_cfg = _cs2.read_cs2_cfg
save_cs2_cfg = _cs2.save_cs2_cfg
get_cs2_cloud_settings = _cs2.get_cs2_cloud_settings
sync_cs2_autoexec = _cs2.sync_cs2_autoexec
save_cs2_cloud_settings = _cs2.save_cs2_cloud_settings
_is_process_running = _cs2._is_process_running
_is_cs2_running = _cs2._is_cs2_running
_dec_lz4_block = _cs2._dec_lz4_block
_decompress_vpkmod_stream = _cs2._decompress_vpkmod_stream
peek_vpkmod_meta = _cs2.peek_vpkmod_meta
unpack_vpkmod = _cs2.unpack_vpkmod
launch_sourcebox_for_mod = _cs2.launch_sourcebox_for_mod
get_cs2_status = _cs2.get_cs2_status
scan_downloads_for_mods = _cs2.scan_downloads_for_mods
import_mod_archive = _cs2.import_mod_archive
_safe_mount_dirname = _cs2._safe_mount_dirname
apply_cs2_mods = _cs2.apply_cs2_mods
check_and_reapply_vpkmods = _cs2.check_and_reapply_vpkmods
ensure_cs2_gsi_config = _cs2.ensure_cs2_gsi_config

# Reinstall, overview & desktop
get_launch_options = _reinstall.get_launch_options
get_reinstall_status = _reinstall.get_reinstall_status
do_reinstall_backup = _reinstall.do_reinstall_backup
do_reinstall_restore = _reinstall.do_reinstall_restore
get_overview_status = _reinstall.get_overview_status
open_target = _reinstall.open_target
create_desktop_shortcut = _reinstall.create_desktop_shortcut
export_friend_share_pack = _reinstall.export_friend_share_pack
list_game_snapshots = _reinstall.list_game_snapshots
create_game_snapshot = _reinstall.create_game_snapshot
rollback_latest_snapshot = _reinstall.rollback_latest_snapshot
