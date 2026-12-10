---
name: gam-color-calibration
description: 统一同一角色所有动画动作的颜色基准，解决不同动作之间偏色、明暗不一致和序列帧闪烁。以一组基准动画的整组 LAB 统计校准其他动作，每个动作使用固定变换，保留 Alpha、逐帧 offset 和音效，并生成可同步播放的 HTML 对比预览。用户提到角色统一色准、统一多个动画颜色、以 idle 为基准调色、动作之间颜色不一致或需要同步检查全部序列帧时使用。
compatibility: Python 3.10+、NumPy、OpenCV；本地 RGB/RGBA PNG 序列；支持 macOS 和 Windows。
---

# GAM 角色级颜色统一

把同一角色的所有动作调整到一组基准动画的颜色附近，而不只是保持单个动作内部一致。基准动作与目标动作不需要帧号配对，帧数可以不同。

## 原则

- 调色对象是**整个角色**的多组动作。从 `gam-guide` 或 `gam-workflow` 进入时沿用已给出的建议，不再另问。单个动作内部去闪烁、单张图片修色或背景移除不是本 Skill 的目标。
- 选择颜色已经满意的一组完整动作作为基准。单张图片虽可作为脚本输入，但覆盖面较窄，应先说明这一限制。
- 每个动作从整组帧计算一次均值和标准差，再把同一个固定 LAB 变换应用到该动作全部帧。不要逐帧独立归一化，否则会改变原有明暗关系并引入闪烁。
- 正面、背面等动作的天然颜色面积不同，统计接近不代表局部材质一定正确。按动作检查预览，不宣称仅凭数值就达到视觉一致。

由 [gam-guide](../gam-guide/SKILL.md) 或 [gam-workflow](../gam-workflow/SKILL.md) 在帧目录交付后调用时，沿用该次已经给出的调色建议和基准动作，不再询问是不是整角色调色。Agent 查看同步预览；明显失真时在同一句里说明改用哪个基准重做，不再问预览是否可以并要不要继续。缺少依赖时直接安装后继续，不先询问。

## 执行流程

1. 确认两个实际目录：
   - `--reference`：直接包含基准 PNG 序列的一个动作目录。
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
     --reference <基准动作目录> \
     --input <角色动作根目录>
   ```

   默认在 `--input` 下新建 `color-calibrated/`。名称已存在时，依次尝试 `color-calibrated-2/`、`color-calibrated-3/` 等。需要指定其他位置时，传入尚不存在的 `--output <目录>`。以脚本打印的 `Output:` 路径为准。输入帧和已有结果会保留。默认强度为 1，预览为 8 FPS。
5. 打开实际输出中的 `preview.html`。所有动作同步播放，每行显示“基准 / 原始 / 统一后”；使用暂停、逐帧、缩放和背景切换检查全部动作。HTML 可离线打开，移动时保留同目录的 `preview-data.js`、`_preview/` 和动作输出目录。
6. 如果某个动作过度调整，使用新的输出目录重跑。可整体降低强度，或保持指定动作不变：

   ```bash
   python3 <skill-dir>/scripts/calibrate.py \
     --reference <基准动作目录> \
     --input <角色动作根目录> \
     --strength 0.85 \
     --skip walk-n
   ```

   `--skip` 可重复使用。强度和跳过都按整个动作设置，不逐帧改变参数。
7. 从 `gam-guide` 或 `gam-workflow` 进入且用户已经要求导出时，Agent 看过同步预览后，把该次运行打印的 `Output:` 目录交给 [gam-export](../gam-export/SKILL.md)。预览明显失真时先按上节改基准重做。用户直接要求调色、尚未决定导出时，给出 `Output:` 路径和预览位置，并在同一句里问要不要把这个目录导出到 Godot。该目录含本次统一后的各动作及原有的裁剪尺寸、offset 和音效触发帧。

## 输出

- `<动作目录>/*.png`：统一颜色后的序列，Alpha 与原帧完全一致。
- `_frame_data.json`：原样保留逐帧偏移。
- `_audio_timeline.json` 与同目录 WAV：存在时原样保留。
- `preview.html`：可离线使用的同步预览。
- `calibration.json`：基准、强度、各动作处理前后统计及跳过记录。

## 验证

修改脚本后，从 Skills 仓库根目录运行：

```bash
python3 gam-color-calibration/tests/test_calibrate.py
```

实际素材验证至少检查输出帧数、Alpha、offset、音效和同步预览；只有文件生成成功不代表颜色质量通过。没有实际查看媒体时，明确报告尚未完成视觉检查。
