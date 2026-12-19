function radarText(value) {
  const el = document.createElement('span');
  el.textContent = value ?? '';
  return el.innerHTML;
}
let radarVersion;
let radarItems = [], radarFilter = 'ALL';
async function loadBiliMods() {
  const d = await api('/api/bili/mods');
  radarItems = d.items || [];
  document.getElementById('radarMeta').textContent = d.updated_at ? `上次扒取：${d.updated_at} · 共 ${radarItems.length} 条` : '尚未扒取';
  renderRadar();
}
let biliScanBusy = false;
async function scanBiliMods() {
  if (biliScanBusy) {
    toast('B 站雷达正在后台扒取中，请稍候...');
    return;
  }
  biliScanBusy = true;
  const btn = document.getElementById('scanBtn');
  const metaEl = document.getElementById('radarMeta');
  const kw = document.getElementById('radarKw').value;
  btn.disabled = true;
  btn.textContent = '⏳ 正在提交后台异步扒取...';
  try {
    const r = await fetch('/api/bili/scan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Prefer': 'respond-async' },
      body: JSON.stringify({ keywords: kw }),
    });
    let d = null;
    try { d = await r.json(); } catch (_) { d = null; }
    if (!d || typeof d !== 'object') {
      toast(`扒取请求异常 (HTTP ${r.status})`);
      return;
    }

    // Async 202 path: poll status_url without blocking UI
    if (r.status === 202) {
      if (!d.job_id || !d.status_url) {
        toast('异步任务响应缺少状态地址，已中止');
        return;
      }
      const startedAt = Date.now();
      toast('已转入后台异步扒取，你可以先切去别的页签');
      while (true) {
        const sec = Math.floor((Date.now() - startedAt) / 1000);
        btn.textContent = `⏳ 后台异步扒取中 (${sec}s)...`;
        if (metaEl) metaEl.textContent = `后台异步扒取中 · 已用时 ${sec} 秒（可自由切换页面）`;
        await new Promise(res => setTimeout(res, 1200));
        const jr = await api(d.status_url);
        if (!jr.ok) {
          toast((jr.problem && jr.problem.message) || jr.error || '查询扫描状态失败');
          if (metaEl) metaEl.textContent = '异步扒取中断（请重试）';
          return;
        }
        if (jr.status === 'succeeded') {
          const finalRes = jr.result || {};
          radarItems = finalRes.items || [];
          if (metaEl) metaEl.textContent = `刚刚异步更新 · 共 ${radarItems.length} 条`;
          renderRadar();
          toast(`异步扒取完成！共找到 ${radarItems.length} 条相关 Mod`);
          return;
        }
        if (jr.status === 'failed') {
          const errMsg = jr.error || '后台扒取失败';
          if (metaEl) metaEl.textContent = `扒取失败：${errMsg}`;
          toast(`扒取失败：${errMsg}`);
          return;
        }
      }
    }

    // Fallback sync 200 path (backward compatible)
    if (!r.ok || d.ok === false) {
      const msg = (d.problem && d.problem.message) || d.error || `扒取失败 (HTTP ${r.status})`;
      toast(msg);
      return;
    }
    radarItems = d.items || [];
    if (metaEl) metaEl.textContent = `刚刚更新 · 共 ${radarItems.length} 条`;
    renderRadar();
    toast(`扒取完成！共找到 ${radarItems.length} 条相关 Mod`);
  } catch (err) {
    toast('连接服务失败：' + (err && err.message ? err.message : '网络中断'));
  } finally {
    biliScanBusy = false;
    btn.disabled = false;
    btn.textContent = '🔄 立即重新扒取';
  }
}
function filterMods(tag) { radarFilter = tag; renderRadar(); }
function renderRadar() {
  const box = document.getElementById('radarGrid');
  const needClue = document.getElementById('onlyClueChk')?.checked;
  const sortBy = document.getElementById('radarSortSel')?.value || 'DEFAULT';
  const panF = document.getElementById('radarPanSel')?.value || 'ALL';
  let list = radarItems.filter(x => {
    const tagOk = radarFilter === 'ALL' || x.title.includes(radarFilter) || (x.tags||[]).includes(radarFilter);
    const clueOk = !needClue || (x.clues && x.clues.length > 0);
    const cluesStr = JSON.stringify(x.clues || []).toLowerCase();
    const panOk = panF === 'ALL' || (panF === 'BAIDU' ? cluesStr.includes('baidu.com') : (x.clues && x.clues.length > 0 && !cluesStr.includes('baidu.com')));
    return tagOk && clueOk && panOk;
  });
  if (sortBy === 'PLAY_DESC') list = [...list].sort((a,b) => (parseInt(b.play,10)||0) - (parseInt(a.play,10)||0));
  else if (sortBy === 'NEW_DESC') list = [...list].sort((a,b) => String(b.pub_str||'').localeCompare(String(a.pub_str||'')));
  else if (sortBy === 'CLUE_FIRST') list = [...list].sort((a,b) => ((b.clues?.length||0) > 0 ? 1 : 0) - ((a.clues?.length||0) > 0 ? 1 : 0));
  box.innerHTML = list.map((it, index) => `
    <div class="mod-card">
      <div class="row" style="gap:5px;">
        ${(it.tags||[]).map(t => `<span class="pill ${t==='免费鸡蛋'||t==='限时'?'pill-gold':'pill-pink'}">${radarText(t)}</span>`).join('')}
        <span style="font-size:11px;color:var(--text-sub);margin-left:auto">${radarText(it.pub_str)}</span>
      </div>
      <h4>${it.in_library ? '<span class="pill pill-gold">✅ 已入库</span> ' : ''}${radarText(it.title)}</h4>
      <div style="font-size:11.5px;color:var(--text-sub)">UP：${radarText(it.author)} · 播放 ${radarText(it.play)} · ${radarText(it.bvid)}</div>
      ${it.clues && it.clues.length ? `<div class="mod-clue">🔗 识别线索：${radarText(it.clues.join(' | '))}</div>` : ''}
      ${it.pinned_comment ? `<div style="font-size:11.5px;color:#cfc7f2;line-height:1.45;user-select:text;">置顶/热评：${radarText(it.pinned_comment.slice(0,110))}</div>` : ''}
      <div class="row" style="margin-top:auto;padding-top:6px;">
        <button class="btn btn-primary btn-sm" data-open="${index}">去 B 站领取</button>
        ${it.clues?.length ? `<button class="btn btn-gold btn-sm" data-send="${index}" ${it.in_library || !it.clues.some(c => /^https?:/i.test(c)) ? 'disabled' : ''}>送文析下载</button><button class="btn btn-sm" data-copy="${index}">仅复制</button>` : ''}
      </div>
    </div>
  `).join('') || '<div style="color:var(--text-sub);padding:14px;">没有符合筛选条件的记录。</div>';
  box.onclick = event => {
    const {open, send, copy} = event.target.dataset;
    if (open !== undefined && /^https?:\/\//i.test(list[open].url)) openTarget(list[open].url);
    if (send !== undefined) autoSendOne(list[send].clues.find(c => /^https?:/i.test(c)));
    if (copy !== undefined) copyClue(list[copy].clues[0]);
  };
}

function renderDispatchQueue(box, rows) {
  let panel = document.getElementById('dispatchQueue');
  if (!panel) {
    panel = document.createElement('div');
    panel.id = 'dispatchQueue';
    panel.style.cssText = 'max-height:184px;overflow:auto;font-size:12px;line-height:1.8';
    box.before(panel);
  }
  const states = {queued:'排队中',sending:'派发中',sent:'已派发 · 待匹配',failed:'失败',imported:'已自动入库'};
  const count = key => rows.filter(r => r.state === key).length;
  const done = rows.length - count('queued') - count('sending');
  panel.hidden = !rows.length;
  panel.innerHTML = `<strong>文析队列 · 已处理 ${done}/${rows.length} · 已入库 ${count('imported')} · 失败 ${count('failed')}</strong>
    <progress value="${done}" max="${rows.length || 1}" style="margin-left:10px;accent-color:#b28dff"></progress>
    ${rows.map((r,i) => `<div class="row" style="gap:8px;padding:3px 0">
    <span class="pill ${r.imported ? 'pill-gold' : ''}">${states[r.state] || '未知'}</span>
    <span style="flex:1">${radarText(r.title)} ${radarText(r.message)}</span>
    <span style="color:var(--text-sub)">${radarText(r.sent_at?.replace('T',' '))} · ${Number(r.attempts)} 次</span>
    ${r.state === 'failed' ? `<button class="btn btn-sm" data-retry="${i}">重试</button>` : ''}</div>`).join('')}`;
  panel.onclick = async event => {
    const row = rows[event.target.dataset.retry];
    if (!row) return;
    event.target.disabled = true;
    try {
      const res = await api('/api/auto/send', {retry_id:row.id});
      toast(res.msg || res.error);
    } finally { await loadAutoStatus(); }
  };
}

async function loadAutoStatus() {
  const d = await api('/api/auto/status');
  if (!d.ok) return;
  document.getElementById('autoWatchChk').checked = !!d.auto_watch;
  const box = document.getElementById('autoLogBox');
  if (d.logs?.length) box.innerHTML = d.logs.map(x => `<div>${radarText(x)}</div>`).join('');
  renderDispatchQueue(box, d.queue || []);
  const changed = radarVersion !== undefined && radarVersion !== d.library_version;
  radarVersion = d.library_version;
  if (changed && !biliScanBusy) await loadBiliMods();
}
async function toggleAutoWatch() { const d = await api('/api/auto/toggle', {auto_watch: document.getElementById('autoWatchChk').checked}); toast(d.msg || d.error); }
async function autoSendOne(link) { toast('正在自动唤醒文析助手并推送链接...'); const d = await api('/api/auto/send', {link}); toast(d.msg || d.error); loadAutoStatus(); }
async function batchAutoSend() { const d = await api('/api/auto/batch_send', {}); toast(d.msg || d.error); loadAutoStatus(); }

// --- REINSTALL ---
