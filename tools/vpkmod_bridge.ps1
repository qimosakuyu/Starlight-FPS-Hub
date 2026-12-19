param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('install', 'restore', 'inspect')]
    [string]$Action,

    [uint64]$AppId = 730,
    [uint64]$WorkshopId = 0,
    [string]$ModPathsJson = '',
    [string]$WorkshopIds = '',
    [switch]$Merge
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)

Add-Type -AssemblyName PresentationFramework
Add-Type -AssemblyName WindowsBase

$refs = @(
    [System.Windows.Application].Assembly.Location,
    [System.Windows.Threading.Dispatcher].Assembly.Location,
    [System.Console].Assembly.Location
) | Select-Object -Unique

Add-Type -ReferencedAssemblies $refs -TypeDefinition @"
using System;
using System.IO;
using System.Reflection;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Threading;

public static class StarlightSbBridge {
    private static string _dir;
    public static Assembly Asm;

    public static void Init(string dir) {
        _dir = dir;
        if (Application.Current == null) new Application();
        AppDomain.CurrentDomain.AssemblyResolve += (s, e) => {
            var name = new AssemblyName(e.Name).Name;
            var p = Path.Combine(_dir, name + ".dll");
            if (File.Exists(p)) return Assembly.LoadFrom(p);
            return null;
        };
        Asm = Assembly.LoadFrom(Path.Combine(dir, "SourceBox.dll"));
    }

    public static void OnProg(object sender, object ev) {
        if (ev == null) return;
        var t = ev.GetType();
        var msg = t.GetProperty("Message")?.GetValue(ev);
        var typ = t.GetProperty("Type")?.GetValue(ev);
        Console.WriteLine("[SB] " + typ + ": " + msg);
    }

    private static string RunTask(Task task) {
        var frame = new DispatcherFrame();
        string err = null;
        task.ContinueWith(t => {
            if (t.IsFaulted) err = t.Exception?.GetBaseException()?.Message ?? t.Exception?.ToString();
            frame.Continue = false;
        });
        Dispatcher.PushFrame(frame);
        return err;
    }

    public static object FindWorkshopVpk(ulong appId, ulong workshopId) {
        var sl = Asm.GetType("SourceBox.Utils.SteamHelper.SteamLibrary");
        var app = sl.GetMethod("ReadAppInfo").Invoke(null, new object[] { appId, false });
        if (app == null) return null;
        var addons = (System.Collections.IEnumerable)app.GetType()
            .GetMethod("ReadInstalledWorkshopAddons")
            .Invoke(app, new object[] { false });
        foreach (var a in addons) {
            if ((ulong)a.GetType().GetProperty("WorkshopID").GetValue(a) == workshopId) {
                return a;
            }
        }
        return null;
    }

    public static bool IsBackup(string vpkPath) {
        var pkg = Asm.GetType("SourceBox.Utils.SourceHelper.ValvePak.Package");
        return (bool)pkg.GetMethod("IsBackup").Invoke(null, new object[] { vpkPath });
    }

    public static bool Restore(string vpkPath) {
        var pkg = Asm.GetType("SourceBox.Utils.SourceHelper.ValvePak.Package");
        return (bool)pkg.GetMethod("Restore").Invoke(null, new object[] { vpkPath });
    }

    public static string Install(ulong appId, object vpkFile, string[] modPaths, bool reBackup, bool merge) {
        var sjmT = Asm.GetType("SourceBox.Utils.ConfigHelper.LiteDBStructs.SettingJoinMod");
        var mods = Array.CreateInstance(sjmT, modPaths.Length);
        for (int i = 0; i < modPaths.Length; i++) {
            var m = Activator.CreateInstance(sjmT);
            sjmT.GetProperty("FullPath").SetValue(m, modPaths[i]);
            sjmT.GetProperty("IsEnabled").SetValue(m, true);
            mods.SetValue(m, i);
        }
        var instT = Asm.GetType("SourceBox.ViewModels.Pages.AddonsManager.VpkMod.VpkModInstaller");
        var inst = Activator.CreateInstance(instT, new object[] { 4 });
        var cbT = Asm.GetType("SourceBox.ViewModels.Pages.AddonsManager.VpkMod.OnProgressChangedEvent");
        var mi = typeof(StarlightSbBridge).GetMethod("OnProg", BindingFlags.Public | BindingFlags.Static);
        var del = Delegate.CreateDelegate(cbT, mi);
        instT.GetEvent("ProgressChanged").AddEventHandler(inst, del);

        var meth = instT.GetMethod("InstallWorkshopMods", BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance);
        var task = (Task)meth.Invoke(inst, new object[] { appId, vpkFile, mods, reBackup, merge });
        var err = RunTask(task);
        try { Asm.GetType("SourceBox.Utils.ConfigHelper.Database")?.GetMethod("Dispose")?.Invoke(null, null); } catch {}
        return err ?? "OK";
    }

    public static void DisposeDb() {
        try { Asm.GetType("SourceBox.Utils.ConfigHelper.Database")?.GetMethod("Dispose")?.Invoke(null, null); } catch {}
    }
}
"@

$sbDir = Join-Path $PSScriptRoot 'SourceBox'
if (-not (Test-Path (Join-Path $sbDir 'SourceBox.dll'))) {
    $res = @{ ok = $false; error = "未找到 SourceBox.dll: $sbDir" }
    Write-Output ("RESULT_JSON:" + ($res | ConvertTo-Json -Compress))
    exit 1
}

[StarlightSbBridge]::Init($sbDir)

try {
    if ($Action -eq 'inspect') {
        $ids = @()
        if ($WorkshopIds) {
            $ids = @($WorkshopIds -split ',' | Where-Object { $_.Trim() -match '^\d+$' } | ForEach-Object { [uint64]$_.Trim() })
        } elseif ($WorkshopId -gt 0) {
            $ids = @($WorkshopId)
        }
        $items = @{}
        foreach ($wid in $ids) {
            $vf = [StarlightSbBridge]::FindWorkshopVpk($AppId, $wid)
            if ($null -ne $vf) {
                $fp = [string]$vf.FullPath
                $hasBk = [StarlightSbBridge]::IsBackup($fp)
                $fi = Get-Item -LiteralPath $fp -ErrorAction SilentlyContinue
                $items[[string]$wid] = @{
                    found = $true
                    workshop_id = $wid
                    display_name = [string]$vf.DisplayName
                    vpk_path = $fp
                    has_backup = $hasBk
                    mtime = if ($fi) { [int64]([DateTimeOffset]$fi.LastWriteTimeUtc).ToUnixTimeSeconds() } else { 0 }
                    size = if ($fi) { [int64]$fi.Length } else { 0 }
                }
            } else {
                $items[[string]$wid] = @{
                    found = $false
                    workshop_id = $wid
                }
            }
        }
        [StarlightSbBridge]::DisposeDb()
        $out = @{ ok = $true; items = $items }
        Write-Output ("RESULT_JSON:" + ($out | ConvertTo-Json -Depth 5 -Compress))
        exit 0
    }

    if ($WorkshopId -eq 0) {
        throw "缺少 WorkshopId"
    }
    $vf = [StarlightSbBridge]::FindWorkshopVpk($AppId, $WorkshopId)
    if ($null -eq $vf) {
        throw "未在 Steam 创意工坊中找到目标资源包 (AppID=$AppId, WorkshopID=$WorkshopId)，请先在 Steam 订阅或进一次对应社区服下载资源包"
    }
    $vpkPath = [string]$vf.FullPath
    $dispName = [string]$vf.DisplayName

    if ($Action -eq 'restore') {
        $hasBk = [StarlightSbBridge]::IsBackup($vpkPath)
        $restored = $false
        if ($hasBk) {
            $restored = [StarlightSbBridge]::Restore($vpkPath)
        }
        [StarlightSbBridge]::DisposeDb()
        $out = @{
            ok = $true
            workshop_id = $WorkshopId
            display_name = $dispName
            vpk_path = $vpkPath
            had_backup = $hasBk
            restored = $restored
        }
        Write-Output ("RESULT_JSON:" + ($out | ConvertTo-Json -Compress))
        exit 0
    }

    if ($Action -eq 'install') {
        if (-not $ModPathsJson -or -not (Test-Path -LiteralPath $ModPathsJson)) {
            throw "未提供有效的 ModPathsJson 文件"
        }
        $rawJson = Get-Content -LiteralPath $ModPathsJson -Raw -Encoding UTF8
        $parsed = ConvertFrom-Json -InputObject $rawJson
        $modPaths = @()
        if ($parsed -is [System.Array]) {
            $modPaths = @($parsed | ForEach-Object { [string]$_ })
        } elseif ($parsed) {
            $modPaths = @([string]$parsed)
        }
        if ($modPaths.Count -eq 0) {
            throw "ModPaths 列表为空"
        }
        foreach ($mp in $modPaths) {
            if (-not (Test-Path -LiteralPath $mp)) {
                throw "找不到 Mod 文件: $mp"
            }
        }
        $err = [StarlightSbBridge]::Install($AppId, $vf, [string[]]$modPaths, $false, [bool]$Merge)
        if ($err -ne 'OK') {
            throw "SourceBox 缝合失败: $err"
        }
        $hasBk = [StarlightSbBridge]::IsBackup($vpkPath)
        $fi = Get-Item -LiteralPath $vpkPath -ErrorAction SilentlyContinue
        $out = @{
            ok = $true
            workshop_id = $WorkshopId
            display_name = $dispName
            vpk_path = $vpkPath
            mod_count = $modPaths.Count
            has_backup = $hasBk
            mtime = if ($fi) { [int64]([DateTimeOffset]$fi.LastWriteTimeUtc).ToUnixTimeSeconds() } else { 0 }
            size = if ($fi) { [int64]$fi.Length } else { 0 }
        }
        Write-Output ("RESULT_JSON:" + ($out | ConvertTo-Json -Compress))
        exit 0
    }
} catch {
    [StarlightSbBridge]::DisposeDb()
    $out = @{ ok = $false; error = $_.Exception.Message }
    Write-Output ("RESULT_JSON:" + ($out | ConvertTo-Json -Compress))
    exit 1
}
