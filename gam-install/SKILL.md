---
name: gam-install
description: Download, install, check or upgrade the Game Assets Maker (GAM) desktop client from official GitHub Releases on Windows x64 and Apple Silicon macOS. 用于下载、安装、检查版本或升级 GAM 客户端，验证随包 gam-agent。更新 Skills、模型或 GPU 运行库时不使用。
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

- 入口先检测 PATH 中的 Node.js 18+ 和内置 fetch。没有兼容版本时自动下载 Node.js 官方 v24.24.0 便携版，按内置 SHA-256 校验后仅供本次命令使用。包括 status 在内的命令此时都需要联网。用户要求完全离线时先确认本地有兼容 Node。
- 命令成功或失败都会清理专用临时目录。清理报错时报告残留路径。不要全局安装或升级 Node，不修改 PATH、npm、版本管理器或用户配置。用户已有的安装包和 Node 环境保持原样。
- 使用用户的对话语言。系统阻止脚本运行时说明原因，不修改系统执行策略。可用已有兼容 Node 的绝对路径执行同目录 `install.mjs` 和相同参数。
- 安装或升级须有用户授权。“帮我安装 GAM”已授权安装最新版。只问版本、下载或制作素材时，不能据此安装或升级。安装 Skills 本身不会安装客户端。
- 默认取最新正式版。指定版本时给 check、download、install 或 update 加 `--version 1.0.5` 等精确版本。install 可以将旧版升至目标版本，update 要求已有安装。相同版本不重装，禁止降级。用户不想启动时省略 `--launch`。
- 自动识别 Windows 当前用户的 Inno Setup 安装位置，macOS 检查 /Applications 和 ~/Applications。其他位置或多份副本先核对路径，不要覆盖未知目录。保持用户的 GAM_DATA_ROOT 等设置，不移动或清理项目、配置及模型。
- 下载仅取 hyhy111/game-assets-maker 的对应平台附件，校验大小和 SHA-256。download 在当前目录下创建独立子目录并返回文件路径。校验失败不要运行安装包。网络失败时可提供[官方发布页](https://github.com/hyhy111/game-assets-maker/releases/latest)。
- 首段确认支持分段后，以每段 4 MiB、最多 8 路并发下载。网络中断、超时等临时错误只重试失败段，最多重试 5 次。若服务器直接返回整包，自动按单路下载。命令失败后清理残包，下一次运行会重新下载。
- 遇到正在运行的 GAM，请用户保存并退出后继续，勿强制结束进程。安装锁冲突时先确认是否仍在安装，勿直接删除。Windows 缺 WebView2 时安装器需要联网。遇到系统权限或安全提示由用户处理，勿关闭防护或移除隔离属性。
- macOS 首次打开可能需要在“系统设置 → 隐私与安全性”中批准。若返回 verificationPending 或验证受阻，说明已安装但验证尚未完成。等用户确认应用已成功打开后再执行 verify，勿连续重试或反复安装。macOS 替换失败自动尝试恢复旧版。若安装后验证或启动失败，报告返回的 backup 旧版路径并保留备份。
- 根据退出码和 JSON 报告版本、安装位置和验证结果。cliVerified 证明随包 CLI 返回预期版本，launchRequested 只表示已请求启动。若需操作客户端，用 gam-cli 检查连接。安装和验证不会提交 AI 任务。
