async function loadApexStatus() {
  const d = await api('/api/apex/status');
  const v = d.video || {}, s = d.settings || {};
  document.getElementById('apexVideoTag').textContent = `${v.defaultres}×${v.defaultresheight} · ${v.dvs_enable==='1'?'永久马赛克':'正常缩放'}${d.video_readonly?' · 只读':''}`;
  document.getElementById('apexSetTag').textContent = d.settings_readonly ? '已锁只读' : '可读写';
  v_w.value = v.defaultres || 1680; v_h.value = v.defaultresheight || 1050;
  v_winmode.value = v.nowindowborder === '1' ? 'borderless' : 'exclusive';
  v_gamma.value = parseFloat(v.gamma || 1.0).toFixed(2); v_gamma_lbl.textContent = v_gamma.value;
  v_vram.value = v.stream_memory || '0';
  v_dvs.checked = v.dvs_enable === '1';
  v_picmip.value = v.mat_picmip || '4';
  v_lod.value = parseFloat(v.r_lod_switch_scale || 0.6).toFixed(1);
  v_aa.value = v.mat_antialias_mode || '0';
  v_aniso.value = v.mat_forceaniso || '0';
  v_mapdetail.value = v.map_detail_level || '0';
  v_noshadow.checked = v.shadow_enable === '0';
  v_nocsm.checked = v.csm_enabled === '0';
  v_nossao.checked = v.ssao_quality === '0';
  v_novol.checked = v.volumetric_lighting === '0';
  v_noragdec.checked = v.cl_ragdoll_maxcount === '0' && v.r_decals === '0';
  v_lowbuf.checked = v.mat_vsync_mode === '0' && v.mat_backbuffer_count === '0';
  v_lowpart.checked = v.particle_cpu_level === '0';

  s_sens.value = s.mouse_sensitivity || '1.4';
  s_sc0.value = s.scope_0 || '1.1'; s_sc1.value = s.scope_1 || '1.1'; s_sc2.value = s.scope_2 || '1.1'; s_sc3.value = s.scope_3 || '1.0';
  s_zoom.value = s.zoom_mode || 'toggle';
  s_perscope.checked = !!s.per_scope; s_noaccel.checked = !s.m_acceleration;
  s_reflex.value = s.reflex_mode || 'boost';
  s_mwu.value = s.mwheelup || '+forward'; s_mwd.value = s.mwheeldown || '+forward';
  s_vvol.value = parseFloat(s.voice_vol || 1.0).toFixed(1); s_vvol_lbl.textContent = s_vvol.value;
  s_shift.checked = !!s.shift_walk; s_splite.checked = !!s.split_e; s_inspect.checked = !!s.inspect_on_holster; s_nodoor.checked = !!s.no_door_pieces;
  s_ks.value = s.key_shield_small || '7'; s_kl.value = s.key_shield_large || '8';
  s_hs.value = s.key_health_small || '5'; s_hl.value = s.key_health_large || '6'; s_ph.value = s.key_phoenix || '9';
  _apexVideoAll = Array.isArray(d.video_all) ? d.video_all.map(x => Object.assign({}, x)) : [];
  const binds = Array.isArray(d.binds) ? d.binds : d.binds_all;
  _apexBindsReady = Array.isArray(binds) && d.settings_exists !== false;
  _apexBindsAll = _apexBindsReady ? binds.map(x => ({...x})) : [];
  _apexConvarsAll = Array.isArray(d.convars_all) ? d.convars_all.map(x => Object.assign({}, x)) : [];
  renderApexVideoAll();
  renderApexBindsAll();
  renderApexConvarsAll();
  loadApexResSyncStatus();
}
function fillApexPreset(mode) {
  v_winmode.value = 'exclusive'; v_lod.value = '0.6'; v_aa.value = '0'; v_aniso.value = '0'; v_mapdetail.value = '0';
  v_noshadow.checked = v_nocsm.checked = v_nossao.checked = v_novol.checked = v_noragdec.checked = v_lowbuf.checked = v_lowpart.checked = true;
  if (mode === 'mosaic') { v_dvs.checked = true; v_vram.value = '0'; v_picmip.value = '4'; toast('已填充：极限马赛克参数'); }
  else if (mode === 'low') { v_dvs.checked = false; v_vram.value = '0'; v_picmip.value = '2'; toast('已填充：常规极速低画质'); }
  else { v_dvs.checked = false; v_vram.value = '160000'; v_picmip.value = '1'; toast('已填充：竞技清晰版'); }
}
async function saveApexVideo() {
  const d = await api('/api/apex/apply_video', {
    defaultres: v_w.value, defaultresheight: v_h.value,
    fullscreen: '1', nowindowborder: v_winmode.value === 'borderless' ? '1' : '0',
    gamma: parseFloat(v_gamma.value).toFixed(6), stream_memory: v_vram.value,
    dvs_enable: v_dvs.checked ? '1' : '0', mat_picmip: v_picmip.value, r_lod_switch_scale: v_lod.value,
    mat_antialias_mode: v_aa.value, mat_forceaniso: v_aniso.value, map_detail_level: v_mapdetail.value,
    shadow_enable: v_noshadow.checked ? '0' : '1', shadow_maxdynamic: v_noshadow.checked ? '0' : '4',
    csm_enabled: v_nocsm.checked ? '0' : '1', ssao_quality: v_nossao.checked ? '0' : '1',
    volumetric_lighting: v_novol.checked ? '0' : '1', volumetric_fog: v_novol.checked ? '0' : '1',
    cl_ragdoll_maxcount: v_noragdec.checked ? '0' : '8', r_decals: v_noragdec.checked ? '0' : '256',
    mat_vsync_mode: v_lowbuf.checked ? '0' : '1', mat_backbuffer_count: v_lowbuf.checked ? '0' : '1',
    particle_cpu_level: v_lowpart.checked ? '0' : '2', dynamic_streaming_budget: '0', lock_readonly: true,
  });
  toast(d.msg || d.error); loadApexStatus(); loadOverview();
}
async function saveApexSettings() {
  const d = await api('/api/apex/apply_settings', {
    mouse_sensitivity: s_sens.value, per_scope: s_perscope.checked,
    scope_0: s_sc0.value, scope_1: s_sc1.value, scope_2: s_sc2.value, scope_3: s_sc3.value,
    zoom_mode: s_zoom.value, m_acceleration: !s_noaccel.checked,
    mwheelup: s_mwu.value, mwheeldown: s_mwd.value,
    shift_walk: s_shift.checked, split_e: s_splite.checked, inspect_on_holster: s_inspect.checked,
    key_shield_small: s_ks.value, key_shield_large: s_kl.value,
    key_health_small: s_hs.value, key_health_large: s_hl.value, key_phoenix: s_ph.value,
    reflex_mode: s_reflex.value, no_door_pieces: s_nodoor.checked,
    voice_vol: parseFloat(s_vvol.value).toFixed(6), sound_speakers: '2', lock_readonly: true,
  });
  toast(d.msg || d.error); loadApexStatus(); loadOverview();
}
async function unlockApex() { const d = await api('/api/apex/unlock', {}); toast(d.msg || d.error); loadApexStatus(); loadOverview(); }

// --- CS2 ---


// --- OFFLINE APEX LAUNCH OPTION HELPER ---
const APEX_LO_OPTIONS = [
  {
    id: 'dev', flag: '-dev', hasVal: false, tier: 'core', badge: '推荐', badgeCls: 'pill-ok',
    title: '跳过开场动画',
    desc: '直接跳过 EA / Respawn 开场视频，秒进大厅，不占额外资源。'
  },
  {
    id: 'fullscreen', flag: '-fullscreen', hasVal: false, tier: 'core', badge: '推荐', badgeCls: 'pill-ok',
    title: '强制全屏启动',
    desc: '确保游戏以全屏模式拉起，减少桌面窗口合成器带来的输入延迟。'
  },
  {
    id: 'fps_max', flag: '+fps_max', hasVal: true, defVal: '0', placeholder: '0 / 240 / 299', tier: 'core', badge: '推荐', badgeCls: 'pill-ok',
    title: '解除帧率上限',
    desc: '填 0 解除默认 144 帧限制（引擎最高 300 帧）；想稳帧或配合 G-Sync 可填 237 / 240 / 299。'
  },
  {
    id: 'cl_showfps', flag: '+cl_showfps', hasVal: true, defVal: '4', placeholder: '1 或 4', tier: 'core', badge: '实用', badgeCls: 'pill',
    title: '游戏内帧数与网络显示',
    desc: '填 1 仅显示帧率；填 4 显示帧率、帧时间与延迟丢包，无需开第三方叠加层。'
  },
  {
    id: 'cl_showpos', flag: '+cl_showpos', hasVal: true, defVal: '1', placeholder: '1', tier: 'core', badge: '身法', badgeCls: 'pill-pink',
    title: '显示实时速度与坐标',
    desc: '左上角显示移动速度数值，练 TS / RS / Superglide 非常直观，平时打排位可取消勾选。'
  },
  {
    id: 'miles_channels', flag: '+miles_channels', hasVal: true, defVal: '2', placeholder: '2', tier: 'core', badge: '实用', badgeCls: 'pill',
    title: '强制双声道立体声',
    desc: '戴普通电竞耳机或入耳式耳塞时锁死双声道输出，防止系统误判 7.1 导致脚步声发闷。'
  },
  {
    id: 'language', flag: '-language', hasVal: true, defVal: 'english', placeholder: 'english / schinese / japanese', tier: 'core', badge: '实用', badgeCls: 'pill',
    title: '指定语音/界面语言',
    desc: '例如填 english 用英文语音，japanese 用日语语音，schinese 用简体中文。'
  },
  {
    id: 'exec', flag: '+exec', hasVal: true, defVal: 'autoexec', placeholder: 'autoexec', tier: 'expert', badge: '进阶', badgeCls: 'pill-gold',
    title: '启动时加载自定义 CFG',
    desc: '如果你在游戏 cfg 目录放了自定义 autoexec.cfg，可用此项自动执行。'
  },
  {
    id: 'refresh', flag: '-refresh', hasVal: true, defVal: '240', placeholder: '144 / 240 / 360', tier: 'expert', badge: '进阶', badgeCls: 'pill-gold',
    title: '指定显示器刷新率',
    desc: '极少数切屏掉刷新率的情况下可强制指定，正常情况 Windows 会自动对齐无需填。'
  },
  {
    id: 'reticle_color', flag: '+reticle_color', hasVal: true, defVal: '"0 255 255"', placeholder: '"0 255 255"', tier: 'expert', badge: '进阶', badgeCls: 'pill-gold',
    title: '自定义准星 RGB 颜色',
    desc: '支持超出游戏内色盘的高亮霓虹色，需带双引号，例如 "0 255 255" 或 "255 0 255"。'
  },
  {
    id: 'novid', flag: '-novid', hasVal: false, tier: 'expert', badge: '等效', badgeCls: 'pill',
    title: '旧版跳过开场视频',
    desc: '与 -dev 作用重复，保留其中一个即可，推荐直接用 -dev。'
  },
  {
    id: 'high', flag: '-high', hasVal: false, tier: 'ref', badge: '避坑', badgeCls: 'pill-err',
    title: '强制高进程优先级（9800X3D 不推荐）',
    desc: '在 Win11 + 9800X3D 上容易与鼠标轮询、音频中断抢占调度，反而可能导致偶发微卡顿。'
  },
  {
    id: 'threads', flag: '-threads', hasVal: true, defVal: '8', placeholder: '8', tier: 'ref', badge: '避坑', badgeCls: 'pill-err',
    title: '手动锁定线程数（过时）',
    desc: '现代 Apex 会自动调度多核，手动锁线程在 9800X3D 上会拉低 1% Low 帧。'
  },
  {
    id: 'preload', flag: '-preload', hasVal: false, tier: 'ref', badge: '过时', badgeCls: 'pill-err',
    title: '强制预加载资源（已失效/易卡顿）',
    desc: '早期起源引擎遗留参数，新版 Apex 中无效且可能拖慢加载或引发爆显存掉帧。'
  },
  {
    id: 'dx12_old', flag: '-eac_launcher_settings', hasVal: true, defVal: 'SettingsDX12.json', placeholder: 'SettingsDX12.json', tier: 'ref', badge: '过时', badgeCls: 'pill-err',
    title: '旧版手动切 DX12 参数',
    desc: '新版 Apex 已原生默认运行 DX12，无需再手写此参数。'
  }
];

const apexLoState = {};
let apexLoInited = false;

function initApexLaunchHelper() {
  if (!apexLoInited) {
    apexLoInited = true;
    loadSavedApexLoIntoHelper(true);
  } else {
    renderApexLoList();
  }
}

function renderApexLoList() {
  const box = document.getElementById('apexLoList');
  if (!box) return;
  const q = (document.getElementById('apexLoSearch')?.value || '').trim().toLowerCase();
  const showExpert = !!document.getElementById('apexLoExpert')?.checked;
  const onlySel = !!document.getElementById('apexLoOnlySel')?.checked;
  const showRef = !!document.getElementById('apexLoRef')?.checked;

  const list = APEX_LO_OPTIONS.filter(opt => {
    const isSel = !!apexLoState[opt.id]?.on;
    if (onlySel && !isSel) return false;
    if (!onlySel) {
      if (opt.tier === 'expert' && !showExpert && !isSel) return false;
      if (opt.tier === 'ref' && !showRef && !isSel) return false;
    }
    if (q) {
      const hay = (opt.flag + ' ' + opt.title + ' ' + opt.desc).toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  box.innerHTML = list.map(opt => {
    const st = apexLoState[opt.id] || { on: false, val: opt.defVal || '' };
    const valInput = opt.hasVal
      ? `<input class="input apex-lo-val" value="${String(st.val ?? opt.defVal ?? '').replace(/"/g, '&quot;')}" placeholder="${opt.placeholder || ''}" oninput="setApexLoVal('${opt.id}', this.value)">`
      : '';
    return `
      <div class="apex-lo-item ${st.on ? 'on' : ''} ${opt.tier === 'ref' ? 'warn-item' : ''}">
        <div class="apex-lo-top">
          <input type="checkbox" ${st.on ? 'checked' : ''} onchange="toggleApexLo('${opt.id}', this.checked)" style="cursor:pointer;">
          <span class="apex-lo-flag">${opt.flag}</span>
          <span class="pill ${opt.badgeCls}" style="padding:1px 6px;font-size:10.5px;">${opt.badge}</span>
          <span style="font-size:12px;color:#e7e2ff;">${opt.title}</span>
          ${valInput}
        </div>
        <div class="apex-lo-desc">${opt.desc}</div>
      </div>`;
  }).join('') || '<div style="color:var(--text-sub);padding:12px;">没有匹配的参数项</div>';

  updateApexLoOutput();
}

function toggleApexLo(id, on) {
  const opt = APEX_LO_OPTIONS.find(x => x.id === id);
  if (!opt) return;
  if (!apexLoState[id]) apexLoState[id] = { on: false, val: opt.defVal || '' };
  apexLoState[id].on = !!on;
  renderApexLoList();
}

function setApexLoVal(id, val) {
  const opt = APEX_LO_OPTIONS.find(x => x.id === id);
  if (!opt) return;
  if (!apexLoState[id]) apexLoState[id] = { on: true, val: '' };
  apexLoState[id].val = val;
  apexLoState[id].on = true;
  updateApexLoOutput();
}

function updateApexLoOutput() {
  const parts = [];
  const warns = [];
  let count = 0;
  for (const opt of APEX_LO_OPTIONS) {
    const st = apexLoState[opt.id];
    if (!st || !st.on) continue;
    count++;
    if (opt.hasVal) {
      const v = String(st.val || '').trim();
      parts.push(v ? `${opt.flag} ${v}` : opt.flag);
    } else {
      parts.push(opt.flag);
    }
    if (opt.tier === 'ref') {
      warns.push(`注意：${opt.flag} 属于过时或易引微卡顿参数（${opt.title}），建议取消勾选。`);
    }
  }
  if (apexLoState.dev?.on && apexLoState.novid?.on) {
    warns.push('提示：-dev 与 -novid 功能重复，只保留 -dev 即可。');
  }
  const outEl = document.getElementById('apexLoOutput');
  if (outEl) outEl.value = parts.join(' ');
  const cntEl = document.getElementById('apexLoCount');
  if (cntEl) cntEl.textContent = `已选 ${count} 项`;
  const warnEl = document.getElementById('apexLoWarn');
  if (warnEl) warnEl.innerHTML = warns.map(w => `<div>⚠ ${w}</div>`).join('');
}

function clearApexLo() {
  for (const k of Object.keys(apexLoState)) delete apexLoState[k];
  renderApexLoList();
}

function applyApexLoPreset9800() {
  for (const k of Object.keys(apexLoState)) delete apexLoState[k];
  apexLoState.dev = { on: true, val: '' };
  apexLoState.fullscreen = { on: true, val: '' };
  apexLoState.fps_max = { on: true, val: '0' };
  apexLoState.cl_showfps = { on: true, val: '4' };
  renderApexLoList();
  toast('已套用 9800X3D + RTX 4070 极简低延迟推荐启动项');
}

function parseApexLoString(rawStr) {
  const tokens = rawStr.match(/"[^"]*"|\S+/g) || [];
  const matched = [];
  const unknown = [];
  for (const k of Object.keys(apexLoState)) delete apexLoState[k];

  let i = 0;
  while (i < tokens.length) {
    const tk = tokens[i];
    const opt = APEX_LO_OPTIONS.find(o => o.flag.toLowerCase() === tk.toLowerCase());
    if (opt) {
      let val = opt.defVal || '';
      if (opt.hasVal && i + 1 < tokens.length && !tokens[i + 1].startsWith('-') && !tokens[i + 1].startsWith('+')) {
        val = tokens[i + 1];
        i += 2;
      } else {
        i += 1;
      }
      apexLoState[opt.id] = { on: true, val };
      matched.push(opt.flag);
    } else {
      unknown.push(tk);
      i += 1;
    }
  }
  renderApexLoList();
  return { matched, unknown };
}

function importApexLoText() {
  const txt = (document.getElementById('apexLoImport')?.value || '').trim();
  const rep = document.getElementById('apexLoImportReport');
  if (!txt) {
    toast('请先粘贴一串启动项文本');
    return;
  }
  const { matched, unknown } = parseApexLoString(txt);
  if (rep) {
    rep.innerHTML =
      `<div>已识别并勾选 ${matched.length} 项：${matched.join(' ') || '无'}</div>` +
      (unknown.length ? `<div style="color:#fcd34d;">未收录/未知参数（未自动勾选）：${unknown.join(' ')}</div>` : '<div style="color:var(--ok);">全部参数均已识别。</div>');
  }
  toast(`解析完成：识别 ${matched.length} 项`);
}

async function loadSavedApexLoIntoHelper(silent = false) {
  const d = await api('/api/reinstall/status');
  const saved = (d && d.launch_options && d.launch_options.apex) ? d.launch_options.apex : '';
  const imp = document.getElementById('apexLoImport');
  if (imp && saved) imp.value = saved;
  if (saved) {
    parseApexLoString(saved);
    if (!silent) toast('已读取工具箱当前保存的 Apex 启动项');
  } else {
    renderApexLoList();
    if (!silent) toast('工具箱中暂无已存 Apex 启动项');
  }
}

async function copyApexLoOnly() {
  const val = (document.getElementById('apexLoOutput')?.value || '').trim();
  if (!val) { toast('当前启动项为空'); return; }
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(val).catch(() => {});
    }
  } catch (_) {}
  await api('/api/open', { target: 'copy:' + val });
  toast('已复制 Apex 启动项到剪贴板');
}

async function saveAndCopyApexLo() {
  const val = (document.getElementById('apexLoOutput')?.value || '').trim();
  const cs2Val = document.getElementById('launchCs2')?.value;
  const payload = { apex: val, copy: 'apex' };
  if (typeof cs2Val === 'string' && cs2Val.trim()) payload.cs2 = cs2Val;
  const d = await api('/api/reinstall/launch_options', payload);
  const la = document.getElementById('launchApex');
  if (la) la.value = val;
  toast(d.msg || d.error || '已保存并复制 Apex 启动项');
}


// --- APEX AUTO DESKTOP RESOLUTION SYNC ---
async function loadApexResSyncStatus() {
  const d = await api('/api/apex/res_sync/status');
  if (!d || !d.ok) return;
  const chk = document.getElementById('apexResSyncChk');
  const badge = document.getElementById('apexResSyncBadge');
  const info = document.getElementById('apexResSyncInfo');
  const msg = document.getElementById('apexResSyncMsg');
  if (chk) chk.checked = !!d.enabled;
  const cur = d.current || {};
  const nat = d.native || cur;
  const tgt = d.target || {};
  if (badge) {
    if (d.switched) {
      badge.textContent = `已切拉伸 ${cur.width}×${cur.height}@${cur.hz}Hz`;
      badge.className = 'pill pill-pink';
    } else if (tgt.supported) {
      badge.textContent = `原生支持 · 最高 ${tgt.best_hz}Hz`;
      badge.className = 'pill pill-ok';
    } else {
      badge.textContent = '驱动未找到目标分辨率';
      badge.className = 'pill pill-err';
    }
  }
  if (info) {
    info.innerHTML =
      `原生桌面：<b>${nat.width}×${nat.height} @ ${nat.hz}Hz</b>　|　` +
      `Apex 目标：<b>${tgt.width}×${tgt.height}</b>（${tgt.supported ? `支持 ${tgt.best_hz}Hz` : '需先在驱动添加'}）　|　` +
      `当前状态：${d.apex_running ? '<span style="color:var(--ok);">Apex 运行中</span>' : '未启动'}`;
  }
  if (msg && d.last_msg) {
    msg.textContent = `状态：${d.last_msg}（仅临时切换不写注册表，关游戏或关工具箱均自动恢复）`;
  }
}

async function toggleApexResSync() {
  const chk = document.getElementById('apexResSyncChk');
  const enabled = !!(chk && chk.checked);
  const d = await api('/api/apex/res_sync/toggle', { enabled });
  toast(d.msg || d.error || (enabled ? '已开启自动切拉伸' : '已关闭'));
  loadApexResSyncStatus();
}

async function launchApexWithRes() {
  const btn = document.getElementById('apexResLaunchBtn');
  if (btn) { btn.disabled = true; btn.textContent = '⏳ 正在切分辨率并启动...'; }
  try {
    const d = await api('/api/apex/res_sync/launch', {});
    toast(d.msg || d.error || '已触发启动');
    loadApexResSyncStatus();
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '🚀 切拉伸并启动 Apex'; }
  }
}

async function restoreNativeDisplay() {
  const d = await api('/api/apex/res_sync/restore', {});
  toast(d.msg || d.error || '已恢复原生桌面');
  loadApexResSyncStatus();
}

function applyApexResPreset(val) {
  if (!val || !val.includes('x')) return;
  const [w, h] = val.split('x');
  if (typeof v_w !== 'undefined') v_w.value = w;
  if (typeof v_h !== 'undefined') v_h.value = h;
  toast(`已填入分辨率 ${w} × ${h}，记得点「备份并写入 videoconfig.txt」`);
}


// ==================== Apex 压枪轨迹悬浮窗 ====================
let _recoilCurrentWeapon = 'havoc';

let _apexPatterns = [];

function drawApexPattern() {
  const canvas = document.getElementById('apexPattern');
  const weapon = _apexPatterns.find(w => w.id === _recoilCurrentWeapon);
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const { width, height } = canvas;
  ctx.clearRect(0, 0, width, height);
  const caption = document.getElementById('apexPatternLabel');
  if (!weapon?.points?.length) {
    caption.textContent = '暂无轨迹数据';
    return;
  }
  const scale = Number(document.getElementById('recoilScale').value);
  caption.textContent = weapon.short + ' · ' + scale.toFixed(2) + '×';
  // Keep the reference grid fixed as the scale slider moves.
  const extent = Math.max(...weapon.points.flat().map(Math.abs), 1);
  const unit = (height - 44) / (extent * 2.5);
  const start = [width / 2, 22];
  const pts = weapon.points.map(([x, y]) => [start[0] + x * unit * scale, start[1] + y * unit * scale]);
  ctx.lineWidth = 1;
  ctx.strokeStyle = 'rgba(186,170,255,.16)';
  ctx.beginPath();
  for (let x = 0; x <= width; x += 40) { ctx.moveTo(x, 0); ctx.lineTo(x, height); }
  for (let y = 22; y < height; y += 40) { ctx.moveTo(0, y); ctx.lineTo(width, y); }
  ctx.stroke();
  ctx.strokeStyle = weapon.color;
  ctx.lineWidth = 4;
  ctx.lineJoin = 'round';
  ctx.beginPath();
  ctx.moveTo(...pts[0]);
  for (let i = 1; i < pts.length - 1; i++) {
    const [x,y] = pts[i], [nx,ny] = pts[i+1];
    ctx.quadraticCurveTo(x, y, (x+nx)/2, (y+ny)/2);
  }
  ctx.lineTo(...pts[pts.length-1]);
  ctx.stroke();
  for (const i of [0, pts.length-1]) {
    ctx.fillStyle = i ? '#e7c888' : '#f6f3ff';
    ctx.beginPath();
    ctx.arc(...pts[i], 7, 0, Math.PI * 2);
    ctx.fill();
  }
}

function showApexPatterns(grid, data) {
  if (!document.getElementById('apexPattern')) {
    grid.parentElement.style.cssText += ';display:flex;flex-wrap:wrap;gap:12px;align-items:center;';
    const choices = document.createElement('div');
    choices.style.flex = '1 1 260px';
    grid.parentElement.append(choices);
    choices.append(grid.previousElementSibling, grid);
    choices.insertAdjacentHTML('afterend', `
      <figure style="margin:0 auto;text-align:center;font-size:12px;color:var(--text-sub)">
        <canvas id="apexPattern" width="320" height="360" aria-label="轨迹预览，白点起始，金点结束"
          style="display:block;width:160px;height:180px;border:1px solid var(--border);border-radius:10px;background:#0b0e1f"></canvas>
        <figcaption id="apexPatternLabel" style="margin-top:6px"></figcaption>
        <div id="apexPatternError" role="status" style="color:#fcd34d"></div>
      </figure>`);
    document.getElementById('recoilScale').addEventListener('input', drawApexPattern);
  }
  document.getElementById('apexPatternError').textContent = data.patterns_error || '';
  _apexPatterns = data.weapons;
  drawApexPattern();
}

async function loadApexRecoilStatus() {
  const d = await api('/api/apex/recoil/status');
  if (!d || !d.ok) return;
  const badge = document.getElementById('apexRecoilBadge');
  const btn = document.getElementById('btnApexRecoilToggle');
  const cfg = d.cfg || {};
  const live = d.live || {};
  _recoilCurrentWeapon = live.weapon || cfg.weapon || 'havoc';

  if (badge) {
    if (d.running) {
      badge.textContent = `✦ 运行中 · ${live.weapon_name || _recoilCurrentWeapon}`;
      badge.className = 'pill pill-ok';
    } else {
      badge.textContent = '未启动';
      badge.className = 'pill';
    }
  }
  if (btn) {
    btn.textContent = d.running ? '⏹ 关闭压枪轨迹悬浮窗' : '✦ 启动压枪轨迹悬浮窗';
    btn.className = d.running ? 'btn btn-danger' : 'btn btn-primary';
  }
  document.querySelectorAll('input[name="recoilMode"]').forEach(r => {
    r.checked = (r.value === (cfg.mode || 'dynamic'));
  });
  const chkAuto = document.getElementById('recoilAutoDetect');
  if (chkAuto) chkAuto.checked = cfg.auto_detect !== false;
  const chkPill = document.getElementById('recoilShowPill');
  if (chkPill) chkPill.checked = cfg.show_hud_pill !== false;

  const sc = Number(cfg.scale || 1.0);
  const elSc = document.getElementById('recoilScale');
  const elScV = document.getElementById('recoilScaleVal');
  if (elSc) elSc.value = sc;
  if (elScV) elScV.textContent = sc.toFixed(2) + 'x';

  const op = Number(cfg.opacity || 0.82);
  const elOp = document.getElementById('recoilOpacity');
  const elOpV = document.getElementById('recoilOpacityVal');
  if (elOp) elOp.value = op;
  if (elOpV) elOpV.textContent = Math.round(op * 100) + '%';

  const elOx = document.getElementById('recoilOffX');
  const elOy = document.getElementById('recoilOffY');
  if (elOx) elOx.value = cfg.offset_x || 0;
  if (elOy) elOy.value = cfg.offset_y || 0;

  const hint = document.getElementById('recoilOcrHint');
  if (hint) {
    if (d.running) {
      hint.textContent = live.last_ocr_text
        ? `最近右下角 OCR 识别：「${live.last_ocr_text}」${live.last_detected_weapon ? ' → 已匹配 ' + live.last_detected_weapon : ''}`
        : `悬浮窗运行中 · OCR 引擎${live.ocr_ready ? '已就绪' : '初始化中'}（进 Apex 无边框窗口后自动识别右下角枪名）`;
    } else {
      hint.textContent = '当前未启动；点击上方按钮即可启动，或点「测试右下角识枪」验证 OCR';
    }
  }

  const grid = document.getElementById('recoilWeaponGrid');
  if (grid && Array.isArray(d.weapons)) {
    showApexPatterns(grid, d);
    grid.innerHTML = d.weapons.map(w => {
      const active = w.id === _recoilCurrentWeapon;
      return `<button type="button" class="btn btn-sm ${active ? 'btn-primary' : ''}" onclick="selectApexRecoilWeapon('${w.id}')">${_escH(w.short)} <span style="opacity:0.75;font-size:10px;">${_escH(w.hotkey)}</span></button>`;
    }).join('');
  }
}

async function selectApexRecoilWeapon(wid) {
  _recoilCurrentWeapon = wid;
  drawApexPattern();
  document.querySelectorAll('#recoilWeaponGrid button').forEach((btn, i) => {
    btn.classList.toggle('btn-primary', _apexPatterns[i]?.id === wid);
  });
  if (!await saveApexRecoilCfg(wid)) await loadApexRecoilStatus();
}

async function saveApexRecoilCfg(overrideWeapon) {
  const modeEl = document.querySelector('input[name="recoilMode"]:checked');
  const payload = {
    weapon: overrideWeapon || _recoilCurrentWeapon,
    mode: modeEl ? modeEl.value : 'dynamic',
    auto_detect: !!(document.getElementById('recoilAutoDetect') && document.getElementById('recoilAutoDetect').checked),
    show_hud_pill: !!(document.getElementById('recoilShowPill') && document.getElementById('recoilShowPill').checked),
    scale: Number((document.getElementById('recoilScale') || {}).value || 1.0),
    opacity: Number((document.getElementById('recoilOpacity') || {}).value || 0.82),
    offset_x: Number((document.getElementById('recoilOffX') || {}).value || 0),
    offset_y: Number((document.getElementById('recoilOffY') || {}).value || 0),
  };
  const d = await api('/api/apex/recoil/config', payload);
  if (d && (d.msg || d.error)) toast(d.msg || d.error);
  return d?.ok;
}

async function toggleApexRecoilOverlay(action) {
  const d = await api('/api/apex/recoil/toggle', { action: action || 'toggle' });
  toast((d && (d.msg || d.error)) || '已操作');
  setTimeout(loadApexRecoilStatus, 400);
}

async function testApexRecoilOcr() {
  toast('🔍 正在截取屏幕右下角并用 Windows OCR 识别...');
  const d = await api('/api/apex/recoil/test_ocr', {});
  const hint = document.getElementById('recoilOcrHint');
  if (!d || !d.ok) {
    toast((d && d.error) || 'OCR 测试失败');
    return;
  }
  const msg = d.detected_name
    ? `识别成功：${d.detected_name}（原始文字：${d.ocr_text}）`
    : (d.ocr_text ? `识别到文字「${d.ocr_text}」，未匹配到 Apex 枪名` : '右下角区域当前未检测到文字（请切到 Apex 无边框游戏画面后重试）');
  if (hint) hint.textContent = msg;
  toast(msg);
}


// --- APEX FULL VIDEOCONFIG & INTERACTIVE KEYBIND EDITOR ---
let _apexVideoAll = [];
let _apexBindsAll = [];
let _apexBindsReady = false;
let _apexConvarsAll = [];
let _capturingBindIdx = -1;

function _escH(s) {
  return String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function renderApexVideoAll() {
  const grid = document.getElementById('apexVideoAllGrid');
  const cnt = document.getElementById('apexVideoAllCount');
  if (cnt) cnt.textContent = String(_apexVideoAll.length);
  if (!grid) return;
  const kw = (document.getElementById('apexVcSearch')?.value || '').trim().toLowerCase();
  const grp = document.getElementById('apexVcGroup')?.value || 'ALL';
  const rows = _apexVideoAll.map((it, idx) => ({ it, idx })).filter(({ it }) => {
    if (grp !== 'ALL' && it.group !== grp) return false;
    if (!kw) return true;
    return (it.key || '').toLowerCase().includes(kw) || (it.label || '').toLowerCase().includes(kw) || (it.desc || '').toLowerCase().includes(kw);
  });
  grid.innerHTML = rows.map(({ it, idx }) => `
    <div style="padding:8px 10px;border-radius:10px;background:rgba(14,16,36,0.58);border:1px solid rgba(186,170,255,0.16);display:flex;flex-direction:column;gap:4px;">
      <div class="row" style="justify-content:space-between;gap:6px;">
        <strong style="font-size:12px;color:#fff;">${_escH(it.label)}</strong>
        <span class="pill" style="font-size:10px;padding:1px 6px;">${_escH(it.group)}</span>
      </div>
      <div style="font-size:10.5px;color:var(--text-sub);word-break:break-all;">${_escH(it.key)} · ${_escH(it.desc || '')}</div>
      <input class="input" style="padding:4px 8px;font-size:12px;" value="${_escH(it.value)}" oninput="_apexVideoAll[${idx}].value = this.value">
    </div>
  `).join('') || '<div style="color:var(--text-sub);font-size:12px;padding:10px;">无匹配参数</div>';
}

async function saveApexVideoAll() {
  if (!_apexVideoAll.length) { toast('未读取到 videoconfig.txt 参数'); return; }
  const map = {};
  _apexVideoAll.forEach(it => { map[it.key] = String(it.value ?? ''); });
  const d = await api('/api/apex/apply_video', { video_all: map, lock_readonly: true });
  toast(d.msg || d.error || '已保存');
  if (!d.ok) return;
  loadApexStatus();
  loadOverview();
}

function _mapDomEventToApexKey(e) {
  const code = e.code || '';
  const map = {
    Space: 'SPACE', ShiftLeft: 'LSHIFT', ShiftRight: 'RSHIFT',
    ControlLeft: 'LCTRL', ControlRight: 'RCTRL', AltLeft: 'LALT', AltRight: 'RALT',
    CapsLock: 'CAPSLOCK', Tab: 'TAB', Enter: 'ENTER', Escape: 'ESCAPE',
    Backspace: 'BACKSPACE', Insert: 'INS', Delete: 'DEL', Home: 'HOME', End: 'END',
    PageUp: 'PGUP', PageDown: 'PGDN', ArrowUp: 'UPARROW', ArrowDown: 'DOWNARROW',
    ArrowLeft: 'LEFTARROW', ArrowRight: 'RIGHTARROW', Backquote: '`',
    Minus: '-', Equal: '=', BracketLeft: '[', BracketRight: ']', Backslash: '\\',
    Semicolon: ';', Quote: "'", Comma: ',', Period: '.', Slash: '/',
  };
  if (map[code]) return map[code];
  if (/^Key([A-Z])$/.test(code)) return code.slice(3).toLowerCase();
  if (/^Digit([0-9])$/.test(code)) return code.slice(5);
  if (/^F([1-9]|1[0-2])$/.test(code)) return code;
  if (/^Numpad([0-9])$/.test(code)) return 'KP_' + code.slice(6);
  return (e.key || '').length === 1 ? e.key.toLowerCase() : '';
}

function startApexBindCapture(idx) {
  _capturingBindIdx = idx;
  const tip = document.getElementById('apexBindCaptureTip');
  const item = _apexBindsAll[idx];
  if (tip && item) {
    tip.style.display = 'block';
    tip.textContent = `⌨️ 正在为「${item.label}」录入新按键：请直接按键盘按键、鼠标侧键/中键或滚轮（按 Esc 取消）...`;
  }
  renderApexBindsAll();
  const cleanup = () => {
    window.removeEventListener('keydown', onKey, true);
    window.removeEventListener('mousedown', onMouse, true);
    window.removeEventListener('wheel', onWheel, true);
    _capturingBindIdx = -1;
    if (tip) tip.style.display = 'none';
    renderApexBindsAll();
  };
  const applyKey = (k) => {
    if (k && _apexBindsAll[idx]) {
      _apexBindsAll[idx].key = k;
      toast(`已录入「${_apexBindsAll[idx].label}」 -> ${k}（点右上角保存生效）`);
    }
    cleanup();
  };
  const onKey = (e) => {
    e.preventDefault(); e.stopPropagation();
    if (e.code === 'Escape') { cleanup(); return; }
    const k = _mapDomEventToApexKey(e);
    if (k) applyKey(k);
  };
  const onMouse = (e) => {
    e.preventDefault(); e.stopPropagation();
    const mMap = { 0: 'MOUSE1', 1: 'MOUSE3', 2: 'MOUSE2', 3: 'MOUSE4', 4: 'MOUSE5' };
    if (mMap[e.button]) applyKey(mMap[e.button]);
  };
  const onWheel = (e) => {
    e.preventDefault(); e.stopPropagation();
    applyKey(e.deltaY < 0 ? 'MWHEELUP' : 'MWHEELDOWN');
  };
  window.addEventListener('keydown', onKey, true);
  window.addEventListener('mousedown', onMouse, true);
  window.addEventListener('wheel', onWheel, { capture: true, passive: false });
}

function addApexCustomBind() {
  _apexBindsAll.unshift({
    kind: 'bind_US_standard',
    key: 'f',
    action: '+use',
    slot: 0,
    label: '自定义绑定',
    category: '技能互动',
  });
  renderApexBindsAll();
  toast('已在顶部添加一条自定义绑定，可直接改键或改指令');
}

function removeApexBind(idx) {
  _apexBindsAll.splice(idx, 1);
  renderApexBindsAll();
}

function renderApexBindsAll() {
  const grid = document.getElementById('apexBindsAllGrid');
  const cnt = document.getElementById('apexBindCount');
  if (cnt) cnt.textContent = String(_apexBindsAll.length);
  if (!grid) return;
  const kw = (document.getElementById('apexBindSearch')?.value || '').trim().toLowerCase();
  const cat = document.getElementById('apexBindCat')?.value || 'ALL';
  const rows = _apexBindsAll.map((b, idx) => ({ b, idx })).filter(({ b }) => {
    if (cat !== 'ALL' && b.category !== cat) return false;
    if (!kw) return true;
    return (b.key || '').toLowerCase().includes(kw) || (b.action || '').toLowerCase().includes(kw) || (b.label || '').toLowerCase().includes(kw);
  });
  grid.innerHTML = rows.map(({ b, idx }) => {
    const active = _capturingBindIdx === idx;
    return `
      <div style="padding:7px 10px;border-radius:10px;background:rgba(14,16,36,0.58);border:1px solid ${active ? 'var(--star-gold)' : 'rgba(186,170,255,0.16)'};display:flex;align-items:center;gap:8px;">
        <div style="flex:1;min-width:0;">
          <div style="font-size:12px;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${_escH(b.label)}">${_escH(b.label)}</div>
          <input class="input" style="margin-top:3px;padding:2px 6px;font-size:10.5px;color:#cfc7f2;" value="${_escH(b.action)}" oninput="_apexBindsAll[${idx}].action=this.value">
        </div>
        <button type="button" class="btn ${active ? 'btn-gold' : 'btn-primary'} btn-sm" style="min-width:74px;font-family:monospace;" onclick="startApexBindCapture(${idx})" title="点击后直接按键盘或鼠标键录入">${active ? '请按键...' : _escH(b.key)}</button>
        <button type="button" class="btn btn-sm" style="padding:4px 6px;" onclick="removeApexBind(${idx})" title="删除此绑定">✕</button>
      </div>
    `;
  }).join('') || '<div style="color:var(--text-sub);font-size:12px;padding:10px;">无匹配键位</div>';
}

function renderApexConvarsAll() {
  const grid = document.getElementById('apexConvarsAllGrid');
  const cnt = document.getElementById('apexConvarCount');
  if (cnt) cnt.textContent = String(_apexConvarsAll.length);
  if (!grid) return;
  grid.innerHTML = _apexConvarsAll.map((c, idx) => `
    <div style="padding:7px 10px;border-radius:10px;background:rgba(14,16,36,0.55);border:1px solid rgba(186,170,255,0.14);display:flex;flex-direction:column;gap:3px;">
      <div style="font-size:11.5px;color:#fff;">${_escH(c.label)}</div>
      <div style="font-size:10px;color:var(--text-sub);">${_escH(c.key)}</div>
      <input class="input" style="padding:3px 7px;font-size:12px;" value="${_escH(c.value)}" oninput="_apexConvarsAll[${idx}].value=this.value">
    </div>
  `).join('');
}

async function saveApexFullSettings() {
  if (!_apexBindsReady) return toast('尚未读到 settings.cfg，已取消保存');
  const convMap = {};
  _apexConvarsAll.forEach(c => { convMap[c.key] = String(c.value ?? ''); });
  const d = await api('/api/apex/apply_settings', {
    binds: _apexBindsAll,
    convars_all: convMap,
    lock_readonly: true,
  });
  toast(d.msg || d.error || '已保存');
  if (!d.ok) return;
  loadApexStatus();
  loadOverview();
}
