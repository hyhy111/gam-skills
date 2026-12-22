---
name: gam-export
description: 将 gam 的普通 PNG 序列、逐帧裁剪偏移和按帧触发音频导出到 Godot 4，生成动画资源与可播放预览场景。
---

# gam 导出

将 gam 已处理好的素材导出到 Godot 4，生成动画配置和可播放的预览场景。此 skill 负责导出与 Godot 验证，可作为制作指导 skill 的最后一步。

由 [gam-guide](../gam-guide/SKILL.md) 或 [gam-workflow](../gam-workflow/SKILL.md) 在用户要求导出后交接时，沿用已经给出的调色结果和 Godot 项目。不再另问调色，也不再逐步讲解。FPS 用项目或源视频里的值。使用独立的资源前缀，保持已有工程资源与脚本。下方的调色确认只用于用户直接调用本技能、且上游还没有做过选择的情况。

## 场景变换约束

导入时保持导出器生成的节点变换和已有场景布局。禁止为居中预览、适配视口或消除告警而擅自修改节点的 `position`、`rotation`、`scale`，或新增父节点调整布局；只有用户明确要求调整布局时才可修改。逐帧 `offset` 仍严格读取素材元数据，不得用它对角色整体移位。遇到根节点变换告警时说明原因，不自行重置变换或修改位置。

## 引导流程

1. 确定素材目录与目标 `project.godot`，查看实际动作和全部帧。上游还没有调色结论时，执行[导入前的调色确认](#导入前的调色确认)。然后做[导出前检查](#导出前检查)。检查通过后核对最终素材目录并继续导入。
2. 有 `_frame_data.json` 时，读取 `output_name`、帧序与 offset；没有时，按文件名的数字自然顺序读取 PNG，偏移为零。普通序列应使用统一画布和对齐位置。不同尺寸但没有偏移数据时，在同一句里说明可能抖动，并写明用户确认对齐方式后就导入。
3. 有 `_audio_timeline.json` 时，使用其 `animation_fps` 和 `clips[].placement_frame`，关联同目录的 `file`。这些触发帧已经映射到最终导出序列，索引从 0 开始；向用户说明时换算为第几张图片。`source_placement_frame` 仅用于溯源，不再次换算。没有音频清单时仅导出动画，不猜测 WAV 的触发位置。
4. 从 `gam-guide` 或 `gam-workflow` 进入时，FPS 用项目预览参数或源视频帧率，不再询问。其他情况下没有 FPS 元数据时，询问播放速度并通过 `--fps` 指定。默认 10 FPS 仅是 CLI 回退值，不代表源视频帧率。默认 idle/walk/run 循环，其他动作不循环；按用户意图用 `--loop` 增加循环动作。
5. 运行本 skill 内的 `scripts/generate.py`。素材在 Godot 项目之外时，复制到 `ArtAssets/<prefix>/`，保留源文件。输出已存在时先检查差异。需要覆盖用户改过的脚本时，在同一句里说明确认后会导入，得到授权再用 `--yes`。不要默认覆盖用户修改过的脚本。`--skip-scripts` 仅用于目标脚本已经兼容 `audio_events` 的项目。
6. 在 Godot 中打开生成场景：选择动作，检查帧顺序、速度、透明背景、锚点与音效位置，再运行场景。检查首帧音效、循环、动作切换与停止。记录实际完成的验证；无界面的导入和运行不证明画面质量或扬声器出声。

## 导出前检查

导入前查看每个动作的全部帧，做两项检查，并给出修改建议。

- **序列是否对应该动作。** 动作内容、朝向和脚底应与该动作一致。不对时指出帧号，建议改抽帧范围、隐藏错帧，或退回视频。
- **同一条序列里角色大小是否不一致。** 比较各帧从头顶到脚底的高度，角、帽子尖和武器伸展不计入身高。忽大忽小时指出帧号。跳跃、下蹲本身的高度变化不算问题。建议回到视频或首帧比例；统一包围盒解决不了角色缩放变化。

两项都通过时直接导入。有问题时，把建议和「仍要导出我就按当前帧导入」写在同一句里。用户确认仍要导出后直接导入，不再问下一步。

## 导入前的调色确认

直接调用本 Skill 时，在运行导出脚本之前确认是否需要统一调色。若素材包含同一角色的至少两组动作，且这批素材还没有校准结果或明确选择，先问「导入 Godot 前，需要统一这个角色各动作的颜色和明暗吗？」收到答复后继续。

- 用户同意时，使用 [gam-color-calibration](../gam-color-calibration/SKILL.md) 通过 gam-cli 从 GAM 项目中选择已确认的首帧或配色正确的可见帧。检查对比预览并完成调色裁剪后，使用成功回执里各动作共同的 `batch_root` 作为导出脚本的输入目录。若只有外部帧目录，先核对原 GAM 项目。
- 已在 `gam-guide`、`gam-workflow` 或当前请求中确认过的选择直接沿用。已校准的素材使用本次选定的校准目录。用户跳过校准时使用当前裁剪目录。
- 单个动作直接导入。多个角色的素材按角色判断是否有需要统一的多组动作，校准时以同一角色为一组。

## 运行方式

从此 SKILL.md 所在目录解析脚本路径，避免绑定某个 agent 的安装路径。

```bash
python3 <skill-dir>/scripts/generate.py <素材目录> <资源前缀> --project <Godot项目目录>
python3 <skill-dir>/scripts/generate.py <素材目录> <资源前缀> --project <Godot项目目录> --fps 12 --loop 怒吼
```

输入可以是直接包含 PNG 的动作目录，也可以包含若干动作子目录。仅复制被使用的 PNG、音效和两种元数据，不复制工程缓存或源视频。缺失帧、缺失音频、越界触发帧或重复动作名会报错，修复后再运行。

## Godot 输出与控制

- `ArtAssets/<prefix>/`：项目外素材的副本。
- `Resources/Animations/<prefix>/<prefix>_<action>_config.tres`：偏移与音效事件。
- `Scenes/Animator/<prefix>.tscn`：含 SpriteFrames 的 AnimatedSprite2D 预览场景，自动播放首个动作。
- `Scripts/animation_config.gd` 与 `Scripts/sprite_animator.gd`：配置和播放支持。

运行时用 `play_with_offset(动作名)` 播放，`stop_with_offset()` 停止，`pause_with_audio()` 暂停。停止、暂停、切换动作或播放结束时停止当前音效；循环时每轮按帧触发，同帧多音效可重叠。直接调用原生 pause/stop 的状态会在下一次 process 检测；需要同步停止音效时用上述包装方法。反向播放只应用偏移，不触发音效。

编辑器预览使用 preview_animation、preview_frame、preview_playing、playback_fps。手动逐帧检查保持静音，启用播放时触发音效。导入已有项目后确认导出的 AnimationConfig 支持 audio_events。
