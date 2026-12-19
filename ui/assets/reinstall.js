async function loadReinstall() {
  const d = await api('/api/reinstall/status');
  document.getElementById('bkStatus').innerHTML = `
    <div>Apex videoconfig.txt：${d.apex_vc_bk ? '<span class="pill pill-ok">已备份</span>' : '<span class="pill pill-err">未备份</span>'}</div>
    <div>Apex settings.cfg：${d.apex_sc_bk ? '<span class="pill pill-ok">已备份</span>' : '<span class="pill pill-err">未备份</span>'}</div>
    <div>CS2 autoexec.cfg：${d.cs2_autoexec_bk ? '<span class="pill pill-ok">已备份</span>' : '<span class="pill pill-err">未备份</span>'}</div>
    <div>CS2 exgtools 轮盘：${d.cs2_exgtools_bk ? '<span class="pill pill-ok">已备份</span>' : '<span class="pill pill-err">未备份</span>'}</div>
  `;
  if (d.launch_options) {
    document.getElementById('launchApex').value = d.launch_options.apex || '';
    document.getElementById('launchCs2').value = d.launch_options.cs2 || '';
  }
}
async function reinstallBackup() { const d = await api('/api/reinstall/backup', {}); toast(d.msg || d.error); loadReinstall(); }
async function reinstallRestore() { const d = await api('/api/reinstall/restore', {}); toast(d.msg || d.error); loadApexStatus(); loadOverview(); }
async function saveCopyLaunch(which) {
  const d = await api('/api/reinstall/launch_options', {apex: launchApex.value, cs2: launchCs2.value, copy: which});
  toast(d.msg || d.error);
}

function applyReinstLaunchPreset(game, val) {
  if (!val) return;
  const el = document.getElementById(game === 'apex' ? 'launchApex' : 'launchCs2');
  if (el) { el.value = val; toast(`已套用 ${game.toUpperCase()} 启动项预设，点「保存并复制」即可`); }
}
