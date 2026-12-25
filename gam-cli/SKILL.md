---
name: gam-cli
description: 使用 gam-agent CLI 操作 gam。用于填入图片或视频提示词与参考图、打开页面、查询任务和素材、执行本地处理、调色与裁剪，以及按授权提交 AI 生成任务。
---

# gam CLI

直接使用 `gam-agent` 完成用户要求的gam操作，无须先调用 `gam-guide` 或 `gam-workflow`。用户要求“填入提示词框”时，优先通过 CLI 更新草稿；只要求写提示词时，保持为文本输出。

向用户说明界面选项、草稿状态或操作结果时，务必使用界面当前语言的显示名称；先查阅 [字段与界面名称映射](references/ui-field-names.md)。

使用 `project create` 时，新角色名和新动画名默认使用英文。同一角色的多个动作复用同一角色名，保留已有名称和用户明确指定的名称。例如“给 Yun 做行走”使用 `--role Yun --action Walk`。后续操作沿用回执中的实际项目 ID。

查看 BiRefNet 与 CUDA 用 `gam-agent model status`。制作流程写图片提示词前用 [`gam-agent model status --load-local`](references/cli.md#检查抠图环境) 加载已有权重。通过 CLI [抽帧](references/cli.md#三步参数与任务)时，最早可选源视频索引 5（第 6 帧）。

## 执行与验证

1. 先按 [固定 CLI 入口](references/cli.md#固定-cli-入口) 查找用户数据目录下的启动入口：macOS 为 `~/.gam/gam-agent`，Windows 为 `%USERPROFILE%\.gam\gam-agent.cmd`；明确设置 `GAM_DATA_ROOT` 时先查该目录。直接使用入口的绝对路径执行 `doctor` 和目标子命令的 `--help`，无需先检查 PATH。固定入口缺失或失效时再查已知安装目录，具体回退见参考文档。源码开发环境使用仓库内的 Python：Windows 为 `.venv/Scripts/python.exe -m src.cli.agent`，macOS 为 `.venv/bin/python -m src.cli.agent`。按当前运行环境选择入口，沿用明确的 `GAM_DATA_ROOT`、`GAM_DATA_MODE` 和 `GAM_CONFIG`，核对 CLI 与应用的数据及项目根一致。
2. 先[按任务检查能力](references/cli.md#按任务检查能力)，只暂停受影响的步骤。执行前阅读 [references/cli.md](references/cli.md) 中对应操作的说明。界面导航、草稿和直接生成需要运行中的应用；连接或项目根不匹配时先诊断，再执行目标操作。
3. 普通图片或视频草稿直接用 `draft patch --kind image|video` 写入本次明确的字段，按[草稿与历史复用](references/cli.md#草稿与历史复用)使用独立参数或旧版 JSON 补丁，并以回执核对写入结果。只有内容依赖旧值时才预读，只有已应用但回执缺少核对字段时才补读。临时提示词或 JSON 文件用完后清理。
4. 对其他操作检查实际回执。异步处理跟踪 `task_id` 到终态；超时或无回执时用原 `request_id` 查询，再决定下一步。请求、持久化、界面同步与素材质量分别报告，画面质量需要查看真实媒体。

视频草稿和生成请求的 `duration` 只能配置为 4、5、6 秒。用户要求填入视频提示词草稿时，若该提示词附有具体建议时长，可同时将建议写入 `duration`，仅将提示词正文写入 `prompt`；用户明确指定的时长优先。没有建议或明确指定时保持已有合法时长，需要设置且缺少可用值时采用 4 秒。已有草稿或历史任务使用其他时长时，改到最近的 4、5 或 6 秒并说明，然后继续；智能时长不能保证 4～6 秒，因此不使用。

生成图片时，未指定的模型、分辨率和宽高比分别采用 Seedream 5.5、2K、16:9。自定义 Key 用 `seedream-5.5`，ForFuner AI 用当前平台清单中对应的模型 ID。仅修改已有草稿时保留用户未要求修改的字段。

`gam-guide` 和 `gam-workflow` 填写生成草稿时，显式写入本次模型和规格，视频同时写入 `--duration` 与 `--generate-audio`。不省略音频开关，避免沿用草稿里的关闭状态。未指定时长时 `--duration` 为 4。

只要求填写草稿时，完成后让用户在 gam 中检查和发送。`gam-guide` 的每一次图片或视频提交都要单独确认报价和剩余积分，同一次对话里的上一次确认不覆盖下一次；提交开关没开时，这次停顿改为请用户发送这一次。[gam-workflow](../gam-workflow/references/unattended.md) 在用户确认本轮清单后，用额度检查脚本提交清单内的图片和视频生成任务，仍逐次查询应用开关。填写草稿本身不代表提交授权。应用里的提交开关只能由用户打开。

## 生成前的账号与 Key 配置

用户询问 ForFuner AI 登录、积分购买、自定义 Key 配置，或生成因鉴权／余额／模型权限受阻时，阅读 [AI 生成方式与配置](../gam-guide/references/ai-generation-setup.md)。新用户优先推荐登录 ForFuner AI；自定义 Key 按参考指导用户在火山引擎完成充值门槛、模型开通和本机配置。沿用用户已选方式，不把草稿补丁当作切换生成方式的接口。登录、验证码、付款和密钥输入由用户在对应界面完成；CLI 仅执行当前 help 支持且已授权的操作。

## 按需衔接

- 需要逐步制作引导，或查询 gam 功能、参数或配置时，使用 `gam-guide`。
- 需要写图像或动作提示词：使用 `gam-pic-prompt` 或 `gam-video-prompt`，已有提示词直接使用。
- 需要 Agent 从已有素材继续执行并交付作品时，使用 `gam-workflow`。
- 需要云端 AI 抠图、拆层或复位时，按 [gam-layer-decomposition](../gam-layer-decomposition/SKILL.md) 和[图层拆分与复位](references/cli.md#图层拆分与复位)执行。新拆层需明确授权渠道、原帧和费用。
- 需要统一同一角色多个动作的颜色时，按 [gam-color-calibration](../gam-color-calibration/SKILL.md) 选参考帧并用 [裁剪调色](references/cli.md#裁剪调色) 预览、导出。
- 需要将裁剪结果导入 Godot：使用 `gam-export`。
