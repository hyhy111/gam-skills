---
name: gam-layer-decomposition
description: 用 Seedream 5.5 分离游戏角色、特效或素材图层，将透明 PNG 按 bounding_box 放回原始画布，并逐帧对照原图校准位置与缩放。适用于拆图、拆层、已有拆层结果复位、修正 AI 拆图偏移。拆层经 gam-agent CLI 提交，由应用统一限流与计费。
---

# GAM 图层分离与位置校准

需要 Python 3.10+、Pillow 10+，以及正在运行的 gam 客户端。图层复位、特征校准和报告生成均由客户端完成。

脚本路径相对本技能目录。输入为单张原始 PNG 或逐帧 PNG 序列。先确定需要完整角色还是多个独立部件。逐帧使用相同编号的原图定位，保留原有运动、帧序和时长，不把所有帧居中。

## 选择数据来源

- 已有拆层结果时直接离线复位。只缺坐标时先找原始响应，避免重复付费。只有裁剪图且无定位依据时，说明无法准确复位。
- ForFuner AI 平台积分的拆层暂未开放（平台源返回 PLATFORM_SPLIT_UNAVAILABLE）。平台登录用户暂需在设置中配置自定义 Key 后使用；不得擅自切换付费渠道、读取客户端密钥或用普通图生图替代。
- 新拆图会上传原图并产生费用，经 `gam-agent layer split` 提交：要求应用正在运行、设置中已开启"允许 CLI 提交 AI 生成任务"，且当前对话首次提交前向用户说明内容与费用并取得确认（见 gam-cli）。服务端固定拆两层（底图 + 1 前景层）并按输入帧决定输出档位，调用方不能改 max_images 或 size。一次调用只提交一张，超时或异常时先核对任务状态，不自动重发。批量任务先验证代表帧，遵守已授权的范围和预算。
- 脚本默认从 `~/.gam/gam-agent`（Windows 为 `gam-agent.cmd`）或 PATH 查找 CLI 入口；明确设置 `GAM_DATA_ROOT` 时先查该目录，也可用 `GAM_AGENT` 覆盖。CLI 不支持 `layer restore` 时升级客户端。

## 在线拆图

从技能目录执行，路径换成绝对路径。固定拆两层（含底图）。

```sh
python scripts/layers.py split "frame.png" --out "split/frame" --prompt "只拆两层。角色、服饰、随身道具和动作拖影合为一个完整透明前景，保持原位置、姿态、颜色和轮廓。背景留在底图。"
```

检查 request.json、summary.json 和原始图层是否齐全。按 z_index 识别底图 0 及前景，不凭文件名或跨帧层号猜测部件身份。保留原始结果供重复校准。

## 离线复位与校准

```sh
python scripts/layers.py restore "frame.png" --layers "split/frame" --out "aligned/frame"
```

- 每次输出到新目录。`--layers` 是 CLI 拆层产物目录，不是层数；客户端只接受固定两层。summary.json 含 usage 和 layers 数组，每项包含 z_index 和 file（相对本帧目录），底图提供 size（宽x高），前景提供 bounding_box 和 RGBA PNG。若 request.json 有 input_sha256，客户端会核对原帧。
- 脚本只调用 `gam-agent layer restore` 并检查回执与报告，不在本地执行复位算法。仅需坐标或图层内容被重绘时加 --box-only，客户端会跳过特征校准。
- 客户端优先用 absolute 边界按输出底图宽高映射到原帧，缺失时使用 normalized 千分位；默认用前景内部特征点估计水平、垂直缩放和位移。匹配不足、位移超过 8 像素、缩放偏差超过 2.5% 或误差改善不可靠时保留边界框结果。只修正整体位置和尺寸，无法恢复被改画的细节。
- 客户端写出原画布大小的 layer-XX.png、按层级合并且不含底图的 foreground.png，以及记录位置、状态和可用校准误差的 report.json。仅 refined 使用候选结果。缺少报告的目录视为未完成。
- 对比原图与输出，检查轮廓、脚底、细线、半透明边缘、画布裁切及连续播放抖动。报告实际帧数、回退帧和输出路径。保留原项目和已有处理结果，只有用户明确要求时才写回。

[方舟图片生成 API](https://docs.volcengine.com/docs/ark/image-generation-api?lang=zh) · [Seedream 5.5 示例](https://docs.volcengine.com/docs/ark/seedream-5-5?lang=zh)
