# Starlight-FPS-Hub · 星光 FPS 工具箱

轻量级、本地优先的 Windows FPS 竞技游戏辅助配置与社区服工具台（Python 3.10+ 零第三方核心依赖，内置 Web UI），面向 **CS2（社区服 / ZE）** 与 **Apex Legends** 日常配置管理、分辨率联动、安全备份与自动化工作流。

A lightweight, local-first Windows configuration & utility hub for **CS2 (community servers / ZE)** and **Apex Legends** built on Python 3.10+ standard library with a local Web UI (`http://127.0.0.1:18766/`).

---

## 核心特性 / Features

- **CS2 配置与社区服工作台 (`hub/cs2.py`, `hub/cs2_settings.py`)**
  - `autoexec.cfg` 与 Steam 云端键位/画面配置双向同步，含写前事务备份、删键显式保护与轴绑定安全拦截。
  - CS2 准星代码编解码、实时五滑块调节与双格式导出。
  - 社区服 Mod 库管理与下载目录自动监控入库：默认启用同名保护（目录 / `.vpk` / `.vpkmod` / 压缩包解压目录均不静默覆盖原模组），内置压缩包路径穿越拦截与一键切回纯净模式。
  - 可选对接 EXG 社区服列表查询、快捷连接与 Game State Integration (GSI) 游戏状态检测。
- **Apex Legends 参数管理与分辨率联动 (`hub/apex.py`, `hub/display_res.py`, `hub/apex_recoil.py`)**
  - `videoconfig.txt` 与 `settings.cfg` 全参数读写：均具备 `expected_sha256` 基线漂移拦截、写前备份 SHA-256 校验、原子替换落盘、写后回读 SHA-256 校验、只读锁生效复验与异常自动恢复原只读态。
  - 启动游戏自动切换自定义拉伸分辨率，退出后自动恢复桌面原生分辨率。
  - 可选桌面纯视觉弹道参考浮层（`tools/apex_recoil_overlay.py`）：仅作为屏幕顶层点击穿透视觉参考，零内存读取、零 DLL 注入、零鼠标输入模拟。
- **重装应急备份与纯净开源打包 (`hub/reinstall.py`, `hub/public_pack.py`)**
  - 游戏配置快照打包与校验还原。
  - 内置显式白名单纯净导出器，导出前自动剔除本机运行态配置、缓存、日志与隐私数据，并强制执行源码语法校验。

---

## 快速开始 / Quick Start

### 运行环境
- Windows 10 / 11（x64）
- Python 3.10+（推荐 Python 3.12）
- 浏览器（推荐 Microsoft Edge 或 Chrome；`--launch-app` 模式会自动以独立应用窗口打开）

### 启动方式

```powershell
# 1. 进入项目根目录，可选按需复制纯净配置模板
Copy-Item hub_config.example.json hub_config.json

# 2. 以应用窗口模式启动（监听仅限本机 127.0.0.1:18766）
python server.py --launch-app

# 3. 或仅启动本地服务后手动浏览器访问 http://127.0.0.1:18766/
python server.py

# 4. 只读体检模式（禁止一切写入路由）
python server.py --readonly
```

### 可选外部工具说明
本仓库**不随包分发**任何第三方闭源或外部工具。如需使用对应扩展功能，请自行从官方渠道获取并放置到 `tools/` 对应路径，或在界面设置中配置本地路径：
- `tools/EXG/`（EXG 社区服小助手数据目录）
- `tools/asterlink.exe`（网盘派发辅助）
- `tools/7za.exe`（`.7z` / `.rar` 模组解包；未配置时原生支持 `.zip` / `.vpk` / `.vpkmod`）
- `tools/SourceBox/`（`.vpkmod` 社区服资源桥接工具）

---

## 离线测试与验证 / Offline Tests

本工程全部核心逻辑均支持在完全隔离的临时目录中离线回归（不修改真实游戏目录或系统注册表）：

```powershell
python -m unittest discover -s tests -v
```

当前包含 **47 项**自动化单元测试，覆盖 HTTP 契约、只读模式路由门禁、CS2 云存档与删键保护、同名模组入库与路径穿越拦截、Apex `videoconfig.txt` / `settings.cfg` 原子写后校验与只读恢复、以及白名单开源打包验真。

---

## 目录结构 / Repository Layout

- `server.py` / `hub_services.py`：本地 HTTP 服务入口、后台监控与任务调度
- `hub/`：CS2、Apex、分辨率联动、社区服、重装备份与纯净打包模块
- `ui/`：前端静态界面与资源
- `tools/`：可选独立辅助脚本（Apex 视觉参考浮层、CS2 HUD 辅助、WinRT OCR 与 VPK 桥接脚本）
- `tests/`：离线隔离单元测试套件
- `hub_config.example.json`：纯净默认配置模板
- `免费鸡蛋Mod清单.md`：仅保留公开视频页面引用的社区 Mod 索引

---

## 免责声明与合规边界 / Disclaimer & Compliance Notice

1. **非官方独立工具**：本项目为个人开源社区工具，与 Valve Corporation（CS2 / Steam）、Electronic Arts / Respawn Entertainment（Apex Legends）、Bilibili 或任何第三方游戏及硬件厂商均无隶属、授权或背书关系。
2. **反作弊与社区服边界**：
   - CS2 Mod 挂载与 `gameinfo.gi` 修改**仅供离线或允许自定义资源的社区服（如 ZE）使用**；进入 Valve 官方匹配、优先模式或第三方竞技平台前，请务必切回「纯净模式」并核验游戏文件完整性。
   - Apex 视觉参考浮层（`tools/apex_recoil_overlay.py`）仅做纯画面参考显示，不读取游戏内存、不注入进程、不模拟任何键鼠输入；但各游戏服务条款与反作弊系统（VAC / Easy Anti-Cheat 等）对外部覆盖层与配置工具的策略可能随时调整，**请在使用前自行核实合规性并独立承担一切风险**。
3. **素材与第三方链接**：仓库内索引清单仅引用公开网页链接，不包含任何私密网盘提取码或受版权保护的游戏资产；二次分发前请自行核对所有静态图标、素材与代码的授权许可。
4. **非商用许可与无担保条款**：本软件依据 [非商用与实质二次开发许可协议](LICENSE)（可自用、可改 UI 与底层逻辑，严禁商用及原样搬运换皮）按「现状」（AS IS）提供，不附带任何明示或默示担保。修改游戏配置文件、分辨率或模组前请保留备份，因使用本工具导致的配置异常、游戏异常或账号风险均由使用者自行承担。

<!-- LEGAL-NOTICE:START -->
## 补充合规与外链中立声明 / Additional Compliance Notice
- **纯视觉与配置边界**：仅提供本地公开配置编辑与纯视觉层叠加，零内存读写、零进程注入；游戏条款与 EAC/VAC 反作弊风险由用户自担。
- **第三方 Mod 外链中立**：仅索引公开社区链接，不托管、不镜像、不打包任何第三方二进制文件，版权归原作者，下载前请自查来源与安全。
- **免费开源防骗**：本项目采用 MIT 协议在 GitHub 免费开源，二手平台付费链接均非官方渠道，作者不提供付费售后，谨防收费搬运与篡改。
- **权利人联系与完整条款**：原作者或权利人如有异议请提交 [GitHub Issue](https://github.com/qimosakuyu/Starlight-FPS-Hub/issues) 及时处理；完整条款见 [DISCLAIMER.md](https://github.com/qimosakuyu/qimosakuyu/blob/main/DISCLAIMER.md)。
<!-- LEGAL-NOTICE:END -->
