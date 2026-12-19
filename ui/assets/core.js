const api = async (url, body) => {
  try {
    const opt = body !== undefined ? { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify(body) } : {};
    const r = await fetch(url, opt);
    let data = null;
    try {
      data = await r.json();
    } catch (_) {
      data = null;
    }
    if (!data || typeof data !== 'object') {
      const msg = r.ok ? '响应格式异常' : `请求失败 (HTTP ${r.status})`;
      return { ok: false, error: msg, msg, problem: { code: 'bad_response', message: msg } };
    }
    if (!r.ok || data.ok === false) {
      const msg = (data.problem && data.problem.message) || data.error || data.msg || data.message || `请求失败 (HTTP ${r.status})`;
      return { ...data, ok: false, error: msg };
    }
    return data;
  } catch (err) {
    const msg = '连接工具箱服务失败：' + (err && err.message ? err.message : '网络中断');
    return { ok: false, error: msg, msg, problem: { code: 'network_error', message: msg } };
  }
};
const toast = (msg) => {
  const el = document.getElementById('toast');
  el.textContent = msg; el.classList.add('show');
  clearTimeout(window._tt);
  window._tt = setTimeout(() => el.classList.remove('show'), 2800);
};

function switchApexSub(id, btn) {
  ['video','keys','launch','recoil','web'].forEach(k => { const el = document.getElementById('apex-sub-' + k); if (el) el.style.display = (k === id ? 'block' : 'none'); });
  document.querySelectorAll('.subtab-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
}

async function loadOverview() {
  const d = await api('/api/overview');
  if (!d.ok) return;
  const ap = document.getElementById('ovApex');
  ap.textContent = `Apex ${d.apex_res} · ${d.apex_readonly ? '只读已锁' : '未锁只读'}`;
  ap.className = 'pill ' + (d.apex_readonly ? 'pill-ok' : 'pill-gold');
  const cs = document.getElementById('ovCs2');
  cs.textContent = d.cs2_pure ? `CS2 纯净模式 (${d.cs2_mods_count}包)` : `CS2 Mod 已挂载 (${d.cs2_mods_count}包)`;
  cs.className = 'pill ' + (d.cs2_pure ? 'pill-ok' : 'pill-pink');
  const al = document.getElementById('ovAster');
  al.textContent = d.asterlink_running ? '文析助手 在线' : '文析助手 未启动';
  al.className = 'pill ' + (d.asterlink_running ? 'pill-ok' : '');
}

async function createShortcut() {
  const d = await api('/api/shortcut', {});
  toast(d.msg || d.error);
}


async function openTarget(target) {
  const d = await api('/api/open', {target});
  if (d && (d.msg || d.error)) toast(d.msg || d.error);
}
async function copyClue(txt) { await api('/api/open', {target: 'copy:' + txt}); toast('已复制下载链接'); }

async function exportSharePack(source=false) {
  const btn = document.getElementById('sharePackBtn');
  if (btn) { btn.disabled = true; btn.textContent = '⏳ 正在打包纯净分享包...'; }
  toast('正在剔除隐私数据并生成朋友纯净分享包...');
  try {
    const d = await api('/api/reinstall/share_pack', {source});
    if (!d.ok) {
      toast(d.error || d.msg || '生成分享包失败');
      return;
    }
    window._lastShareDir = d.dir || '';
    const resEl = document.getElementById('sharePackResult');
    if (resEl) resEl.textContent = `已导出：${d.path}（${d.size_mb} MB，共 ${d.file_count} 个文件）`;
    const openBtn = document.getElementById('openShareDirBtn');
    if (openBtn) openBtn.style.display = 'inline-flex';
    toast(d.msg || '分享包已生成');
    if (d.dir) await api('/api/open', {target: d.dir});
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = '🎁 立即打包纯净分享包'; }
  }
}
