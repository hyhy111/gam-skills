---
name: gam-color-calibration
description: 用一张参考 PNG 的局部调色板统一游戏角色多个动作的配色。每个动作共享固定映射，保留 Alpha、逐帧 offset 和音效，生成同步 HTML 对比预览。适用于发色、服装、肤色或动作间明暗不一致。
compatibility: Python 3.10+、NumPy、OpenCV；本地 RGB/RGBA PNG 序列；支持 macOS 和 Windows。
---

# GAM 角色级颜色统一

## 选择唯一参考帧

- 用户指定的单张 PNG 优先。否则复用本轮确认的原始角色首帧，优先选透明背景、主体完整、发色和服装清晰的版本。没有原图时，从颜色正确的待机或其他动作中选一张最接近原设定的帧，说明所选文件。所有动作共用这张图。
- 检查参考图与各动作属于同一角色。RGB 图及不透明背景会参与取色，优先用已有透明版本；不要把含大面积底色的截图当作角色调色板。不同朝向、遮挡、相近颜色可能导致匹配错误。
- 用 K-Means 提取参考帧和每个动作的代表色，综合 RGB、相对高度与面积自动配对。每个动作只计算一次映射，以颜色和位置做高斯加权，保留明暗细节。不要逐帧重算。这不能消除源视频已有的逐帧闪烁。
- 从 [gam-guide](../gam-guide/SKILL.md) 或 [gam-workflow](../gam-workflow/SKILL.md) 进入时沿用已确认的单帧基准，不重复询问。Agent 检查预览，明显失真时降低强度或跳过异常动作，保留用户指定的参考图。缺少依赖时直接安装后继续。

## 执行流程

1. 确认输入路径：
   - `--reference`：一张 PNG 文件。旧调用传动作目录时仅取元数据顺序或文件名自然顺序的第一帧，核对输出的 `Reference:` 路径。
   - `--input`：包含待处理动作子目录的角色目录；也接受直接包含 PNG 的单个动作目录。
2. 检查基准与输入素材，确认它们属于同一角色。查看代表帧，记录用户希望保留的毛发、服装、装备和透明边缘特征。
3. 检查 Python 依赖：

   ```bash
   python3 -c "import cv2, numpy"
   ```

   缺失时直接安装，不先询问：

   ```bash
   python3 -m pip install numpy opencv-python
   ```

   Windows 可使用 `py -m pip install numpy opencv-python`，或当前虚拟环境的 Python。装完继续调色。安装失败时交原裁剪目录并说明未调色；用户已经要求导出时，用原目录导出。
4. 从本 SKILL.md 所在目录解析脚本路径，运行：

   ```bash
   python3 <skill-dir>/scripts/calibrate.py \
     --reference "<单张参考帧.png>" \
     --input "<角色动作根目录>"
   ```

   默认在 `--input` 下新建 `color-calibrated/`。名称已存在时，依次尝试 `color-calibrated-2/`、`color-calibrated-3/` 等。需要指定其他位置时，传入尚不存在的 `--output <目录>`。以脚本打印的 `Output:` 路径为准。输入帧和已有结果会保留。默认强度为 1，预览为 8 FPS。
5. 打开实际输出中的 `preview.html`。所有动作同步播放，每行显示“基准 / 原始 / 统一后”；使用暂停、逐帧、缩放和背景切换检查全部动作。HTML 可离线打开，移动时保留同目录的 `preview-data.js`、`_preview/` 和动作输出目录。
6. 如果某个动作过度调整，使用新的输出目录重跑。可整体降低强度，或保持指定动作不变：

   ```bash
   python3 <skill-dir>/scripts/calibrate.py \
     --reference "<单张参考帧.png>" \
     --input "<角色动作根目录>" \
     --strength 0.85 \
     --skip walk-n
   ```

   `--skip` 可重复使用。强度和跳过都按整个动作设置，不逐帧改变参数。
7. 从 `gam-guide` 或 `gam-workflow` 进入且用户已经要求导出时，Agent 看过同步预览后，把该次运行打印的 `Output:` 目录交给 [gam-export](../gam-export/SKILL.md)。预览明显失真时先按上节降低强度或跳过异常动作重做。用户直接要求调色、尚未决定导出时，给出 `Output:` 路径和预览位置，并在同一句里问要不要把这个目录导出到 Godot。该目录含本次统一后的各动作及原有的裁剪尺寸、offset 和音效触发帧。

## 输出

- `<动作目录>/*.png`：统一颜色后的序列，Alpha 与原帧完全一致。
- `_frame_data.json`：原样保留逐帧偏移。
- `_audio_timeline.json` 与同目录 WAV：存在时原样保留。
- `preview.html`：可离线使用的同步预览。
- `calibration.json`：实际参考图、强度、参考调色板、各动作的源色与目标 RGB 对应关系及跳过记录。

## 验证

修改脚本后，从 Skills 仓库根目录运行：

```bash
python3 gam-color-calibration/tests/test_calibrate.py
```

实际素材验证至少检查输出帧数、Alpha、offset、音效和同步预览；只有文件生成成功不代表颜色质量通过。没有实际查看媒体时，明确报告尚未完成视觉检查。
