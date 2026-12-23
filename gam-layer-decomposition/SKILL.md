---
name: gam-layer-decomposition
description: 使用 GAM 拆分背景底图和透明前景，或将已有图层放回原始画布，逐帧对照原图校准位置与缩放。适用于角色拆层、拆图、前景复位和修正 AI 拆图偏移。支持 ForFuner AI 和自定义 Key。
---

# GAM 图层分离与位置校准

使用正在运行的 GAM 客户端和随附的 `gam-agent`。图层复位、位置与缩放校准、报告生成均由客户端完成，无需另装运行环境。

输入为单张原始 PNG 或逐帧 PNG 序列。每帧与同编号的原图配对，保留原有运动、帧序和时长，不把所有帧居中。已有拆层结果时直接执行本地复位。缺少坐标时先找原始响应，只有裁剪图时无法准确复位，不自动重新付费拆层。

## 选择拆层方式

新拆层会上传原图并产生费用。先确认渠道、内容、帧数和费用，取得用户授权。批量任务先验证代表帧，遵守已授权的范围和预算。统一使用 GAM 内置拆层提示词，固定输出底图和一个完整透明前景，不改写提示词或拆分部件。

- **ForFuner AI** 已支持拆层。登录后在 GAM「02 抠图 → 云端 AI 抠图」核对可见帧数和预计消耗。可用积分充足时优先使用平台积分，隐藏帧不提交。若按钮显示自定义 Key，需先确认用户授权该渠道。当前 `layer split` 不传平台来源、模型和尺寸，不能代替平台提交。
- **自定义 Key** 使用下方 `layer split` 命令，由客户端调用火山方舟 Seedream 5.5，按用户的方舟账户计费。不得擅自切换渠道、读取客户端密钥或用普通图生图替代。

## 核对 CLI 入口

macOS 默认使用 `~/.gam/gam-agent`，Windows PowerShell 使用 `& "$env:USERPROFILE\.gam\gam-agent.cmd"`。设置了 `GAM_DATA_ROOT` 时优先使用其下的入口；显式指定了 `GAM_AGENT` 时使用该入口。运行 `doctor` 和目标子命令的 `--help`，核对数据目录及命令支持情况。按 [CLI 能力检查](../gam-cli/references/cli.md#按任务检查能力) 分别核对 `restore` 或 `split`。缺少命令时保留原始结果，说明升级选项，不改用其他收费操作。下文将 `gam-agent` 替换为已核实的入口，文件和目录使用绝对路径，每帧使用独立的新输出目录。

## 自定义 Key 拆层

每次提交前执行 `gam-agent generation permission`，确认用户已在设置中开启「允许 CLI 提交 AI 生成任务」。开关不能替代用户授权。一次只提交一张。当前 CLI 要求传入 `--prompt`，原样使用下方内置提示词，只替换路径。

```sh
gam-agent layer split --image "frame.png" --out "split/frame" --prompt "只拆两层。角色、服饰、随身道具和动作拖影合为一个完整透明前景，保持原位置、姿态、颜色和轮廓。背景留在底图。"
```

核对回执 `ok=true`、`data.billing` 和 `data.summary`，确认输出目录包含 `summary.json` 及其中列出的两张 PNG。保留原图、对应目录及计费回执。遇到超时、异常或缺少产物时先核对用量和结果，不自动重发。

## 本地复位与校准

已有原始结果时直接运行，无需开启 CLI 生成权限，不产生 AI 费用。

```sh
gam-agent layer restore "frame.png" --layers "split/frame" --out "aligned/frame"
```

- `--layers` 指向含 `summary.json` 的单帧原始结果目录。按 `z_index` 识别底图 0 和前景 1，核对底图尺寸、前景的 `bounding_box` 和透明 PNG。旧结果如有 `request.json` 中的 `input_sha256`，客户端会校验原帧。输出目录必须不存在。
- 客户端先将边界框映射到原画布，再估计水平、垂直缩放和位移。匹配不足、位移超过 8 像素、缩放偏差超过 2.5% 或改善不可靠时保留边界框结果。仅需坐标或图层内容被重绘时加 `--box-only` 跳过特征校准。
- 核对回执 `ok=true`、`data.out_dir` 和 `data.report_path`。检查 `report.json` 的 `size` 与原帧一致，`layers` 中唯一前景层的 `z_index` 为 1、`status` 非空，且对应图层文件和 `foreground.png` 均存在。缺少报告或文件时不得标为完成。仅 `refined` 表示采用了特征校准结果。
- 对比原图与输出，检查轮廓、脚底、细线、半透明边缘、画布裁切及连续播放抖动。报告实际帧数、回退帧和输出路径。保留原项目和已有处理结果，只有用户明确要求时才写回。
