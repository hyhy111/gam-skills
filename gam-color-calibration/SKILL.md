---
name: gam-color-calibration
description: 通过 gam-cli 调用 GAM 的裁剪导出功能，用一张参考帧统一同一角色多个动作的颜色，检查调色前后对比，按需调整强度或保留某个动作的原色。
compatibility: macOS 或 Windows，需支持 batch-trim --list-references 的 GAM 与 gam-cli。使用 GAM 项目中步骤 02 或 03 的可见帧。
---

# GAM 角色调色

通过 [gam-cli](../gam-cli/SKILL.md) 执行[裁剪调色命令](../gam-cli/references/cli.md#裁剪调色)。由 GAM 在本地完成调色与裁剪，无需登录、积分或单独安装 Python 依赖。不要调用独立调色脚本。

## 确定动作与参考帧

1. 按 [CLI 能力检查](../gam-cli/references/cli.md#按任务检查能力) 核对 `calibrate`，使用固定入口运行 `doctor` 和 `batch-trim --help`，核对项目根与调色选项。旧版缺少选项时说明需要升级，保留原始结果。不要去掉调色参数重试。
2. 用 `roles` 和 `animations --role "Yun"` 查询实际项目 ID。沿用上游已确认的角色、动作、参考图和裁剪方式。只选择本次要交付的同一角色的动作。已有裁剪目录要先对应回原项目，避免重复裁剪已有结果。
3. 列出参考图，查看回执中的实际图片。以下示例的命令、项目 ID、文件名均需按当前环境和回执替换。

```sh
gam-agent batch-trim --projects "Yun/Idle" "Yun/Walk" --list-references
```

优先使用用户指定的参考图，其次使用已确认的视频生成首帧。用 `data.seeds[]` 的 `projectId` 和完整 `key` 传给 `--reference-seed`。相同首帧会合并。没有首帧时，从 `data.actions[].frames[]` 选一张主体完整、发色和服装正确的待机或其他可见帧，用所属动作的 `projectId` 和帧的 `key` 传给 `--reference-frame`。不透明参考图适合纯色背景，复杂背景可能干扰取色。

只使用清单返回的候选。若用户指定的参考图无法匹配，或只有外部 PNG 目录而无对应 GAM 项目，说明限制并请用户指定可用项目或候选，不擅自更换基准。

## 对比与导出

先对参与调色的动作分别抽取代表帧，使用同一张参考图预览。下例以 Idle 的一帧为基准，检查 Walk 的一帧。

```sh
gam-agent batch-trim --projects "Yun/Idle" "Yun/Walk" --reference-frame "Yun/Idle" "001.png" --strength 0.85 --preview "Yun/Walk" "003.png"
```

查看 `data.original` 和 `data.adjusted` 指向的临时 PNG，比较发色、肤色、服饰、装备和透明边缘。调色强度默认 1，0.85 对应 85%。若失真，降低强度或用 `--skip "Yun/Walk"` 保留该动作原色并一起导出，再检查预览。至少保留一个参与调色的动作。用户只要求预览时到此结束。

确认效果后去掉 `--preview`，保留同一组动作、参考、强度和跳过项。调色和裁剪一次完成，默认 `global` 统一尺寸，需要极致裁剪和逐帧偏移时用 `individual`。

```sh
gam-agent batch-trim --projects "Yun/Idle" "Yun/Walk" --reference-frame "Yun/Idle" "001.png" --strength 0.85 --mode global
```

## 验收和交接

- 应用在线时读取 `data.result`，离线时读取 `data`。检查 `ok`、`final`、`calibration` 和每项 `results[]`。失败或超时按 gam-cli 回执规则排查，不把部分结果当作成功。
- 核对各动作的 `final_frames_dir`、可见帧数、实际 PNG、透明边缘、逐帧偏移及已有音效。预览可能缩小，最终质量以导出帧为准。说明实际参考、强度、保留原色的动作和共同的 `batch_root`。没有查看图片时明确说明。
- 上游已要求导入 Godot 时，将本次成功回执中的共同 `batch_root` 直接交给 [gam-export](../gam-export/SKILL.md)，不重复调色或裁剪。用户尚未决定是否导入时，随结果询问一次。已拒绝时不再询问。
