---
name: gam-install
description: Download, install, check or upgrade the Game Assets Maker (GAM) desktop client from official GitHub Releases on Windows x64 and Apple Silicon macOS. 用于下载、安装、检查版本或升级 GAM，验证随包 gam-agent，检测 Windows 显卡与驱动并准备 GAM 专用 BiRefNet Lite 和 CUDA 加速组件。更新 Skills 时不使用。
---

# GAM 客户端安装与升级

使用下列系统入口，按用户意图一次执行相应命令。将脚本路径替换为本 Skill 目录下的绝对路径并保留引号。示例为安装并启动最新版。

macOS Apple Silicon

```bash
/bin/bash "/path/to/gam-install/scripts/install.sh" install --launch
```

Windows x64

```powershell
powershell.exe -NoProfile -NonInteractive -File "C:\path to\gam-install\scripts\install.ps1" install --launch
```

| 用户意图 | 替换示例中的 `install --launch` |
| --- | --- |
| 是否已安装、本地版本 | `status` |
| 检查更新 | `check` |
| 只下载安装包 | 在用户指定的保存目录执行 `download` |
| 安装客户端 | `install --launch` |
| 升级已安装客户端 | `update --launch` |
| 验证已安装的 CLI、刷新入口 | `verify`，需同时打开客户端时加 `--launch` |
| 为已安装的 Windows GAM 准备 CUDA | GAM 已运行时用 `cuda`，尚未启动时用 `cuda --launch` |

## Windows 显卡与 CUDA

- Windows 的 `install --launch` 和 `update --launch` 在客户端启动后自动检查环境，同版本也会检查。执行前说明兼容设备首次还会下载约 115 MB 模型和 1.3 GB 加速组件，解包需要额外空间。用户只要客户端或不希望下载模型时加 `--no-cuda`。省略 `--launch` 安装或升级时跳过准备。macOS 无需 CUDA。
- 用户已说明在中国大陆时加 `--source huawei`，在其他地区时加 `--source pypi`，指定下载源时以用户选择为准。未说明则省略，脚本读取 Windows 系统地区（Get-WinHomeLocation），中国大陆优先华为云 PyPI 镜像，其他或未知地区使用官方 PyPI。模型权重分别取自魔搭和 Hugging Face。自动选源时，国内源下载失败会针对该阶段用官方源重试一次。手动指定后不自动切源。
- 只查环境时用 [gam-cli](../gam-cli/SKILL.md) 的 `gam-agent model status`。脚本通过同一命令检查运行中 GAM 的显卡、驱动、权重和加速状态。只有 `device.state=compatible` 时才按需执行 `model prepare --source`，先加载 BiRefNet Lite FP16，再准备并验证 CUDA。组件由 GAM 管理，不安装系统级 CUDA、驱动、Python 或 pip。
- 分开报告客户端结果和 `cuda` 回执。只有 `cuda.ready=true` 才说明加速已就绪。`skipped` 时看 `cuda.device.state`，`driver` 说明需要用户检查 NVIDIA 驱动，`unknown` 表示无法确认，`no_nvidia` 或 `unsupported` 时可用 CPU。旧版 CLI 不支持时报告 `unavailable`，可在「02 抠图」手动准备。
- 安装和升级保留暂停状态，用户要求续传时单独执行 `cuda`。准备失败或等待超过 30 分钟时先查状态，避免重复下载。准备失败不影响安装结果，单独执行 `cuda` 时未就绪返回非零退出码。

## 安装与验证

- 入口先检测 PATH 中的 Node.js 18+ 和内置 fetch。没有兼容版本时自动下载 Node.js 官方 v24.24.0 便携版，按内置 SHA-256 校验后仅供本次命令使用。包括 status 在内的命令此时都需要联网。用户要求完全离线时先确认本地有兼容 Node。
- 命令成功或失败都会清理专用临时目录。清理报错时报告残留路径。不要全局安装或升级 Node，不修改 PATH、npm、版本管理器或用户配置。用户已有的安装包和 Node 环境保持原样。
- 使用用户的对话语言。系统阻止脚本运行时说明原因，不修改系统执行策略。可用已有兼容 Node 的绝对路径执行同目录 `install.mjs` 和相同参数。
- 安装或升级须有用户授权。“帮我安装 GAM”已授权安装最新版。只问版本、下载或制作素材时，不能据此安装或升级。安装 Skills 本身不会安装客户端。
- 默认取最新正式版。指定版本时给 check、download、install 或 update 加 `--version 1.0.5` 等精确版本。install 可以将旧版升至目标版本，update 要求已有安装。相同版本不重装，禁止降级。用户不想启动时省略 `--launch`。
- 自动识别 Windows 当前用户的 Inno Setup 安装位置，macOS 检查 /Applications 和 ~/Applications。其他位置或多份副本先核对路径，不要覆盖未知目录。保持用户的 GAM_DATA_ROOT 等设置，不移动或清理项目、配置及模型。
- 脚本从[官方发布页](https://github.com/hyhy111/game-assets-maker/releases/latest)下载对应平台的安装包，自动重试、校验大小和 SHA-256，并清理失败的下载。`download` 返回安装包路径。失败时报告脚本错误，校验未通过不得运行安装包。
- 遇到正在运行的 GAM，请用户保存并退出后继续，勿强制结束进程。安装锁冲突时先确认是否仍在安装，勿直接删除。Windows 缺 WebView2 时安装器需要联网。遇到系统权限或安全提示由用户处理，勿关闭防护或移除隔离属性。
- macOS 首次打开可能需要在“系统设置 → 隐私与安全性”中批准。若返回 verificationPending 或验证受阻，说明已安装但验证尚未完成。等用户确认应用已成功打开后再执行 verify，勿连续重试或反复安装。macOS 替换失败自动尝试恢复旧版。若安装后验证或启动失败，报告返回的 backup 旧版路径并保留备份。
- 根据退出码和 JSON 报告版本、安装位置和验证结果。cliVerified 证明随包 CLI 返回预期版本，launchRequested 只表示已请求启动。若需操作客户端，用 gam-cli 检查连接。安装和验证不会提交 AI 任务。

## 新装后的可选设置

首次安装成功（`action=installed`）后，在结果中附上一次提示。macOS 若返回 `verificationPending`，等本次安装的 `verify` 成功后再提示。升级、同版本检查或单独验证时跳过。

> 如果希望 Agent 帮你提交 AI 图片或视频生成任务，请在 GAM 的「设置 → 应用设置」中打开「允许 CLI 提交 AI 生成任务」，阅读费用提示后点击「确认」。开关默认关闭。只做本地处理、准备草稿或自己发送时可以跳过。
