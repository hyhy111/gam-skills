<div align="center">

# Game Assets Maker Skills

**让 Agent 带你制作游戏动画素材。**

**From idea to Godot, with your agent.**

[![Skills](https://img.shields.io/badge/Agent_Skills-9-ffbf5e)](#九个-skills怎么选) [![License: MIT](https://img.shields.io/github/license/hyhy111/gam-skills)](LICENSE) [![Godot](https://img.shields.io/badge/Godot-4-478cbf)](gam-export/SKILL.md)

[下载 GAM / Get GAM](https://github.com/hyhy111/game-assets-maker/releases/latest) · [客户端 / Desktop app](https://github.com/hyhy111/game-assets-maker) · [反馈 / Issues](https://github.com/hyhy111/gam-skills/issues)

[中文](#中文) · [English](#english)

</div>

![GAM Skills：七个技能与同步播放的绿底、透明动画帧 / Seven skills with synchronized source and transparent animation frames](.github/media/skills-demo.gif)

*真实素材处理前后对比，10 FPS 同步循环。 / Actual source and processed frames, looping in sync at 10 FPS.*

## 中文

九个可组合的 Agent Skills，覆盖**角色提示词 → 动作提示词 → GAM 客户端处理 → Godot 4 导入**。可以从创意开始，也可以直接接着已有角色图、视频或 PNG 帧序列继续制作。

Skills 提供指导、客户端操作与导出脚本；抽帧、去背景、对齐和裁剪由 [GAM 桌面应用](https://github.com/hyhy111/game-assets-maker) 完成。**本地处理无需登录或积分，在线 AI 生成按所选服务计费。**

[安装](#一分钟安装) · [选择 Skill](#九个-skills怎么选) · [对话示例](#直接复制开工) · [使用前提](#使用前提与常见问题) · [维护](#开发与维护--development-and-maintenance)

### 一分钟安装

使用下列 `npx` 命令添加 Skills 需要 **Node.js/npm**。如果没有 Node.js，也可直接将完整的 [`gam-install`](gam-install/) 目录复制到 Agent 的 Skills 目录。安装客户端时会按需使用临时 Node.js，成功或失败后自动清理。

```bash
# Codex
npx skills add hyhy111/gam-skills -g -a codex --skill "*"

# Claude Code
npx skills add hyhy111/gam-skills -g -a claude-code --skill "*"

# 自动检测并选择其他 Agent
npx skills add hyhy111/gam-skills -g --skill "*"
```

Cursor、OpenCode、Gemini CLI、GitHub Copilot、Cline 等 Agent 的安装选项见 [Skills CLI 支持列表](https://github.com/vercel-labs/skills#supported-agents)。只写提示词可以直接开始；需要操作客户端时，可直接说“用 gam-install 帮我安装 GAM”或[手动下载](https://github.com/hyhy111/game-assets-maker/releases/latest)。安装 Skills 不会自动安装客户端。

### 九个 Skills，怎么选

| 你想做什么 | 使用哪个 Skill | 会得到什么 |
| --- | --- | --- |
| 下载、安装或升级 GAM 客户端 | [`gam-install`](gam-install/SKILL.md) | 支持 Windows x64 和 Apple Silicon Mac。校验安装包和随包 CLI，在兼容的 Windows 设备上准备 GAM 的 CUDA 组件。 |
| 把角色想法写清楚 | [`gam-pic-prompt`](gam-pic-prompt/SKILL.md) | 明确主体、视角、画风与抠图底色的图片提示词。 |
| 让角色待机、行走、攻击 | [`gam-video-prompt`](gam-video-prompt/SKILL.md) | 继承角色首帧、描述动作与终态的视频提示词。 |
| 让 Agent 做出角色或动画 | [`gam-workflow`](gam-workflow/SKILL.md) | 无人值守做到透明序列帧，完成后再询问是否导出 Godot。 |
| 统一角色所有动作的颜色 | [`gam-color-calibration`](gam-color-calibration/SKILL.md) | 通过 gam-cli 调用 GAM，按单张参考帧预览、调色和裁剪导出。 |
| 拆分图层并校准原画布位置 | [`gam-layer-decomposition`](gam-layer-decomposition/SKILL.md) | 在 GAM 中用 ForFuner AI 拆层，或通过 `gam-agent` 使用自定义 Key。客户端本地校准位置和缩放。 |
| 想一步一步做或查询参数 | [`gam-guide`](gam-guide/SKILL.md) | 带着做到透明序列帧；参数、账号和故障按需解释。 |
| 让 Agent 操作 GAM | [`gam-cli`](gam-cli/SKILL.md) | 填写草稿、打开页面、查询任务、执行本地处理与裁剪。 |
| 把最终素材放进 Godot | [`gam-export`](gam-export/SKILL.md) | PNG、逐帧偏移和音效对应的 Godot 4 资源与预览场景。 |

两个入口沿用[共同制作规则](gam-workflow/references/production-rules.md)。`gam-workflow` 按本轮预算自动验收，`gam-guide` 逐次确认付费生成并展示各阶段结果，用户可以调整选帧。默认交付步骤 03 的透明帧，按需裁剪或导出 Godot。

制作流程在写图片提示词前用 `gam-agent model status --load-local` 检查 BiRefNet 和 Windows CUDA。如果没有指定背景色，所用的 BiRefNet 已就绪时默认用白底，其他情况默认用绿幕。若角色需要使用与默认底色相同或相近的色系，Agent 会保留角色配色，自动改用洋红色背景。

CLI 从源视频抽帧时跳过前 5 帧，最早可选第 6 帧（索引 5）。桌面端手动选帧仍可从第 1 帧开始。

### 直接复制开工

**只有角色想法：**

> 用 gam-workflow，帮我做一个横版游戏用的像素风蘑菇剑士。

**已有角色图：**

> 用 gam-video-prompt，根据这张角色图写一个原地行走的循环动作提示词。保持角色朝向、装备和画风。

**已有视频：**

> 用 gam-workflow，把这段视频做成裁好的透明 PNG 动画帧。

**准备 Godot 导入：**

> 用 gam-export，把我提供的裁剪结果目录导入指定的 Godot 4 项目。保留逐帧偏移和已有音效时间线，生成预览场景。

实际使用时提供对应的图片、视频、素材目录或 Godot 项目路径。需要填写客户端草稿时可以继续说“把提示词和参考图填入 GAM 草稿，我检查后手动发送”。

### 从素材到 Godot

| 起点 | 接下来的路径 |
| --- | --- |
| 只有创意 | `gam-workflow` 先制作角色图，有指定动作时继续制作动作。 |
| 已有视频 / GAM 项目 | `gam-workflow` + `gam-cli` → 抽帧、去背景、后处理 → 按需裁剪。 |
| 已有 PNG 帧序列 | `gam-export` → Godot 4 动画配置与预览场景。 |

裁剪结果中的 `_animation.json` 记录每个动作的播放 FPS，无音效时也应保留。其他文件可包含 PNG、`_frame_data.json` 和 `_audio_timeline.json`。导入时保留偏移与音频文件，避免逐帧紧致裁剪后出现抖动或丢失音效。普通统一画布 PNG 序列也可导入；缺少 FPS 信息时先确定播放速度。

Godot 输出包括 `Resources/Animations/<prefix>/` 下的动画配置、`Scenes/Animator/<prefix>.tscn` 预览场景，以及配套播放脚本。详见 [`gam-export`](gam-export/SKILL.md)。

### 使用前提与常见问题

| 场景 | 需要准备什么 |
| --- | --- |
| 提示词与操作指导 | 安装 Skills 的 Agent；只写提示词不要求启动 GAM。 |
| 客户端操作与本地处理 | 安装并打开 GAM，允许 Agent 访问本地文件和执行命令；首次去背景按应用提示下载模型。 |
| Godot 4 导入 | Python **3.10+**、素材目录与 Godot 4 项目。导出脚本只依赖 Python 标准库，Agent 可先检查环境。 |
| 角色颜色统一 | 支持 `batch-trim --list-references` 的 GAM、gam-cli 和已有可见透明帧的 GAM 项目。 |
| 在线 AI 生成 | 在 GAM 配置 ForFuner AI 账号或自定义 Key；填写草稿与提交生成分开，生成前检查当前费用。 |

- **本地素材**建议使用与主体配色区分明显的纯色背景。去背后检查轮廓，留意与背景颜色相近的细节是否完整。
- **CLI 入口**：安装版 GAM 启动后注册 macOS 的 `~/.gam/gam-agent`，或 Windows 的 `%USERPROFILE%\.gam\gam-agent.cmd`。设置 `GAM_DATA_ROOT` 时使用该目录；Agent 应核对 CLI 与应用的数据目录一致。
- **付费生成**：准备提示词或填写草稿不会自动创建生成任务。直接提交需遵循客户端开关和当前对话授权；查询任务、本地处理与 Godot 导出不依赖这个生成开关。
- **遇到问题**：客户端安装与处理问题见 [GAM 使用说明](https://github.com/hyhy111/game-assets-maker#使用说明)；Skill 指导、CLI 衔接和导出脚本问题请提交 [Issue](https://github.com/hyhy111/gam-skills/issues)，附 Skill 名、Agent、应用版本、系统与脱敏错误信息。

## English

Nine composable agent skills for **character prompts → motion prompts → GAM desktop processing → Godot 4 import**. Start from an idea, a character image, a video, or an existing PNG animation sequence.

Skills provide guidance, client operations, and an export script. The [GAM desktop app](https://github.com/hyhy111/game-assets-maker) performs frame extraction, background removal, alignment, and trimming. **Local processing requires no login or credits; online AI generation is billed by the selected service.**

### Install

The `npx` commands below require **Node.js/npm**. Without Node.js, you can also copy the complete [`gam-install`](gam-install/) folder into your agent’s skills directory. The client installer downloads a temporary Node.js runtime when needed and cleans it up on success or failure.

```bash
# Codex
npx skills add hyhy111/gam-skills -g -a codex --skill "*"

# Claude Code
npx skills add hyhy111/gam-skills -g -a claude-code --skill "*"

# Detect and choose another agent
npx skills add hyhy111/gam-skills -g --skill "*"
```

See the [Skills CLI supported agents](https://github.com/vercel-labs/skills#supported-agents) for Cursor, OpenCode, Gemini CLI, GitHub Copilot, Cline, and others. Ask “Use gam-install to install GAM” or [download GAM manually](https://github.com/hyhy111/game-assets-maker/releases/latest). Adding skills alone leaves your desktop apps unchanged.

### Choose a skill

| Skill | Use it for |
| --- | --- |
| [`gam-install`](gam-install/SKILL.md) | Install or upgrade GAM on Windows x64 or Apple Silicon macOS. Verifies the installer and bundled CLI and prepares GAM’s CUDA runtime on compatible Windows devices. |
| [`gam-pic-prompt`](gam-pic-prompt/SKILL.md) | Character image prompts with a clear viewpoint, style, and a solid background chosen for matting. |
| [`gam-video-prompt`](gam-video-prompt/SKILL.md) | Idle, walk, attack, and other motion prompts based on a character frame. |
| [`gam-workflow`](gam-workflow/SKILL.md) | Make transparent frame sequences in one unattended run, then ask whether to export to Godot. |
| [`gam-color-calibration`](gam-color-calibration/SKILL.md) | Use gam-cli to preview, match colors to a single reference and export cropped frames in GAM. |
| [`gam-layer-decomposition`](gam-layer-decomposition/SKILL.md) | Split layers with ForFuner AI in GAM or with a custom API key via `gam-agent`. GAM corrects position and scale locally. |
| [`gam-guide`](gam-guide/SKILL.md) | Make transparent frame sequences step by step. Parameter, account, and troubleshooting details stay on demand. |
| [`gam-cli`](gam-cli/SKILL.md) | Draft editing, navigation, task queries, local processing, and trimming. |
| [`gam-export`](gam-export/SKILL.md) | Importing PNG frames, trim offsets, and audio into Godot 4 resources and a preview scene. |

Both modes follow the same [production rules](gam-workflow/references/production-rules.md). `gam-workflow` reviews results within the approved budget. `gam-guide` requests approval for each generation and shows the selected frames for review. Both deliver transparent frames after step 03, with trimming and Godot export on request.

Before writing image prompts, both modes use `gam-agent model status --load-local` to check BiRefNet and, on Windows, CUDA. Unless you specify a background, the default is white when using a ready BiRefNet model and bright green otherwise. If the character colors you request or want to keep are close to the default background, the agent preserves those colors and switches the background to magenta.

CLI extraction skips the first five source frames. The earliest selectable frame is frame 6 (index 5). Manual selection in the desktop editor still starts at frame 1.

### Try it

> Use gam-workflow to make a pixel-art mushroom swordsman for a side-scrolling game.

> Use gam-workflow to turn this video into trimmed, transparent PNG animation frames.

> Use gam-export to import my trimmed animation directory into my Godot 4 project. Preserve frame offsets and the existing audio timeline, and create a preview scene.

Provide the actual reference image, video, asset directory, or Godot project path. To prepare a generation draft, ask the agent to fill it in GAM, review it, and send it manually.

### Requirements and output

- **Prompts**: an agent with the skills installed; GAM does not need to be running just to write a prompt.
- **Client operations**: an installed, running GAM app and permission for local commands / file access. Download the background-removal model when the app prompts. For local footage, use a uniform solid background that contrasts with the subject.
- **Godot export**: Python **3.10+** using only its standard library, an asset directory, and a Godot 4 project. The agent can check the Python environment first. Plain PNG sequences work too; retain `_animation.json` for the frame rate of each action, along with `_frame_data.json`, `_audio_timeline.json`, and audio files when present.
- **Role color calibration**: GAM with `batch-trim --list-references`, gam-cli, and GAM projects with visible transparent frames.
- **AI generation**: use the account or custom key configured in GAM. Preparing a draft does not submit a generation task; direct submission follows the app switch and conversation authorization.

Stable CLI entries are `~/.gam/gam-agent` on macOS and `%USERPROFILE%\.gam\gam-agent.cmd` on Windows after launching the installed app. `GAM_DATA_ROOT` overrides the directory. Keep the client and CLI data roots consistent.

Godot output includes animation configs in `Resources/Animations/<prefix>/`, a `Scenes/Animator/<prefix>.tscn` preview scene, and playback support scripts. See [`gam-export`](gam-export/SKILL.md) for details.

For app installation and processing, see the [GAM guide](https://github.com/hyhy111/game-assets-maker#usage). For skill or exporter issues, [open an issue](https://github.com/hyhy111/gam-skills/issues) with your skill, agent, app version, OS, and redacted error details.

## 开发与维护 / Development and maintenance

本仓库独立维护，也作为客户端的 `.agents/skills` 子模块使用。目录中直接包含九个 `gam-*` Skill，其脚本、参考资料与 Godot 资源随 Skill 一起分发。

This repository is maintained independently and checked out at the client's `.agents/skills` submodule path. Supporting scripts, references, and Godot assets ship with their skills.

```bash
# Clone the client with Skills / 克隆客户端并获取 Skills
git clone --recurse-submodules https://github.com/hyhy111/game-assets-maker.git

# Initialize the recorded revision / 初始化主仓库记录的版本
git submodule update --init -- .agents/skills

# Validate changes to Godot export / 修改导出行为后的检查
python3 gam-export/tests/test_generate.py
```

最后一条命令从 Skills 仓库根目录运行。修改前阅读 [AGENTS.md](AGENTS.md) 及相关 Skill。先在子仓库验证、提交并推送所需内容，再回到客户端更新子模块指针；两个仓库分别提交。已有改动需保留，其他本地 Skills 保持忽略，不使用 `git add .` 混入无关文件。

Run the export check from the Skills repository root. Read [AGENTS.md](AGENTS.md) and the relevant skill before editing. Validate, commit, and push Skills separately before updating the client's submodule pointer. Preserve pending changes and keep unrelated local skills ignored; stage explicit paths.

---

[MIT](LICENSE) © ForFuner
