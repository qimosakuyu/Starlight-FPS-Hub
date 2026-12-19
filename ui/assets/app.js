const ALL_MOD_KEYS = ['exg', 'apex', 'cs2', 'radar', 'reinstall'];
let obSelectedPreset = 'dual';
let obSelectedVip = 'vip';

function loadModulePrefs() {
  try {
    const raw = localStorage.getItem('sl_visible_mods');
    if (raw) {
      const obj = JSON.parse(raw);
      if (obj && typeof obj === 'object') return obj;
    }
  } catch (_) {}
  return { exg: true, apex: true, cs2: true, radar: true, reinstall: true };
}

function applyModuleVisibility(vis) {
  const safeVis = Object.assign({ exg: true, apex: true, cs2: true, radar: true, reinstall: true }, vis || {});
  if (!ALL_MOD_KEYS.some(k => safeVis[k])) safeVis.exg = true;

  ALL_MOD_KEYS.forEach(k => {
    const nav = document.querySelector(`.nav-item[data-tab="${k}"]`);
    if (nav) nav.style.display = safeVis[k] ? 'flex' : 'none';
  });

  // Sync top status strip capsules with module visibility
  const ovApex = document.getElementById('ovApex');
  const ovCs2 = document.getElementById('ovCs2');
  const ovExg = document.getElementById('ovExgOnline');
  if (ovApex) ovApex.style.display = safeVis.apex ? 'inline-flex' : 'none';
  if (ovCs2) ovCs2.style.display = safeVis.cs2 ? 'inline-flex' : 'none';
  if (ovExg) ovExg.style.display = safeVis.exg ? 'inline-flex' : 'none';

  // If currently active tab is hidden, switch to first visible tab
  const activeNav = document.querySelector('.nav-item.active');
  if (!activeNav || activeNav.style.display === 'none') {
    const firstKey = ALL_MOD_KEYS.find(k => safeVis[k]) || 'exg';
    const targetNav = document.querySelector(`.nav-item[data-tab="${firstKey}"]`);
    if (targetNav) targetNav.click();
  }
}

function selectObPreset(mode) {
  obSelectedPreset = mode;
  ['ze', 'dual', 'custom'].forEach(m => {
    const id = m === 'ze' ? 'obPresetZe' : (m === 'dual' ? 'obPresetDual' : 'obPresetCustom');
    const el = document.getElementById(id);
    if (el) el.classList.toggle('active', m === mode);
  });
  if (mode === 'ze') {
    sw_exg.checked = true; sw_cs2.checked = true; sw_radar.checked = true;
    sw_apex.checked = false; sw_reinstall.checked = false;
  } else if (mode === 'dual') {
    ALL_MOD_KEYS.forEach(k => { const el = document.getElementById('sw_' + k); if (el) el.checked = true; });
  }
}

function onManualSwitchChange() {
  const zeMatch = sw_exg.checked && sw_cs2.checked && sw_radar.checked && !sw_apex.checked && !sw_reinstall.checked;
  const dualMatch = ALL_MOD_KEYS.every(k => document.getElementById('sw_' + k).checked);
  const mode = zeMatch ? 'ze' : (dualMatch ? 'dual' : 'custom');
  obSelectedPreset = mode;
  ['ze', 'dual', 'custom'].forEach(m => {
    const id = m === 'ze' ? 'obPresetZe' : (m === 'dual' ? 'obPresetDual' : 'obPresetCustom');
    const el = document.getElementById(id);
    if (el) el.classList.toggle('active', m === mode);
  });
}

function selectObVip(val) {
  obSelectedVip = (val === 'normal') ? 'normal' : 'vip';
  const y = document.getElementById('obVipYes');
  const n = document.getElementById('obVipNo');
  if (y) y.classList.toggle('active', obSelectedVip === 'vip');
  if (n) n.classList.toggle('active', obSelectedVip === 'normal');
}

function openOnboarding(isFirstRun) {
  const vis = loadModulePrefs();
  ALL_MOD_KEYS.forEach(k => {
    const el = document.getElementById('sw_' + k);
    if (el) el.checked = !!vis[k];
  });
  onManualSwitchChange();

  const curSlot = (localStorage.getItem('sl_queue_slot') || getQueueSlotMode() || 'vip');
  selectObVip(curSlot === 'normal' ? 'normal' : 'vip');

  const titleEl = document.getElementById('obTitle');
  const cancelBtn = document.getElementById('obCancelBtn');
  if (titleEl) titleEl.textContent = isFirstRun ? '✦ 欢迎使用星光 FPS 工具箱 · 新手快速设置' : '⚙ 模块显示开关与身份设置';
  if (cancelBtn) cancelBtn.style.display = isFirstRun ? 'none' : 'inline-flex';
  document.getElementById('onboardingModal').classList.add('show');
}

function closeOnboarding() {
  document.getElementById('onboardingModal').classList.remove('show');
}

function applyOnboarding() {
  const vis = {};
  let anyOn = false;
  ALL_MOD_KEYS.forEach(k => {
    const el = document.getElementById('sw_' + k);
    vis[k] = !!(el && el.checked);
    if (vis[k]) anyOn = true;
  });
  if (!anyOn) {
    toast('请至少勾选 1 个功能模块');
    return;
  }
  try {
    localStorage.setItem('sl_visible_mods', JSON.stringify(vis));
    localStorage.setItem('sl_onboarding_done', '1');
    localStorage.setItem('sl_queue_slot', obSelectedVip);
  } catch (_) {}

  api('/api/prefs', {
    onboarding_done: true,
    visible_mods: vis,
    queue_slot: obSelectedVip,
  }).catch(() => {});

  const ssel = document.getElementById('queueSlotSel');
  if (ssel) ssel.value = obSelectedVip;

  applyModuleVisibility(vis);
  closeOnboarding();
  const modeName = obSelectedPreset === 'ze' ? '纯 ZE 模式' : (obSelectedPreset === 'dual' ? '双修模式' : '自定义模块');
  const vipName = obSelectedVip === 'vip' ? 'EXG VIP 预留位' : '普通玩家';
  toast(`已应用并永久保存：${modeName} · ${vipName}`);
}

async function initOnboarding() {
  const localVis = loadModulePrefs();
  applyModuleVisibility(localVis);
  try {
    const r = await api('/api/prefs');
    if (r && r.ok && r.prefs && typeof r.prefs === 'object') {
      const p = r.prefs;
      if (p.visible_mods && typeof p.visible_mods === 'object') {
        try { localStorage.setItem('sl_visible_mods', JSON.stringify(p.visible_mods)); } catch (_) {}
        applyModuleVisibility(p.visible_mods);
      }
      if (p.queue_slot) {
        try { localStorage.setItem('sl_queue_slot', p.queue_slot); } catch (_) {}
        const ssel = document.getElementById('queueSlotSel');
        if (ssel) ssel.value = p.queue_slot;
      }
      if (p.exg_auto_sec) {
        const sel = document.getElementById('exgAutoSec');
        if (sel && [...sel.options].some(o => o.value === String(p.exg_auto_sec))) {
          sel.value = String(p.exg_auto_sec);
        }
      }
      if (typeof p.exg_auto_on === 'boolean') {
        const chk = document.getElementById('exgAutoChk');
        if (chk) chk.checked = p.exg_auto_on;
      }
      try { localStorage.setItem('sl_onboarding_done', '1'); } catch (_) {}
      exgAutoRemain = getExgAutoSec();
      updateExgCdLabel();
    }
  } catch (_) {}
}


// --- Navigation, Heartbeat, Lifecycle & Boot ---
document.querySelectorAll('.nav-item').forEach(el => {
  el.onclick = () => {
    document.querySelectorAll('.nav-item').forEach(x => x.classList.remove('active'));
    document.querySelectorAll('.tab').forEach(x => x.classList.remove('active'));
    el.classList.add('active');
    document.getElementById('tab-' + el.dataset.tab).classList.add('active');
  };
});

setInterval(() => fetch('/api/ping').catch(()=>{}), 3000);
// Refresh-safe: rely on tri-state watchdog instead of beforeunload shutdown

setInterval(async () => {
  if (!isExgAutoOn() || document.hidden || exgAutoBusy) {
    updateExgCdLabel();
    return;
  }
  const exgTab = document.getElementById('tab-exg');
  if (exgTab && !exgTab.classList.contains('active')) return;
  exgAutoRemain--;
  if (exgAutoRemain <= 0) {
    exgAutoBusy = true;
    const cd = document.getElementById('exgAutoCd');
    if (cd) cd.textContent = '...';
    try {
      await Promise.all([loadExgServers(), loadExgMeta()]);
    } catch (_) {}
    exgAutoRemain = getExgAutoSec();
    exgAutoBusy = false;
  }
  updateExgCdLabel();
}, 1000);

let _ovBusy = false;
setInterval(async () => {
  if (document.hidden || _ovBusy) return;
  _ovBusy = true;
  try { await Promise.all([loadAutoStatus(), loadOverview()]); } catch (_) {} finally { _ovBusy = false; }
}, 5000);

initOnboarding(); loadExgAutoPrefs(); loadOverview(); loadExgMeta(); loadExgServers(); loadWheels(); loadApexStatus(); loadCs2Status(); loadBiliMods(); loadReinstall(); loadAutoStatus();
