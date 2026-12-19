function switchExgSub(id, btn) {
  ['servers', 'maps', 'wheels'].forEach(k => {
    const el = document.getElementById('exg-sub-' + k);
    if (el) el.style.display = (k === id ? 'block' : 'none');
  });
  document.querySelectorAll('.exg-sub-btn').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
}

let allServers = [], wheelFiles = [], queueTimer = null;
let exgAutoRemain = 3, exgAutoBusy = false;
function getExgAutoSec() {
  const el = document.getElementById('exgAutoSec');
  const v = parseInt(el ? el.value : '3', 10);
  return Number.isFinite(v) && v >= 2 ? v : 3;
}
function isExgAutoOn() {
  const el = document.getElementById('exgAutoChk');
  return el ? !!el.checked : true;
}
function updateExgCdLabel() {
  const el = document.getElementById('exgAutoCd');
  if (!el) return;
  el.textContent = isExgAutoOn() ? (exgAutoRemain + 's') : '关';
}
function saveExgAutoPrefs() {
  try {
    localStorage.setItem('sl_exg_auto_on', isExgAutoOn() ? '1' : '0');
    localStorage.setItem('sl_exg_auto_sec', String(getExgAutoSec()));
  } catch (_) {}
  api('/api/prefs', {
    exg_auto_on: isExgAutoOn(),
    exg_auto_sec: getExgAutoSec(),
  }).catch(() => {});
  exgAutoRemain = getExgAutoSec();
  updateExgCdLabel();
}
function loadExgAutoPrefs() {
  try {
    const on = localStorage.getItem('sl_exg_auto_on');
    const sec = localStorage.getItem('sl_exg_auto_sec');
    const chk = document.getElementById('exgAutoChk');
    const sel = document.getElementById('exgAutoSec');
    if (chk && on !== null) chk.checked = (on !== '0');
    if (sel && sec) sel.value = sec;
  } catch (_) {}
  exgAutoRemain = getExgAutoSec();
  updateExgCdLabel();
}
async function manualRefreshExg() {
  exgAutoRemain = getExgAutoSec();
  updateExgCdLabel();
  await Promise.all([loadExgServers(), loadExgMeta()]);
  toast('已同步最新 EXG 官方服列表与人数');
}

let _lastExgOkTime = '';
async function loadExgServers() {
  const d = await api('/api/exg/servers');
  const hasItems = Array.isArray(d.servers) && d.servers.length > 0;
  if (d.ok && hasItems) {
    allServers = d.servers;
    _lastExgOkTime = new Date().toLocaleTimeString();
    document.getElementById('svCount').textContent = allServers.length + ' 服';
    document.getElementById('svUpdated').textContent = d.updated
      ? ((d.source === 'live' ? '官方实时接口：' : '本地缓存：') + d.updated.slice(0,19).replace('T',' '))
      : ('已更新 ' + _lastExgOkTime);
    renderServers();
    return;
  }
  const errMsg = (d.problem && d.problem.message) || d.error || d.msg || '刷新列表失败';
  if (allServers.length > 0) {
    document.getElementById('svUpdated').textContent = `刷新失败（保留现有 ${allServers.length} 服${_lastExgOkTime ? ' · ' + _lastExgOkTime : ''}）`;
    return;
  }
  allServers = [];
  document.getElementById('svCount').textContent = '0 服';
  document.getElementById('svUpdated').textContent = errMsg;
  renderServers();
}
const selectedQueueIds = new Set();

function updateMultiQueueBtn() {
  const cnt = selectedQueueIds.size;
  const btn = document.getElementById('multiQueueBtn');
  const clr = document.getElementById('clearMultiBtn');
  if (btn) btn.textContent = cnt ? `🎯 多服同挤 (${cnt})` : '🎯 多服同挤 (0)';
  if (clr) clr.style.display = cnt ? 'inline-flex' : 'none';
}

function toggleSelectServer(id, checked) {
  if (checked) selectedQueueIds.add(id);
  else selectedQueueIds.delete(id);
  updateMultiQueueBtn();
  const row = document.querySelector(`.sv-item[data-sid="${id}"]`);
  if (row) row.classList.toggle('picked', checked);
}

function clearSelectedServers() {
  selectedQueueIds.clear();
  updateMultiQueueBtn();
  renderServers();
}

async function copyConnectFromRow(ev, el) {
  ev.preventDefault();
  const ip = el.dataset.ip || '';
  const port = el.dataset.port || '27015';
  const name = el.dataset.name || '';
  if (!ip) return;
  const cmd = `connect ${ip}:${port}`;
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(cmd).catch(() => {});
    }
  } catch (_) {}
  await api('/api/open', {target: 'copy:' + cmd});
  toast(`📋 已复制控制台指令：${cmd}${name ? '（' + name + '）' : ''}`);
}

function renderServers() {
  const q = (document.getElementById('svSearch').value || '').toLowerCase();
  const box = document.getElementById('svList');
  const modeF = document.getElementById('exgModeFilter')?.value || 'ALL';
  const slotF = document.getElementById('exgSlotFilter')?.value || 'ALL';
  const sortBy = document.getElementById('exgSortBy')?.value || 'DEFAULT';
  let list = allServers.filter(s => {
    const blob = (s.name + ' ' + s.map + ' ' + s.map_cn + ' ' + s.difficulty + ' ' + s.ip).toLowerCase();
    if (q && !blob.includes(q)) return false;
    if (modeF === 'ZE' && !(/\bze_|僵尸逃跑|逃跑/i.test(blob))) return false;
    if (modeF === 'ZM' && !(/\bzm_|感染|僵尸感染/i.test(blob))) return false;
    if (modeF === 'PVE' && !(/pve|副本|剧情|boss/i.test(blob))) return false;
    if (modeF === 'FUN' && !(/mg_|kz_|surf_|bhop|娱乐|身法|跳/i.test(blob))) return false;
    const isFull = s.max_players > 0 && s.players >= s.max_players;
    if (slotF === 'OPEN' && (isFull || s.max_players <= 0)) return false;
    if (slotF === 'FULL' && !isFull) return false;
    if (slotF === 'HOT' && (s.players || 0) < 20) return false;
    if (slotF === 'FAV' && !s.favorite) return false;
    return true;
  });
  if (sortBy === 'PLAYERS_DESC') list = [...list].sort((a,b) => (b.players||0) - (a.players||0));
  else if (sortBy === 'SLOTS_DESC') list = [...list].sort((a,b) => ((b.max_players||0)-(b.players||0)) - ((a.max_players||0)-(a.players||0)));
  else if (sortBy === 'MAP_ASC') list = [...list].sort((a,b) => String(a.map||'').localeCompare(String(b.map||'')));
  box.innerHTML = list.map(s => {
    const mapLabel = s.map_cn || s.map || '-';
    const isFull = s.players >= s.max_players && s.max_players > 0;
    const picked = selectedQueueIds.has(s.id);
    const safeName = String(s.name || '').replace(/"/g, '&quot;');
    return `
    <div class="sv-item ${s.favorite ? 'fav' : ''} ${picked ? 'picked' : ''}" data-sid="${s.id}" data-ip="${s.ip}" data-port="${s.port}" data-name="${safeName}" oncontextmenu="copyConnectFromRow(event, this)" title="右键直接复制 connect ${s.ip}:${s.port}">
      <div><input type="checkbox" class="sv-chk" ${picked ? 'checked' : ''} onchange="toggleSelectServer('${s.id}', this.checked)" title="勾选加入多服同挤"></div>
      <div class="star-btn ${s.favorite ? 'on' : ''}" title="收藏置顶" onclick="toggleFav('${s.id}')">${s.favorite ? '★' : '☆'}</div>
      <div class="sv-cell" title="${safeName} (${s.ip}:${s.port}) · 右键复制指令">
        <span class="sv-title">${s.name}</span>
        ${s.region ? `<span class="pill" style="padding:1px 5px;font-size:10px;flex-shrink:0;">${s.region}</span>` : ''}
      </div>
      <div class="sv-cell" title="${mapLabel}${s.map ? ' · ' + s.map : ''}">
        <span class="sv-title" style="font-weight:500;">${mapLabel}</span>
        ${s.difficulty ? `<span class="pill pill-pink" style="padding:1px 5px;font-size:10px;flex-shrink:0;">${s.difficulty}</span>` : ''}
      </div>
      <div style="text-align:center;">
        <span id="pl-${s.id}" class="pill ${isFull ? 'pill-err' : 'pill-ok'}" style="padding:1px 6px;font-size:11px;">${s.players}/${s.max_players}</span>
      </div>
      <div id="ping-${s.id}" class="sv-ping">-</div>
      <div class="sv-acts">
        <button class="btn btn-primary btn-sm" onclick="connectSv('${s.ip}',${s.port})">直连</button>
        <button class="btn btn-gold btn-sm" onclick="startQueue('${s.name}','${s.ip}',${s.port})">挤服</button>
        <button class="btn btn-sm" onclick="queryOne('${s.id}','${s.ip}',${s.port})">测速</button>
        ${s.workshop_id ? `<button class="btn btn-sm" title="创意工坊地图" onclick="openTarget('https://steamcommunity.com/sharedfiles/filedetails/?id=${s.workshop_id}')">工坊</button>` : ''}
      </div>
    </div>`;
  }).join('') || '<div style="color:var(--text-sub);padding:12px;">没有匹配的服务器</div>';
  updateMultiQueueBtn();
}
async function toggleFav(id) { await api('/api/exg/favorite', {id}); loadExgServers(); }
async function addCustomServer() {
  const d = await api('/api/exg/add_custom', {name: csName.value, ip: csIp.value, port: parseInt(csPort.value || '27015', 10)});
  toast(d.msg || d.error);
  if (d.ok) { csName.value = ''; csIp.value = ''; loadExgServers(); }
}
async function queryAllServers() {
  const btn = document.getElementById('pingAllBtn');
  btn.disabled = true; btn.textContent = '⏳ 并发测速中...';
  try {
    const d = await api('/api/exg/query_all', {servers: allServers});
    const res = d.results || {};
    let okCnt = 0;
    for (const s of allServers) {
      const r = res[s.id];
      if (r && r.ok) {
        okCnt++;
        s.players = r.players; s.max_players = r.max_players; if (r.map) s.map = r.map;
        const pl = document.getElementById('pl-' + s.id), pg = document.getElementById('ping-' + s.id);
        if (pl) { pl.textContent = `${r.players}/${r.max_players}`; pl.className = 'pill ' + (r.players >= r.max_players ? 'pill-err' : 'pill-ok'); }
        if (pg) pg.textContent = `${r.ping_ms} ms · ${r.map}`;
      }
    }
    toast(`全服测速完成，在线响应 ${okCnt}/${allServers.length} 个`);
  } finally { btn.disabled = false; btn.textContent = '⚡ 一键全服测速'; }
}
async function queryOne(id, ip, port) {
  const d = await api('/api/exg/query', {ip, port});
  if (d.ok) {
    const pl = document.getElementById('pl-' + id), pg = document.getElementById('ping-' + id);
    if (pl) pl.textContent = `${d.players}/${d.max_players}`;
    if (pg) pg.textContent = `${d.ping_ms} ms · ${d.map}`;
    toast(`实时人数 ${d.players}/${d.max_players} (${d.ping_ms}ms)`);
  } else toast('查服超时：' + d.error);
}
async function connectSv(ip, port) { await api('/api/exg/connect', {ip, port}); toast(`正在直连 ${ip}:${port}（已同步复制 connect 指令）`); }
let queueRunId = 0, queueCtrl = null;
function getQueueIntervalMs() {
  const el = document.getElementById('queueIntervalSel');
  const v = parseInt(el ? el.value : '100', 10);
  return Number.isFinite(v) && v >= 100 ? v : 100;
}
function getQueueSlotMode() {
  const el = document.getElementById('queueSlotSel');
  return el ? el.value : 'vip';
}
function getQueueThreshold(maxPlayers) {
  const m = getQueueSlotMode();
  if (m === 'vip') return Math.max(1, maxPlayers - 1);
  if (m === 'vip2') return Math.max(1, maxPlayers - 2);
  return Math.max(1, maxPlayers - 3);
}
function isQueueForceMode() {
  const el = document.getElementById('queueForceChk');
  return !!(el && el.checked);
}
function onQueueForceChange() {
  const force = isQueueForceMode();
  const sel = document.getElementById('queueIntervalSel');
  if (force && sel && parseInt(sel.value, 10) < 1000) {
    sel.value = '1000';
    toast('已开启暴力硬挤：间隔已自动设为 1.0 秒防连弹，你可按需手动调整');
  } else if (force) {
    toast('已开启暴力硬挤：将无视人数按设定间隔直接发送进服连接');
  } else {
    toast('已切回智能查人挤服模式');
  }
  saveQueuePrefs();
}
function saveQueuePrefs() {
  try {
    localStorage.setItem('sl_queue_interval', String(getQueueIntervalMs()));
    localStorage.setItem('sl_queue_slot', getQueueSlotMode());
    const chk = document.getElementById('queueSoundChk');
    localStorage.setItem('sl_queue_sound', chk && chk.checked ? '1' : '0');
    localStorage.setItem('sl_queue_force', isQueueForceMode() ? '1' : '0');
  } catch (_) {}
}
function loadQueuePrefs() {
  try {
    const iv = localStorage.getItem('sl_queue_interval');
    const sm = localStorage.getItem('sl_queue_slot');
    const snd = localStorage.getItem('sl_queue_sound');
    const frc = localStorage.getItem('sl_queue_force');
    const sel = document.getElementById('queueIntervalSel');
    const ssel = document.getElementById('queueSlotSel');
    const chk = document.getElementById('queueSoundChk');
    const fchk = document.getElementById('queueForceChk');
    if (sel && iv && [...sel.options].some(o => o.value === iv)) sel.value = iv;
    if (ssel && sm) ssel.value = sm;
    if (chk && snd !== null) chk.checked = (snd !== '0');
    if (fchk && frc !== null) fchk.checked = (frc === '1');
  } catch (_) {}
}
function playQueueChime() {
  try {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    const ctx = new AC();
    const notes = [880, 1174.66, 1567.98];
    const now = ctx.currentTime;
    notes.forEach((freq, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'triangle';
      osc.frequency.setValueAtTime(freq, now + i * 0.11);
      gain.gain.setValueAtTime(0.001, now + i * 0.11);
      gain.gain.exponentialRampToValueAtTime(0.24, now + i * 0.11 + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.001, now + i * 0.11 + 0.28);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + i * 0.11);
      osc.stop(now + i * 0.11 + 0.30);
    });
    setTimeout(() => { try { ctx.close(); } catch (_) {} }, 1000);
  } catch (_) {}
}
loadQueuePrefs();
function startQueue(name, ip, port) {
  startQueueTargets([{ name, ip, port }]);
}

function startMultiQueue() {
  const targets = allServers
    .filter(s => selectedQueueIds.has(s.id) && s.ip)
    .map(s => ({ id: s.id, name: s.name, ip: s.ip, port: s.port }));
  if (!targets.length) {
    toast('请先勾选左侧要一起挤的服务器复选框');
    return;
  }
  startQueueTargets(targets);
}

function startQueueTargets(targets) {
  stopQueue();
  if (!targets || !targets.length) return;
  const runId = ++queueRunId;
  let tries = 0;
  let rrIdx = 0;
  const isMulti = targets.length > 1;
  const headLabel = isMulti
    ? `🎯 多服同挤 (${targets.length} 服)：${targets.map(t => t.name).slice(0, 3).join(' / ')}${targets.length > 3 ? ' ...' : ''}`
    : `✦ 自动挤服中：${targets[0].name} (${targets[0].ip}:${targets[0].port})`;
  document.getElementById('queueBanner').style.display = 'flex';
  document.getElementById('queueText').textContent = headLabel;
  document.getElementById('queueSub').textContent = '正在发起第 1 次检测...';

  const triggerHit = async (hit, msgText) => {
    const chk = document.getElementById('queueSoundChk');
    if (!chk || chk.checked) playQueueChime();
    stopQueue();
    if (hit) await connectSv(hit.ip, hit.port);
    toast(msgText);
  };

  const tick = async () => {
    if (runId !== queueRunId) return;
    tries++;
    const waitMs = getQueueIntervalMs();

    // --- 统一进服/加载即停检测（GSI 进服 + CS2 加载/直连中均立即停挤） ---
    let gsiHint = '';
    try {
      const ig = await api('/api/cs2/in_game');
      if (runId !== queueRunId) return;
      if (ig && ig.ok && (ig.should_stop_queue || ig.in_game || ig.connecting)) {
        const mapTxt = ig.map ? `（${ig.map}）` : '';
        const stateTxt = ig.in_game ? `已成功进服${mapTxt}` : `正在加载/进入服务器${mapTxt}`;
        await triggerHit(null, `🎉 检测到 CS2 ${stateTxt}，已自动停止挤服！`);
        return;
      }
      gsiHint = (ig && ig.gsi_active) ? ' · 进服即停就绪' : ' · 建议重启CS2启用GSI即停';
    } catch (_) {}

    // --- 暴力硬挤模式（支持单服/多服轮流硬连 + 进服/加载自动停） ---
    if (isQueueForceMode()) {
      const forceWaitMs = Math.max(300, waitMs);
      const cur = targets[rrIdx % targets.length];
      rrIdx++;
      try {
        const res = await api('/api/exg/connect', { ip: cur.ip, port: cur.port });
        if (runId !== queueRunId) return;
        if (res && res.ok) {
          const tgtTag = isMulti ? `[${cur.name}] ` : '';
          document.getElementById('queueSub').textContent =
            `🔥 暴力硬挤 · 第 ${tries} 次 ${tgtTag}已发直连 · ${(forceWaitMs/1000).toFixed(1)}s${gsiHint}`;
        } else {
          document.getElementById('queueSub').textContent =
            `🔥 暴力硬挤 · 第 ${tries} 次连接异常，${(forceWaitMs/1000).toFixed(1)}s 后重试`;
        }
      } catch (_) {
        if (runId !== queueRunId) return;
        document.getElementById('queueSub').textContent = `🔥 暴力硬挤 · 第 ${tries} 次请求失败，自动重试中...`;
      }
      if (runId === queueRunId) {
        queueTimer = setTimeout(tick, forceWaitMs);
      }
      return;
    }

    // --- 智能查人模式（单服 & 多服并发查人，任一服返回有空位瞬间抢进，不等慢服） ---
    if (queueCtrl) { try { queueCtrl.abort(); } catch (_) {} }
    queueCtrl = new AbortController();
    const abortTimer = setTimeout(() => { try { queueCtrl.abort(); } catch (_) {} }, Math.max(950, waitMs + 700));
    try {
      const modeTag = getQueueSlotMode() === 'normal' ? '普通' : '👑VIP';
      const batch = targets.length <= 6 ? targets : [targets[(tries - 1) % targets.length]];
      let earlyHit = false;
      const results = await Promise.all(batch.map(async (t) => {
        try {
          const r = await fetch('/api/exg/query', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ ip: t.ip, port: t.port }),
            signal: queueCtrl.signal,
          });
          const d = await r.json();
          if (!earlyHit && runId === queueRunId && d && d.ok && Number.isFinite(d.max_players) && d.max_players > 0 && Number.isFinite(d.players)) {
            const limit = getQueueThreshold(d.max_players);
            if (d.players <= limit) {
              earlyHit = true;
              try { queueCtrl.abort(); } catch (_) {}
              await triggerHit(
                t,
                `🎉 ${t.name} 达到${modeTag}进服线 (${d.players}/${d.max_players})！已瞬间直连并停止挤服`
              );
            }
          }
          return { t, d };
        } catch (_) {
          return { t, d: { ok: false } };
        }
      }));
      if (earlyHit || runId !== queueRunId) return;

      if (isMulti) {
        const summary = results.map(({ t, d }) =>
          (d && d.ok && d.max_players > 0) ? `${t.name.slice(0, 8)}:${d.players}/${d.max_players}` : `${t.name.slice(0, 8)}:${(d && d.error) ? '无效' : '超时'}`
        ).join(' | ');
        document.getElementById('queueSub').textContent = `第 ${tries} 次 · ${summary} · ${(waitMs/1000).toFixed(1)}s`;
      } else {
        const d0 = results[0].d;
        if (d0 && d0.ok) {
          const limit = getQueueThreshold(d0.max_players || 64);
          document.getElementById('queueSub').textContent =
            `第 ${tries} 次 · ${d0.players}/${d0.max_players} (${modeTag} ≤${limit}进) · ${d0.ping_ms}ms · ${(waitMs/1000).toFixed(1)}s`;
        } else {
          document.getElementById('queueSub').textContent = `第 ${tries} 次 · 服务器无响应，${(waitMs/1000).toFixed(1)} 秒后重试`;
        }
      }
    } catch (_) {
      if (runId !== queueRunId) return;
      document.getElementById('queueSub').textContent = `第 ${tries} 次 · 查询超时，自动重试中...`;
    } finally {
      clearTimeout(abortTimer);
    }
    if (runId === queueRunId) {
      queueTimer = setTimeout(tick, getQueueIntervalMs());
    }
  };
  tick();
}
function stopQueue() {
  queueRunId++;
  if (queueTimer) clearTimeout(queueTimer);
  queueTimer = null;
  if (queueCtrl) { try { queueCtrl.abort(); } catch (_) {} queueCtrl = null; }
  document.getElementById('queueBanner').style.display = 'none';
}
async function loadWheels() {
  const d = await api('/api/exg/wheels'); wheelFiles = d.files || [];
  document.getElementById('wheelSelect').innerHTML = wheelFiles.map((f, i) => `<option value="${i}">${f.name}</option>`).join('');
  selectWheel();
}
function selectWheel() { const idx = document.getElementById('wheelSelect').value; document.getElementById('wheelEditor').value = wheelFiles[idx] ? wheelFiles[idx].content : ''; }
async function saveWheel() {
  const idx = document.getElementById('wheelSelect').value; if (!wheelFiles[idx]) return;
  const content = document.getElementById('wheelEditor').value;
  const d = await api('/api/exg/wheels/save', {name: wheelFiles[idx].name, content});
  if (d.ok) { wheelFiles[idx].content = content; toast('轮盘文件已备份并保存'); } else toast('保存失败：' + d.error);
}

// --- APEX ---

let exgMaps = [];
async function loadExgMeta() {
  const d = await api('/api/exg/meta');
  if (!d.ok) return;
  const p = d.people || {};
  const ov = document.getElementById('ovExgOnline');
  if (ov && Object.keys(p).length) {
    ov.textContent = `EXG 实时：游戏内 ${p['游戏内'] ?? '-'} · 小助手 ${p['小助手'] ?? '-'}`;
  }
  const nb = document.getElementById('exgNoticeBar');
  if (nb && d.notices && d.notices.length) {
    const n0 = d.notices[0];
    nb.textContent = `[${n0.time}] ${n0.title} — ${n0.text.replace(/\s+/g, ' ').slice(0, 88)}`;
    nb.title = d.notices.map(x => `[${x.time}] ${x.title}\n${x.text}`).join('\n\n');
  }
}
async function loadExgMaps() {
  const btn = document.getElementById('loadMapsBtn');
  btn.disabled = true; btn.textContent = '⏳ 拉取中...';
  try {
    const d = await api('/api/exg/maps');
    exgMaps = d.maps || [];
    document.getElementById('mapCount').textContent = exgMaps.length + ' 张图';
    renderExgMaps();
    if (!d.ok) toast('拉取地图库失败：' + (d.error || '网络超时'));
  } finally { btn.disabled = false; btn.textContent = '🗺️ 拉取实时地图与 CD'; }
}
function renderExgMaps() {
  const box = document.getElementById('exgMapList');
  if (!exgMaps.length) return;
  const q = (document.getElementById('mapSearch').value || '').toLowerCase();
  const list = exgMaps.filter(m => (m.name + m.cn + m.diff + m.tag).toLowerCase().includes(q)).slice(0, 40);
  box.innerHTML = list.map(m => `
    <div class="row" style="justify-content:space-between;padding:6px 10px;background:rgba(14,16,36,0.55);border-radius:8px;">
      <div>
        <strong style="color:#fff;">${m.cn || m.name}</strong>
        <span style="opacity:0.7;margin-left:6px;">${m.name}</span>
        ${m.diff ? `<span class="pill pill-pink" style="margin-left:6px;">${m.diff}</span>` : ''}
        <span class="pill ${m.allow ? 'pill-ok' : 'pill-err'}" style="margin-left:4px;">${m.allow ? '可点' : '禁用'} · CD ${m.cd_min}分</span>
      </div>
      <div class="row" style="gap:6px;">
        <span style="font-size:11px;opacity:0.75;">上次：${m.last_run || '-'}</span>
        ${m.workshop_id ? `<button class="btn btn-sm" onclick="openTarget('https://steamcommunity.com/sharedfiles/filedetails/?id=${m.workshop_id}')">工坊</button>` : ''}
      </div>
    </div>
  `).join('') || '<div style="padding:8px;">没有匹配的地图</div>';
}
