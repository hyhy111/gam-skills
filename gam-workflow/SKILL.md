---
name: gam-workflow
description: 按目标无人值守使用 gam 制作透明序列帧。用户用一两句话要求做出角色、根据角色图制作动作或把视频处理成透明 PNG 帧时，在图片最多 5 次、每个动作的视频最多 2 次且不超过当前积分的范围内直接做到序列帧，按需衔接图层拆分、复位、跨动作调色和 Godot 导出。
---

# gam 素材制作

## 确定起点与交付物

- 「教我怎么做」「带我一步步做」或功能、参数、配置问题，转到 [gam-guide](../gam-guide/SKILL.md)，即使用户先点名 `gam-workflow`。只要提示词时，使用 `gam-pic-prompt` 或 `gam-video-prompt`。
- 开始制作前读取[共同制作规则](references/production-rules.md)，按已有进度执行。技术规则与 `gam-guide` 共用。Agent 验收角色图、首帧、动作视频、选帧方案和透明序列帧，不逐段等待用户采纳。
- 操作 gam 时使用 [gam-cli](../gam-cli/SKILL.md)，向用户说明时沿用当前界面语言。只有本地任务时直接执行，不建付费账本。

## 按已有素材继续

- 用户要求拆层、复位或云端 AI 抠图时，按[图层处理](references/production-rules.md#图层拆分与复位)调用 [gam-layer-decomposition](../gam-layer-decomposition/SKILL.md)。已有拆层结果优先本地复位。普通视频默认本地抠图，未经授权不上传原帧。
- 需要统一动作颜色时，直接从已有 GAM 项目调用 [gam-color-calibration](../gam-color-calibration/SKILL.md)。Agent 检查各动作对比图，按需调低强度或保留个别动作原色。只要预览时到此为止，要求调色成品时一次完成调色和裁剪。

## 一次确认后做到序列帧

常规流程在确认本轮付费清单、CLI 提交开关未开或结尾需要确定调色和 Godot 意向时暂停。新增云端拆层费用按[拆层授权](references/unattended.md#云端拆层授权)核对。不再询问是否无人值守。

图片最多 5 次。没有角色图时，图片额度按 5 次列入清单，积分不够 5 张才减少，不要只预留 1 张。预留图片费用后，先按用户给出的顺序为每个需要生成视频的动作安排 1 次。全部排到后，再用剩余积分按相同顺序为每个动作最多安排 1 次重试。每个动作的视频最多 2 次。每次只生成 1 张或 1 段。失败、取消、超时和返工都计入。

算法和确认句见[无人值守制作](references/unattended.md)。用户确认清单后，先提交各动作的首次生成，再按需重试，一直做到序列帧。开关没开时，请用户打开「允许 CLI 提交 AI 生成任务」，打开后按同一张清单提交。

## 执行与交付

1. 按[无人值守制作](references/unattended.md)核算额度。底色与用户指定的角色配色冲突时，在本轮清单中一并确认。图片和视频生成必须通过 [generation_budget.py](references/unattended.md#生成任务上限) 提交。仅在本轮授权范围内重试，逐动作记录次数。
2. 按[共同制作规则](references/production-rules.md)完成生成、选帧、音效、抠图和后处理。Agent 查看实际结果，正常流程不要求用户手修。额度耗尽或某动作失败时继续完成可交付的部分。
3. 步骤 03 验收后按[交付与导出](references/production-rules.md#交付与导出)交出帧目录并说明缺失项。按已确认的调色和导出意向继续。导入 Godot 时使用本次验收通过的结果，避免重复裁剪。
