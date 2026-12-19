async function loadCs2Status() {
  const d = await api('/api/cs2/status');
  document.getElementById('autoexecEditor').value = d.autoexec || '';
  loadCs2Cfgs(false);
  loadCs2Cloud(_cs2CloudAccountId);
  loadCs2ResSyncStatus();
  if (d.download_dir) document.getElementById('dlDirInput').value = d.download_dir;
  if (d.quick) {
    vm_fov.value = d.quick.vm_fov; vm_fov_l.textContent = d.quick.vm_fov;
    vm_x.value = d.quick.vm_x; vm_x_l.textContent = d.quick.vm_x;
    vm_y.value = d.quick.vm_y; vm_y_l.textContent = d.quick.vm_y;
    vm_z.value = d.quick.vm_z; vm_z_l.textContent = d.quick.vm_z;
    if (typeof c_rgb_mode !== 'undefined') c_rgb_mode.value = (d.quick.rgb_mode === 'off' ? 'off' : ((d.quick.rgb_mode || d.quick.rgb_hud || d.quick.rgb_fire) ? 'keys' : 'off'));
    c_jt.checked = !!d.quick.jumpthrow_n;
    c_tp.checked = !!d.quick.thirdperson_v;
  }
  const badge = document.getElementById('cs2PureBadge');
  const pureTxt = d.is_pure ? '🛡️ 当前：纯净模式' : `✦ 已直接加载 ${d.mounted.length} 个 Mod`;
  const pureCls = 'pill ' + (d.is_pure ? 'pill-ok' : 'pill-pink');
  badge.textContent = pureTxt;
  badge.className = pureCls;
  const whBadge = document.getElementById('whPureBadge');
  if (whBadge) { whBadge.textContent = pureTxt; whBadge.className = pureCls; }
  const whCnt = document.getElementById('whLocalCount');
  if (whCnt) whCnt.textContent = String((d.mods || []).length);
  window._localModNames = (d.mods || []).map(m => String(m.title || m.name || '').toLowerCase());
  const box = document.getElementById('modList');
  if (!d.mods || !d.mods.length) {
    box.innerHTML = '<div style="color:var(--text-sub);font-size:12px;padding:6px 0;">Mod 仓库为空。在右侧点「扫描压缩包」即可自动解压入库。</div>';
  } else {
    box.innerHTML = d.mods.map(m => {
      const widText = (m.workshop_ids && m.workshop_ids.length) ? `工坊 ${m.workshop_ids.join(',')}` : '本地 VPK';
      let tagHtml = `<span class="pill" style="margin-left:auto">${m.is_dir ? '文件夹' : 'VPK包'}</span>`;
      if (m.is_vpkmod) {
        if (m.active_in_vpk) {
          tagHtml = `<span class="pill pill-ok" style="margin-left:auto">✦ 已生效 · ${widText}</span>`;
        } else if (m.needs_reapply) {
          tagHtml = `<button type="button" class="btn btn-gold btn-sm" style="margin-left:auto" data-mod="${_escAttr(m.name)}" onclick="event.preventDefault();event.stopPropagation();quickLoadSingleMod(this.dataset.mod)">↻ 工坊更新·一键重装</button>`;
        } else if (!m.workshop_ready) {
          tagHtml = `<span class="pill pill-gold" style="margin-left:auto">缺${widText}</span>`;
        } else {
          tagHtml = `<button type="button" class="btn btn-primary btn-sm" style="margin-left:auto" data-mod="${_escAttr(m.name)}" onclick="event.preventDefault();event.stopPropagation();quickLoadSingleMod(this.dataset.mod)">✦ 直接加载</button>`;
        }
      }
      return `
      <label class="row" style="padding:8px 11px;background:rgba(14,16,36,0.55);border-radius:10px;cursor:pointer;gap:10px;">
        <input type="checkbox" class="mod-chk" value="${_escAttr(m.name)}" ${m.enabled ? 'checked' : ''}>
        ${m.thumb ? `<img src="${m.thumb}" style="width:48px;height:30px;object-fit:cover;border-radius:6px;border:1px solid rgba(186,170,255,0.28);" alt="预览">` : ''}
        <div style="flex:1;min-width:0;">
          <div style="font-size:12.5px;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${m.title || m.name}</div>
          <div style="font-size:11px;color:var(--text-sub);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${m.title ? m.name + ' · ' : ''}${m.is_vpkmod ? widText + ' · 支持直接加载与永久守护' : '标准 VPK'}</div>
        </div>
        ${tagHtml}
      </label>`;
    }).join('');
  }
  const whGrid = document.getElementById('warehouseLocalGrid');
  if (whGrid) {
    if (!d.mods || !d.mods.length) {
      whGrid.innerHTML = '<div style="color:var(--text-sub);font-size:12px;padding:8px;">本地仓库暂无已下载 Mod，请在下方一键抢存或把 .vpkmod 放入 mods 文件夹。</div>';
    } else {
      whGrid.innerHTML = d.mods.map(m => {
        const widText = (m.workshop_ids && m.workshop_ids.length) ? `工坊 ${m.workshop_ids.join(',')}` : '本地 VPK';
        const btnHtml = m.active_in_vpk
          ? `<span class="pill pill-ok">✦ 已生效</span>`
          : `<button type="button" class="btn btn-primary btn-sm" data-mod="${_escAttr(m.name)}" onclick="quickLoadSingleMod(this.dataset.mod)">✦ 直接加载</button>`;
        return `
        <div style="padding:10px 12px;border-radius:12px;background:rgba(14,16,36,0.62);border:1px solid rgba(186,170,255,0.18);display:flex;flex-direction:column;gap:8px;">
          <div class="row" style="gap:10px;align-items:center;">
            ${m.thumb ? `<img src="${m.thumb}" style="width:62px;height:38px;object-fit:cover;border-radius:7px;border:1px solid rgba(186,170,255,0.3);" alt="预览">` : '<div style="width:62px;height:38px;border-radius:7px;background:rgba(186,170,255,0.12);display:flex;align-items:center;justify-content:center;font-size:18px;">📦</div>'}
            <div style="flex:1;min-width:0;">
              <div style="font-size:13px;font-weight:600;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="${_escAttr(m.title || m.name)}">${m.title || m.name}</div>
              <div style="font-size:11px;color:var(--text-sub);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${widText} · ${m.is_vpkmod ? '永久守护' : 'VPK'}</div>
            </div>
          </div>
          <div class="row" style="justify-content:space-between;margin-top:auto;">
            <span class="pill" style="font-size:10.5px;">已下载本地</span>
            ${btnHtml}
          </div>
        </div>`;
      }).join('');
    }
  }
}
async function scanDownloads() {
  const d = await api('/api/cs2/mods/scan_downloads', {dir: document.getElementById('dlDirInput').value});
  const box = document.getElementById('dlList');
  if (!d.ok) { box.innerHTML = `<div style="color:var(--err)">${d.error}</div>`; return; }
  if (!d.files.length) { box.innerHTML = '该目录里暂未找到可导入的压缩包或 Mod 文件。'; return; }
  box.innerHTML = d.files.map(f => `
    <div class="row" style="justify-content:space-between;padding:6px 9px;background:rgba(14,16,36,0.55);border-radius:8px;">
      <div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:250px;" title="${f.name}">${f.name} ${f.size_mb ? `<span style="opacity:0.65">(${f.size_mb}MB)</span>` : ''}</div>
      <button class="btn btn-gold btn-sm" onclick='importMod(${JSON.stringify(f.path)})'>一键解压入库</button>
    </div>
  `).join('');
}
async function importMod(path) {
  toast('正在自动解压并导入到 mods 仓库...');
  const d = await api('/api/cs2/mods/import', {path});
  toast(d.msg || d.error);
  if (d.ok) { loadCs2Status(); loadOverview(); }
}
async function saveCs2Quick() {
  const d = await api('/api/cs2/save_quick', {
    vm_fov: vm_fov.value, vm_x: vm_x.value, vm_y: vm_y.value, vm_z: vm_z.value,
    rgb_mode: (typeof c_rgb_mode !== 'undefined' ? c_rgb_mode.value : 'keys'), jumpthrow_n: c_jt.checked, thirdperson_v: c_tp.checked,
  });
  toast(d.msg || d.error); loadCs2Status();
}

async function launchSourceBox(name) {
  const d = await api('/api/cs2/sourcebox', {name});
  toast(d.msg || d.error || '已触发 SourceBox');
}

async function quickLoadSingleMod(name) {
  document.querySelectorAll('.mod-chk').forEach(x => { if (x.value === name) x.checked = true; });
  await applyCs2Mods(false);
}

async function applyCs2Mods(pure) {
  const btnApply = document.getElementById('btnApplyCs2Mods');
  const btnPure = document.getElementById('btnPureCs2Mods');
  if (btnApply) { btnApply.disabled = true; btnApply.textContent = pure ? '✦ 一键直接加载 Mod' : '⏳ 正在缝合加载 Mod...'; }
  if (btnPure) { btnPure.disabled = true; btnPure.textContent = pure ? '⏳ 正在还原纯净模式...' : '🛡️ 一键切回纯净模式'; }
  toast(pure ? '正在还原纯净模式与创意工坊原始 VPK...' : '正在直接缝合加载所选 Mod（约需 15-45 秒，请勿启动 CS2）...');
  try {
    const enabled = [...document.querySelectorAll('.mod-chk:checked')].map(x => x.value);
    const d = await api('/api/cs2/mods/apply', {enabled, pure});
    toast(d.msg || d.error);
    await loadCs2Status();
    await loadOverview();
  } finally {
    if (btnApply) { btnApply.disabled = false; btnApply.textContent = '✦ 一键直接加载 Mod'; }
    if (btnPure) { btnPure.disabled = false; btnPure.textContent = '🛡️ 一键切回纯净模式'; }
  }
}

async function reapplyCs2Mods() {
  const btn = document.getElementById('btnReapplyCs2Mods');
  if (btn) { btn.disabled = true; btn.textContent = '⏳ 校验中...'; }
  toast('↻ 正在校验工坊 VPK 与 Mod 生效状态...');
  try {
    const d = await api('/api/cs2/mods/reapply', {force: false});
    toast(d.msg || d.error || '校验完成');
    await loadCs2Status();
    await loadOverview();
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '↻ 校验/守护重装'; }
  }
}

async function saveAutoexec() { const d = await api('/api/cs2/save_autoexec', {content: document.getElementById('autoexecEditor').value}); toast(d.msg || d.error); }


let _cs2CurrentCfgPath = '';
async function loadCs2Cfgs(forceRead) {
  const sel = document.getElementById('cs2CfgSelect');
  if (!sel) return;
  const d = await api('/api/cs2/cfgs');
  if (!d.ok || !d.files || !d.files.length) return;
  const prev = _cs2CurrentCfgPath || d.files[0].path;
  sel.innerHTML = d.files.map(f => `<option value="${f.path.replace(/"/g, '&quot;')}">[${f.group}] ${f.label} (${f.size}B)</option>`).join('');
  const chosen = d.files.find(f => f.path === prev) ? prev : d.files[0].path;
  sel.value = chosen;
  _cs2CurrentCfgPath = chosen;
  const badge = document.getElementById('cs2CfgPathBadge');
  if (badge) badge.textContent = chosen;
  if (forceRead || chosen.toLowerCase().indexOf('autoexec.cfg') === -1) await selectCs2Cfg(chosen);
}
async function selectCs2Cfg(path) {
  if (!path) return;
  _cs2CurrentCfgPath = path;
  const badge = document.getElementById('cs2CfgPathBadge');
  if (badge) badge.textContent = path;
  const d = await api('/api/cs2/cfg/read', {path});
  if (d.ok) document.getElementById('autoexecEditor').value = d.content || '';
  else toast(d.error || '读取 CFG 失败');
}
async function saveSelectedCs2Cfg() {
  const content = document.getElementById('autoexecEditor').value;
  if (_cs2CurrentCfgPath) {
    const d = await api('/api/cs2/cfg/save', {path: _cs2CurrentCfgPath, content});
    toast(d.msg || d.error);
    if (d.ok && _cs2CurrentCfgPath.toLowerCase().endsWith('autoexec.cfg')) loadCs2Status();
  } else {
    await saveAutoexec();
  }
}


let _cs2CloudBinds = [];
let _cs2CloudAccountId = '';
let _cs2VideoAll = [];
let _cs2VideoDirty = {};
let _cs2ConvarsAll = [];
let _cs2ConvarsDirty = {};
let _cs2MachineAll = [];
let _cs2MachineDirty = {};
let _cs2XhBg = 'mirage';
let _cs2BindCaptureCleanup = null;

const _clBoolMap = [
  ['cl_left','cl_prefer_lefthanded','bool'],['cl_xh_recoil','cl_crosshair_recoil','bool'],
  ['cl_xh_dot','cl_crosshairdot','bool'],['cl_xh_t','cl_crosshair_t','bool'],
  ['cl_xh_out','cl_crosshair_drawoutline','01'],['cl_rezoom','cl_sniper_auto_rezoom','bool'],
  ['cl_loadout','cl_showloadout','bool'],['cl_radar_ctr','cl_radar_always_centered','bool'],
  ['cl_tracers','r_drawtracers_firstperson','bool'],['cl_buildinfo','r_show_build_info','bool'],
  ['cl_usebuy','cl_use_opens_buy_menu','bool'],['cl_console','con_enable','bool'],
  ['cl_g_smoke','cl_grenadecrosshair_smoke','bool'],['cl_g_flash','cl_grenadecrosshair_flash','bool'],
  ['cl_g_fire','cl_grenadecrosshair_fire','bool'],['cl_g_he','cl_grenadecrosshair_explosive','bool'],
  ['cl_g_decoy','cl_grenadecrosshair_decoy','bool']
];
const _clValMap = [
  ['cl_sens','sensitivity','1.25'],['cl_zoom','zoom_sensitivity_ratio','1'],
  ['cl_xh_size','cl_crosshairsize','3.9'],['cl_xh_thick','cl_crosshairthickness','0.6'],
  ['cl_xh_gap','cl_crosshairgap','-2'],['cl_xh_alpha','cl_crosshairalpha','255'],
  ['cl_xh_out_thick','cl_crosshair_outlinethickness','1'],
  ['cl_xh_style','cl_crosshairstyle','4'],['cl_silencer','cl_silencer_mode','0'],
  ['cl_sniper_w','cl_crosshair_sniper_width','1'],['cl_gren_delay','cl_grenadecrosshairdelay_smoke','2']
];

function _rgbHex(r,g,b){const h=n=>Math.max(0,Math.min(255,parseInt(n||0,10)||0)).toString(16).padStart(2,'0');return '#'+h(r)+h(g)+h(b);}
function _isT(v){return v==='true'||v==='1'||v===true;}
function _escAttr(s){return String(s??'').replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;');}

function switchCs2CloudTab(tab) {
  for (const t of ['quick', 'video', 'all', 'binds']) {
    const pane = document.getElementById('cs2ClPane_' + t);
    const btn = document.getElementById('cs2ClTab_' + t);
    if (pane) pane.style.display = (t === tab) ? '' : 'none';
    if (btn) btn.className = 'btn btn-sm' + (t === tab ? ' btn-primary' : '');
  }
  if (tab === 'quick') drawCs2CrosshairPreview();
  if (tab === 'video') renderCs2VideoAll();
  if (tab === 'all') renderCs2ConvarsAll();
  if (tab === 'binds') renderCloudBindings();
}

function setCs2XhBg(bg) {
  _cs2XhBg = bg;
  drawCs2CrosshairPreview();
}

function drawCs2CrosshairPreview() {
  const cv = document.getElementById('cs2XhCanvas');
  if (!cv) return;
  for(const key of ['size','thick','gap','alpha','out_thick']) {
    const slider=document.getElementById('slider_'+key);
    const value=xhEl(key).value;
    if(value!=='') {
      slider.max=Math.max(Number(slider.max),Number(value));
      slider.min=Math.min(Number(slider.min),Number(value));
      slider.value=value;
    }
  }
  const dynamic=['2','5'].includes(xhEl('style').value);
  document.getElementById('xhFire').disabled=!dynamic;
  const ctx = cv.getContext('2d');
  const w = cv.width, h = cv.height;
  const cx = Math.floor(w / 2), cy = Math.floor(h / 2);

  // Background
  if (_cs2XhBg === 'mirage') {
    const g = ctx.createLinearGradient(0, 0, 0, h);
    g.addColorStop(0, '#d8c29d');
    g.addColorStop(0.55, '#c4a97e');
    g.addColorStop(1, '#9f845e');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
    // Subtle sandstone wall texture lines
    ctx.fillStyle = 'rgba(90,65,40,0.12)';
    for (let y = 24; y < h; y += 32) ctx.fillRect(0, y, w, 1);
  } else if (_cs2XhBg === 'dark') {
    const g = ctx.createLinearGradient(0, 0, w, h);
    g.addColorStop(0, '#181c26');
    g.addColorStop(1, '#262b38');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
  } else if (_cs2XhBg === 'sky') {
    const g = ctx.createLinearGradient(0, 0, 0, h);
    g.addColorStop(0, '#62a4e8');
    g.addColorStop(1, '#c9e4ff');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
  } else {
    ctx.fillStyle = '#1b1f2a';
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = 'rgba(255,255,255,0.08)';
    ctx.lineWidth = 1;
    for (let x = 0; x < w; x += 16) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke(); }
    for (let y = 0; y < h; y += 16) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke(); }
  }

  // Subtle target silhouette ring for visual reference
  ctx.strokeStyle = 'rgba(255,255,255,0.12)';
  ctx.lineWidth = 1;
  ctx.beginPath(); ctx.arc(cx, cy, 42, 0, Math.PI * 2); ctx.stroke();

  const size = Math.max(0, parseFloat(document.getElementById('cl_xh_size')?.value ?? '3') || 0);
  const thick = Math.max(0.5, parseFloat(document.getElementById('cl_xh_thick')?.value ?? '1') || 0.5);
  const gap = parseFloat(document.getElementById('cl_xh_gap')?.value ?? '-2');
  const safeGap = Number.isFinite(gap) ? gap : -2;
  const alphaVal = Math.max(0, Math.min(255, parseInt(document.getElementById('cl_xh_alpha')?.value ?? '255', 10) || 0));
  const dot = !!document.getElementById('cl_xh_dot')?.checked;
  const tShape = !!document.getElementById('cl_xh_t')?.checked;
  const outline = !!document.getElementById('cl_xh_out')?.checked;
  const outThick = Math.max(0.5, parseFloat(document.getElementById('cl_xh_out_thick')?.value ?? '1') || 1);
  const hex = (document.getElementById('cl_xh_color')?.value || '#00ff00').replace('#', '');
  const r = parseInt(hex.slice(0, 2), 16) || 0;
  const g = parseInt(hex.slice(2, 4), 16) || 0;
  const b = parseInt(hex.slice(4, 6), 16) || 0;
  const a = alphaVal / 255;

  // CS2 2x preview pixel scaling
  const scale = 2.0;
  const lenPx = size * 2.0 * scale;
  const thickPx = Math.max(1, thick * 2.0 * scale);
  const gapPx = Math.max(0, (safeGap + 4) * scale) + (dynamic?spreadPx:0);
  const outPx = outline ? Math.max(1, outThick * scale) : 0;

  const rects = [];
  if (lenPx > 0.2) {
    // Left
    rects.push([cx - gapPx - lenPx, cy - thickPx / 2, lenPx, thickPx]);
    // Right
    rects.push([cx + gapPx, cy - thickPx / 2, lenPx, thickPx]);
    // Bottom
    rects.push([cx - thickPx / 2, cy + gapPx, thickPx, lenPx]);
    // Top (skip when T-shape)
    if (!tShape) {
      rects.push([cx - thickPx / 2, cy - gapPx - lenPx, thickPx, lenPx]);
    }
  }
  if (dot) {
    rects.push([cx - thickPx / 2, cy - thickPx / 2, thickPx, thickPx]);
  }

  if (outline && outPx > 0) {
    ctx.fillStyle = `rgba(0,0,0,${a})`;
    for (const [x, y, rw, rh] of rects) {
      ctx.fillRect(Math.round(x - outPx), Math.round(y - outPx), Math.round(rw + outPx * 2), Math.round(rh + outPx * 2));
    }
  }
  ctx.fillStyle = `rgba(${r},${g},${b},${a})`;
  for (const [x, y, rw, rh] of rects) {
    ctx.fillRect(Math.round(x), Math.round(y), Math.round(rw), Math.round(rh));
  }

  const ro = document.getElementById('cs2XhReadout');
  if (ro) {
    ro.textContent = `size ${size} · thick ${thick} · gap ${safeGap} · alpha ${alphaVal} · RGB(${r},${g},${b})${dot ? ' · 中心点' : ''}${tShape ? ' · T字' : ''}${outline ? ' · 描边' : ''}`;
  }
}

function applyProCrosshair(pro) {
  const presets = {
    donk:   {size: 1.0, thick: 0.5, gap: -4.0, dot: false, out: false, t: false, alpha: 255, color: '#ffffff', style: '4'},
    s1mple: {size: 2.0, thick: 0.5, gap: -3.0, dot: false, out: false, t: false, alpha: 255, color: '#00ffff', style: '4'},
    zywoo:  {size: 2.0, thick: 0.5, gap: -3.0, dot: false, out: false, t: false, alpha: 255, color: '#00ff00', style: '4'},
    niko:   {size: 1.0, thick: 0.5, gap: -4.0, dot: true,  out: false, t: false, alpha: 255, color: '#00ffff', style: '4'},
    m0nesy: {size: 2.0, thick: 0.5, gap: -3.0, dot: false, out: false, t: false, alpha: 255, color: '#ffff00', style: '4'},
  };
  const p = presets[pro];
  if (!p) return;
  xhState={color:5,useAlpha:true};
  document.getElementById('cl_xh_size').value = p.size;
  document.getElementById('cl_xh_thick').value = p.thick;
  document.getElementById('cl_xh_gap').value = p.gap;
  document.getElementById('cl_xh_alpha').value = p.alpha;
  document.getElementById('cl_xh_color').value = p.color;
  document.getElementById('cl_xh_style').value = p.style;
  document.getElementById('cl_xh_dot').checked = p.dot;
  document.getElementById('cl_xh_out').checked = p.out;
  document.getElementById('cl_xh_t').checked = p.t;
  drawCs2CrosshairPreview();
  toast(`已套用 ${pro} 准星预览，点「同步写入云存档 + 本地」即保存`);
}

let _cs2OriginalKeys=[], _cloudSerial=0, _cloudReady=false, spreadPx=0, spreadFrame=0;
let xhState={}, pixelCloud=false;
const xhEl = id=>document.getElementById('cl_xh_'+id);
const xhNumbers={size:'size',thick:'thick',gap:'gap',alpha:'alpha',out_thick:'outlineWidth',style:'style'};
const xhExtra={
  distance:'cl_crosshair_dynamic_splitdist',inner:'cl_crosshair_dynamic_splitalpha_innermod',
  outer:'cl_crosshair_dynamic_splitalpha_outermod',ratio:'cl_crosshair_dynamic_maxdist_splitratio',
  fixed:'cl_fixedcrosshairgap',weapon:'cl_crosshairgap_useweaponvalue',useAlpha:'cl_crosshairusealpha',
  spread:'cl_crosshair_dynamic_spread_limit',height:'cl_crosshair_screen_height',
  scopeColor:'cl_ironsight_usecrosshaircolor',scopeScale:'cl_ironsight_dot_scale',
  outlineR:'cl_crosshairoutline_r',outlineG:'cl_crosshairoutline_g',outlineB:'cl_crosshairoutline_b',outlineA:'cl_crosshairoutline_a'
};
const pixels={cl_crosshairsize:'cl_crosshair_length',cl_crosshairthickness:'cl_crosshair_thickness',
  cl_crosshairalpha:'cl_crosshaircolor_a',cl_crosshairgap:'cl_crosshair_gap'};
function readXh() {
  const v={...xhState};
  for(const [id,k] of Object.entries(xhNumbers)) v[k]=xhEl(id).value===''?NaN:Number(xhEl(id).value);
  for(const k of ['dot','t','recoil']) v[k]=xhEl(k).checked;
  v.outline=xhEl('out').checked?(v.outline||1):0;
  if (v.color===5 || v.color==null) {
    v.color=5;
    [v.r,v.g,v.b]=xhEl('color').value.slice(1).match(/../g).map(s=>parseInt(s,16));
  }
  return v;
}
function showXh(v) {
  xhState=v;
  for (const [id,k] of Object.entries(xhNumbers)) xhEl(id).value=v[k];
  for (const k of ['dot','t','recoil']) xhEl(k).checked=v[k];
  xhEl('out').checked=!!v.outline;
  xhEl('color').value=['#ff0000','#00ff00','#ffff00','#0000ff','#00ffff'][v.color]??_rgbHex(v.r,v.g,v.b);
  drawCs2CrosshairPreview();
}
function xhVars() {
  const v=readXh(), vars={};
  for(const [id,k] of _clValMap) if(id.startsWith('cl_xh_') && !(pixelCloud&&id==='cl_xh_out_thick'))
    vars[pixelCloud?pixels[k]||k:k]=document.getElementById(id).value;
  for(const [id,k] of _clBoolMap) if(id.startsWith('cl_xh_')) vars[k]=String(+document.getElementById(id).checked);
  vars.cl_crosshair_drawoutline=String(v.outline);
  if(!pixelCloud) vars.cl_crosshaircolor=String(v.color);
  for(const [k,key] of Object.entries(xhExtra)) {
    if(v[k]==null || (['fixed','weapon','useAlpha'].includes(k)?pixelCloud:(!pixelCloud&&!['distance','inner','outer','ratio'].includes(k)))) continue;
    vars[key]=String(+v[k]);
  }
  for(const k of ['r','g','b']) vars['cl_crosshaircolor_'+k]=String(v[k]);
  return vars;
}
function importCs2CrosshairCode() {
  try {
    showXh(CrosshairCode.decode(document.getElementById('cs2XhShareCode').value.trim()));
    toast('已载入预览，保存后写入存档');
  } catch(e) {toast(e.message);}
}
async function exportCs2Code(modern) {
  const el=document.getElementById('cs2XhShareCode');
  try {
    const v=readXh();
    if(modern && v.color!==5) {
      v.color=5; xhEl('color').value.slice(1).match(/../g).forEach((s,i)=>v['rgb'[i]]=parseInt(s,16));
    }
    if(modern && (v.size%1 || v.thick%1 || v.gap%1)) {
      for(const k of ['size','thick','gap']) v[k]=Math.round(v[k]);
      if(!confirm('新版使用整数像素。导出长度 '+v.size+'、粗细 '+v.thick+'、间隙 '+v.gap+'？')) return;
    }
    el.value=CrosshairCode.encode(v,modern?0:([3,4].includes(v.version)?v.version:1));
  } catch(e) {return toast(e.message);}
  el.select();
  try {await navigator.clipboard.writeText(el.value);toast('准星码已复制');}
  catch {toast('已选中准星码，请按 Ctrl+C');}
}
function copyCs2CrosshairCmds() {
  const cmds=Object.entries(xhVars()).map(([k,v])=>k+' '+v).join('; ');
  navigator.clipboard?.writeText(cmds).then(()=>toast('已复制准星指令')).catch(()=>toast(cmds));
}
function simulateSpread() {
  cancelAnimationFrame(spreadFrame);
  const start=performance.now();
  function step(now) {
    const t=Math.min(1,(now-start)/780);
    spreadPx=(xhEl('style').value==='2'?24:12)*Math.min(1,t*6)*(1-t)**2;
    drawCs2CrosshairPreview();
    if(t<1) spreadFrame=requestAnimationFrame(step);
  }
  spreadFrame=requestAnimationFrame(step);
}
async function syncCloudCfg(direction) {
  if(!_cloudReady) return toast('请先加载账号');
  const account_id=_cs2CloudAccountId;
  const reload=direction==='import';
  if(!confirm((reload?'从磁盘 autoexec 回填当前账号，重新加载云存档面板':'从磁盘云存档更新 autoexec 片段，重新加载 CFG 编辑器')+'。未保存的编辑不会保留，继续？')) return;
  const d=await api('/api/cs2/cloud/sync',{direction,account_id});
  toast(d.msg||d.error);
  if(!d.ok || account_id!==_cs2CloudAccountId) return;
  if(reload) await loadCs2Cloud(account_id);
  else await loadCs2Cfgs(true);
}
function applyCs2VideoPreset(mode) {
  const presets = {
    esports: {
      'setting.mat_vsync': '0', 'setting.r_low_latency': '2', 'setting.videocfg_fsr_detail': '0',
      'setting.msaa_samples': '2', 'setting.videocfg_shadow_quality': '2', 'setting.videocfg_dynamic_shadows': '1',
      'setting.videocfg_texture_detail': '0', 'setting.r_texturefilteringquality': '2',
      'setting.shaderquality': '0', 'setting.videocfg_particle_detail': '0', 'setting.videocfg_ao_detail': '0',
      'setting.videocfg_hdr_detail': '3'
    },
    balanced: {
      'setting.mat_vsync': '0', 'setting.r_low_latency': '1', 'setting.videocfg_fsr_detail': '0',
      'setting.msaa_samples': '4', 'setting.videocfg_shadow_quality': '2', 'setting.videocfg_dynamic_shadows': '1',
      'setting.videocfg_texture_detail': '1', 'setting.r_texturefilteringquality': '3',
      'setting.shaderquality': '0', 'setting.videocfg_particle_detail': '1', 'setting.videocfg_ao_detail': '1',
      'setting.videocfg_hdr_detail': '3'
    },
    high: {
      'setting.mat_vsync': '0', 'setting.r_low_latency': '1', 'setting.videocfg_fsr_detail': '0',
      'setting.msaa_samples': '4', 'setting.videocfg_shadow_quality': '3', 'setting.videocfg_dynamic_shadows': '1',
      'setting.videocfg_texture_detail': '2', 'setting.r_texturefilteringquality': '5',
      'setting.shaderquality': '1', 'setting.videocfg_particle_detail': '2', 'setting.videocfg_ao_detail': '2',
      'setting.videocfg_hdr_detail': '-1'
    }
  };
  const p = presets[mode];
  if (!p) return;
  Object.assign(_cs2VideoDirty, p);
  renderCs2VideoAll();
  toast('已套用 CS2 视频画质预设，点右上角「同步写入云存档 + 本地」生效');
}

async function loadCs2Cloud(accId) {
  const serial=++_cloudSerial;
  _cloudReady=false;
  _cs2BindCaptureCleanup?.();
  const url = accId ? `/api/cs2/cloud/get?account_id=${encodeURIComponent(accId)}` : '/api/cs2/cloud/get';
  const d = await api(url);
  if(serial!==_cloudSerial) return;
  if(!d.ok || !d.account_id || (accId && String(d.account_id)!==String(accId))) return toast(d.error||'账号加载失败');
  _cs2CloudAccountId = d.account_id || '';
  const acc = document.getElementById('cs2CloudAcc');
  if (acc) acc.textContent = `(账号 ${d.account_id})`;
  const accSel = document.getElementById('cs2CloudAccSel');
  if (accSel && d.accounts && d.accounts.length > 1) {
    accSel.style.display = '';
    accSel.innerHTML = d.accounts.map(a => `<option value="${_escAttr(a)}">Steam ${a}</option>`).join('');
    accSel.value = d.account_id;
  }
  const c = d.convars || {};
  pixelCloud='cl_crosshair_length' in c || 'cl_crosshair_thickness' in c;
  xhState={};
  document.getElementById('cs2XhShareCode').value='';
  for (const [id, k, def] of _clValMap) {
    const el = document.getElementById(id);
    if (!el) continue;
    // Compatibility: some CS2 files store cl_crosshairgap vs cl_crosshair_gap
    const val = (k === 'cl_crosshairgap') ? (c.cl_crosshairgap ?? c.cl_crosshair_gap ?? def) : (c[k] ?? def);
    el.value = (pixelCloud?c[pixels[k]]:null)??val;
  }
  cl_xh_color.value = _rgbHex(c.cl_crosshaircolor_r, c.cl_crosshaircolor_g, c.cl_crosshaircolor_b);
  cl_duck_mode.value = _isT(c.option_duck_method) ? 'true' : 'false';
  cl_walk_mode.value = _isT(c.option_speed_method) ? 'true' : 'false';
  for (const [id, k] of _clBoolMap) {
    const el = document.getElementById(id);
    if (el) el.checked = _isT(c[k]);
  }
  _cs2CloudBinds = (d.bindings || []).map(x => ({key: x.key, cmd: x.cmd}));
  _cs2OriginalKeys=_cs2CloudBinds.map(b=>b.key);
  const v=readXh();
  v.color=pixelCloud?5:Number(c.cl_crosshaircolor??5);
  v.outline=Number(c.cl_crosshair_drawoutline)||v.outline;
  for(const [k,key] of Object.entries(xhExtra)) if(key in c)
    v[k]=['weapon','useAlpha','scopeColor'].includes(k)?_isT(c[key]):Number(c[key]);
  showXh(v);
  _cloudReady=true;
  _cs2VideoAll = d.video_all || [];
  _cs2VideoDirty = {};
  _cs2ConvarsAll = d.convars_all || [];
  _cs2ConvarsDirty = {};
  _cs2MachineAll = d.machine_convars_all || [];
  _cs2MachineDirty = {};

  const vc = document.getElementById('cs2VideoCnt');
  if (vc) vc.textContent = `(${_cs2VideoAll.length})`;
  const cc = document.getElementById('cs2ConvarCnt');
  if (cc) cc.textContent = `(${_cs2ConvarsAll.length}+${_cs2MachineAll.length})`;
  const bc = document.getElementById('cs2BindCnt');
  if (bc) bc.textContent = `(${_cs2CloudBinds.length})`;

  drawCs2CrosshairPreview();
  renderCs2VideoAll();
  renderCs2ConvarsAll();
  renderCloudBindings();
}

function renderCs2VideoAll() {
  const box = document.getElementById('cs2VideoAllBox');
  if (!box) return;
  const kw = (document.getElementById('cs2VideoSearch')?.value || '').trim().toLowerCase();
  const grp = document.getElementById('cs2VideoGroup')?.value || 'ALL';
  const rows = _cs2VideoAll.filter(it => {
    if (grp !== 'ALL' && it.group !== grp) return false;
    if (kw && !it.key.toLowerCase().includes(kw) && !(it.label || '').toLowerCase().includes(kw) && !String(it.value).toLowerCase().includes(kw)) return false;
    return true;
  });
  const badge = document.getElementById('cs2VideoDirtyBadge');
  const dCnt = Object.keys(_cs2VideoDirty).length;
  if (badge) badge.textContent = dCnt ? `已修改 ${dCnt} 项（待保存）` : `共 ${_cs2VideoAll.length} 项`;
  box.innerHTML = rows.map(it => {
    const cur = (it.key in _cs2VideoDirty) ? _cs2VideoDirty[it.key] : it.value;
    const hi = (it.key in _cs2VideoDirty) ? 'border-color:rgba(240,196,120,0.7);' : '';
    return `<div style="background:rgba(15,18,38,0.6);border:1px solid rgba(255,255,255,0.08);${hi}border-radius:8px;padding:7px 9px;">
      <div style="font-size:12px;font-weight:600;color:#e7e9ff;margin-bottom:2px;">${_escAttr(it.label)}</div>
      <div style="font-size:10.5px;color:var(--text-sub);margin-bottom:5px;">${_escAttr(it.key)} · ${it.group}</div>
      <input class="input" style="width:100%;padding:4px 7px;font-size:12px;" value="${_escAttr(cur)}" oninput="onCs2VideoEdit('${_escAttr(it.key)}', this.value)">
    </div>`;
  }).join('') || '<div style="font-size:12px;color:var(--text-sub);padding:10px;">无匹配的视频参数</div>';
}

function onCs2VideoEdit(key, val) {
  _cs2VideoDirty[key] = val;
  const badge = document.getElementById('cs2VideoDirtyBadge');
  if (badge) badge.textContent = `已修改 ${Object.keys(_cs2VideoDirty).length} 项（待保存）`;
}

function renderCs2ConvarsAll() {
  const box = document.getElementById('cs2ConvarsAllBox');
  if (!box) return;
  const scope = document.getElementById('cs2ConvarScope')?.value || 'cloud';
  const grp = document.getElementById('cs2ConvarGroup')?.value || 'ALL';
  const kw = (document.getElementById('cs2ConvarSearch')?.value || '').trim().toLowerCase();
  const list = scope === 'machine' ? _cs2MachineAll : _cs2ConvarsAll;
  const dirty = scope === 'machine' ? _cs2MachineDirty : _cs2ConvarsDirty;
  const rows = list.filter(it => {
    if (grp !== 'ALL' && it.group !== grp) return false;
    if (kw && !it.key.toLowerCase().includes(kw) && !(it.label||'').toLowerCase().includes(kw) && !String(it.value).toLowerCase().includes(kw)) return false;
    return true;
  });
  const badge = document.getElementById('cs2ConvarDirtyBadge');
  const dCnt = Object.keys(_cs2ConvarsDirty).length + Object.keys(_cs2MachineDirty).length;
  if (badge) badge.textContent = dCnt ? `已修改 ${dCnt} 项（待保存）` : `当前显示 ${rows.length} / ${list.length} 项`;
  box.innerHTML = rows.slice(0, 220).map(it => {
    const cur = (it.key in dirty) ? dirty[it.key] : it.value;
    const hi = (it.key in dirty) ? 'border-color:rgba(240,196,120,0.7);' : '';
    return `<div style="background:rgba(15,18,38,0.58);border:1px solid rgba(255,255,255,0.08);${hi}border-radius:8px;padding:6px 8px;">
      <div class="row" style="justify-content:space-between;margin-bottom:4px;">
        <span style="font-size:11.5px;font-weight:600;color:#cfe4ff;word-break:break-all;">${it.label ? _escAttr(it.label) + ' <small style="font-weight:400;opacity:0.7;">(' + _escAttr(it.key) + ')</small>' : _escAttr(it.key)}</span>
        <span style="font-size:10px;color:var(--text-sub);white-space:nowrap;">${it.group}</span>
      </div>
      <input class="input" style="width:100%;padding:3px 7px;font-size:12px;" value="${_escAttr(cur)}" oninput="onCs2ConvarEdit('${scope}','${_escAttr(it.key)}', this.value)">
    </div>`;
  }).join('') || '<div style="font-size:12px;color:var(--text-sub);padding:10px;">无匹配参数</div>';
}

function onCs2ConvarEdit(scope, key, val) {
  if (scope === 'machine') _cs2MachineDirty[key] = val;
  else _cs2ConvarsDirty[key] = val;
  const badge = document.getElementById('cs2ConvarDirtyBadge');
  const dCnt = Object.keys(_cs2ConvarsDirty).length + Object.keys(_cs2MachineDirty).length;
  if (badge) badge.textContent = `已修改 ${dCnt} 项（待保存）`;
}

function _mapEventToCs2Key(e) {
  if (e.type === 'wheel') return e.deltaY < 0 ? 'mwheelup' : 'mwheeldown';
  if (e.type === 'mousedown') {
    const m = {0:'mouse1', 1:'mouse3', 2:'mouse2', 3:'mouse4', 4:'mouse5'};
    return m[e.button] || '';
  }
  const code = e.code || '';
  const map = {
    Space:'space', Tab:'tab', CapsLock:'capslock', Enter:'enter', Backspace:'backspace',
    ShiftLeft:'shift', ShiftRight:'rshift', ControlLeft:'ctrl', ControlRight:'rctrl',
    AltLeft:'alt', AltRight:'ralt', Backquote:'`', Minus:'-', Equal:'=',
    BracketLeft:'[', BracketRight:']', Backslash:'\\', Semicolon:';', Quote:"'",
    Comma:',', Period:'.', Slash:'/', ArrowUp:'uparrow', ArrowDown:'downarrow',
    ArrowLeft:'leftarrow', ArrowRight:'rightarrow', Insert:'ins', Delete:'del',
    Home:'home', End:'end', PageUp:'pgup', PageDown:'pgdn'
  };
  if (map[code]) return map[code];
  if (/^Key[A-Z]$/.test(code)) return code.slice(3).toLowerCase();
  if (/^Digit[0-9]$/.test(code)) return code.slice(5);
  if (/^F([1-9]|1[0-2])$/.test(code)) return code.toLowerCase();
  if (/^Numpad[0-9]$/.test(code)) return 'kp_' + code.slice(6);
  return (e.key || '').toLowerCase();
}

function captureCs2BindKey(idx, btn) {
  if (_cs2BindCaptureCleanup) _cs2BindCaptureCleanup();
  btn.textContent = '⏳ 请按键/滚轮...';
  btn.classList.add('btn-gold');
  const done = (keyName) => {
    window.removeEventListener('keydown', onKey, true);
    window.removeEventListener('mousedown', onMouse, true);
    window.removeEventListener('wheel', onWheel, true);
    _cs2BindCaptureCleanup = null;
    if (keyName) _cs2CloudBinds[idx].key = keyName;
    renderCloudBindings();
  };
  const onKey = (e) => {
    e.preventDefault(); e.stopPropagation();
    if (e.code === 'Escape') return done('');
    done(_mapEventToCs2Key(e));
  };
  const onMouse = (e) => {
    e.preventDefault(); e.stopPropagation();
    done(_mapEventToCs2Key(e));
  };
  const onWheel = (e) => {
    e.preventDefault(); e.stopPropagation();
    done(_mapEventToCs2Key(e));
  };
  _cs2BindCaptureCleanup = () => done('');
  setTimeout(() => {
    window.addEventListener('keydown', onKey, true);
    window.addEventListener('mousedown', onMouse, true);
    window.addEventListener('wheel', onWheel, {capture: true, passive: false});
  }, 60);
}

function renderCloudBindings() {
  const box = document.getElementById('cs2CloudBinds');
  if (!box) return;
  const kw = (document.getElementById('cs2BindSearch')?.value || '').trim().toLowerCase();
  const rows = [];
  _cs2CloudBinds.forEach((b, i) => {
    if (kw && !(b.key||'').toLowerCase().includes(kw) && !(b.cmd||'').toLowerCase().includes(kw)) return;
    const lock=/^(mouse_x|mouse_y|mouse1|z)$/i.test(b.key)?'disabled title="保护键位"':'';
    rows.push(`<div class="row" style="gap:6px;">
      <button ${lock} class="btn btn-sm" style="width:118px;padding:4px 6px;font-size:12px;text-align:center;" onclick="captureCs2BindKey(${i}, this)" title="点击后直接按键盘/鼠标侧键/滚轮录制">🎯 ${_escAttr(b.key || '未绑定')}</button>
      <input ${lock} class="input" style="width:92px;padding:4px 7px;font-size:12px;" value="${_escAttr(b.key||'')}" oninput="_cs2CloudBinds[${i}].key=this.value" placeholder="按键名">
      <input ${lock} class="input" style="flex:1;padding:4px 7px;font-size:12px;" value="${_escAttr(b.cmd||'')}" oninput="_cs2CloudBinds[${i}].cmd=this.value" placeholder="控制台指令">
      <button ${lock} class="btn btn-sm" style="padding:3px 8px;" onclick="_cs2CloudBinds.splice(${i},1);renderCloudBindings()">删</button>
    </div>`);
  });
  box.innerHTML = rows.join('') || '<div style="font-size:12px;color:var(--text-sub);padding:8px;">无匹配键位</div>';
}

function addCloudBindRow() { _cs2CloudBinds.unshift({key: '', cmd: ''}); renderCloudBindings(); }

async function saveCs2Cloud() {
  if(!_cloudReady) return toast('请先加载账号');
  const current=new Set(_cs2CloudBinds.map(b=>b.key.trim().toLowerCase()));
  const deleted_keys=_cs2OriginalKeys.filter(k=>!current.has(k.toLowerCase()));
  if(deleted_keys.length && !confirm('将从云存档和本地删除 '+deleted_keys.join('、')+'，已启用自动备份。继续？')) return;
  const convars = Object.assign({}, xhVars(), {
    option_duck_method: cl_duck_mode.value,
    option_speed_method: cl_walk_mode.value
  });
  for (const [id, k] of _clValMap) {
    const el = document.getElementById(id);
    if (el && !id.startsWith('cl_xh_')) convars[k] = el.value;
  }
  const gd = document.getElementById('cl_gren_delay')?.value || '2';
  for (const gk of ['cl_grenadecrosshairdelay_smoke','cl_grenadecrosshairdelay_flash','cl_grenadecrosshairdelay_fire','cl_grenadecrosshairdelay_explosive','cl_grenadecrosshairdelay_decoy']) convars[gk] = gd;
  for (const [id, k, t] of _clBoolMap) {
    const el = document.getElementById(id);
    if (!el || id.startsWith('cl_xh_')) continue;
    const on = el.checked;
    convars[k] = t==='01' ? (on?'1':'0') : (on?'true':'false');
  }
  const payload = {
    account_id: _cs2CloudAccountId || undefined,
    convars: Object.assign(convars,_cs2ConvarsDirty),
    deleted_keys,
    bindings: _cs2CloudBinds,
    video: Object.keys(_cs2VideoDirty).length ? _cs2VideoDirty : undefined,
    machine_convars: Object.keys(_cs2MachineDirty).length ? _cs2MachineDirty : undefined,
  };
  const d = await api('/api/cs2/cloud/save', payload);
  toast(d.msg || d.error);
  if (d.ok && payload.account_id===_cs2CloudAccountId) loadCs2Cloud(_cs2CloudAccountId);
}

function addPresetCloudBind() {
  const val = document.getElementById('clQuickBindSel')?.value || '';
  if (!val || !val.includes('|')) return toast('请先在下拉框选一个常用键位');
  const [key, cmd] = val.split('|');
  const ex = _cs2CloudBinds.find(x => (x.key || '').toLowerCase() === key.toLowerCase());
  if (ex) ex.cmd = cmd; else _cs2CloudBinds.unshift({key, cmd});
  renderCloudBindings();
  toast(`已加入键位 ${key.toUpperCase()}，记得点右上角「同步写入云存档 + 本地」`);
}

function applyCs2CloudPreset(p) {
  if (!p) return;
  if (p === 'esports') {
    cl_xh_style.value='4'; cl_silencer.value='0'; cl_sniper_w.value='1'; cl_gren_delay.value='0.5';
    cl_xh_recoil.checked=false; cl_radar_ctr.checked=false; cl_tracers.checked=false; cl_buildinfo.checked=false; cl_loadout.checked=true;
  } else if (p === 'ze') {
    cl_xh_style.value='4'; cl_silencer.value='0'; cl_gren_delay.value='1';
    cl_xh_recoil.checked=true; cl_radar_ctr.checked=false; cl_tracers.checked=false; cl_buildinfo.checked=false; cl_loadout.checked=true;
  }
  drawCs2CrosshairPreview();
  toast('已套用云存档预设，点「同步写入云存档 + 本地」即可生效');
}

// --- BILI RADAR ---


// --- CS2 AUTO DESKTOP RESOLUTION SYNC & SNAPSHOTS ---
async function loadCs2ResSyncStatus() {
  const d = await api('/api/cs2/res_sync/status');
  if (!d || !d.ok) return;
  const chk = document.getElementById('cs2ResSyncChk');
  const badge = document.getElementById('cs2ResSyncBadge');
  const info = document.getElementById('cs2ResSyncInfo');
  const msg = document.getElementById('cs2ResSyncMsg');
  const ov = document.getElementById('cs2ResOverride');
  if (chk) chk.checked = !!d.enabled;
  if (ov && document.activeElement !== ov) ov.value = d.override || '';
  const cur = d.current || {}, nat = d.native || cur, tgt = d.target || {};
  if (badge) {
    if (d.switched) {
      badge.textContent = `已切拉伸 ${cur.width}×${cur.height}@${cur.hz}Hz`;
      badge.className = 'pill pill-pink';
    } else if (tgt.supported) {
      badge.textContent = `原生支持 · 最高 ${tgt.best_hz}Hz`;
      badge.className = 'pill pill-ok';
    } else {
      badge.textContent = '未识别/未支持目标分辨率';
      badge.className = 'pill pill-err';
    }
  }
  if (info) {
    info.innerHTML =
      `原生桌面：<b>${nat.width}×${nat.height} @ ${nat.hz}Hz</b>　|　` +
      `CS2 目标：<b>${tgt.width || '?'}×${tgt.height || '?'}</b>（${tgt.source || ''} · ${tgt.supported ? `支持 ${tgt.best_hz}Hz` : '需驱动支持'}）　|　` +
      `状态：${d.cs2_running ? '<span style="color:var(--ok);">CS2 运行中</span>' : '未启动'}`;
  }
  if (msg && d.last_msg) msg.textContent = `状态：${d.last_msg}`;
}

async function toggleCs2ResSync() {
  const chk = document.getElementById('cs2ResSyncChk');
  const d = await api('/api/cs2/res_sync/toggle', { enabled: !!(chk && chk.checked) });
  toast(d.msg || d.error || '已更新 CS2 自动切拉伸');
  loadCs2ResSyncStatus();
}

async function saveCs2ResConfig() {
  const ov = (document.getElementById('cs2ResOverride')?.value || '').trim();
  const d = await api('/api/cs2/res_sync/config', { override: ov });
  toast(d.msg || d.error || '已保存');
  loadCs2ResSyncStatus();
}

async function launchCs2WithRes() {
  const btn = document.getElementById('cs2ResLaunchBtn');
  if (btn) { btn.disabled = true; btn.textContent = '⏳ 切分辨率启动中...'; }
  try {
    const d = await api('/api/cs2/res_sync/launch', {});
    toast(d.msg || d.error || '已触发启动');
    loadCs2ResSyncStatus();
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '🚀 切拉伸并启动 CS2'; }
  }
}

async function restoreCs2NativeDisplay() {
  const d = await api('/api/cs2/res_sync/restore', {});
  toast(d.msg || d.error || '已恢复原生桌面');
  loadCs2ResSyncStatus();
}

async function createGameSnap(game) {
  const d = await api('/api/snapshot/create', { game });
  toast(d.msg || d.error || '快照操作完成');
}

async function rollbackGameSnap(game) {
  if (!confirm(`确定将 ${game.toUpperCase()} 核心配置单步回滚到最近一次快照吗？（回滚前会自动备份当前文件）`)) return;
  const d = await api('/api/snapshot/rollback', { game });
  toast(d.msg || d.error || '回滚完成');
  if (d && d.ok) {
    if (game === 'apex' && typeof loadApexStatus === 'function') loadApexStatus();
    if (game === 'cs2' && typeof loadCs2Status === 'function') loadCs2Status();
  }
}
