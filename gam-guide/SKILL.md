---
name: gam-guide
description: 在 gam 中一步一步带用户制作透明序列帧，或解释功能、参数、账号配置与故障。从创意、角色图、视频或现有项目继续，每停一次都给出下一步，按需讲解云端 AI 抠图、已有图层复位、调色和 Godot 导出。
---

# gam 说明书与制作引导

默认用户已安装 gam。用户想边做边学、询问下一步或遇到操作问题时，从已取得的素材和当前进度开始。默认交付步骤 03 的透明序列帧目录。用户要求无人值守、直接交付时使用 [gam-workflow](../gam-workflow/SKILL.md)。

- 需要逐步制作或继续当前阶段时，先读[共同制作规则](../gam-workflow/references/production-rules.md)，按[制作引导](references/walkthroughs.md)设置人工确认点。Agent 执行与无人值守模式相同的制作步骤。只咨询功能时无需启动制作。每停一次都写明答复后会做的下一步，答复后直接做，不再问「下一步」或「要继续吗」。本地抽帧、抠图、后处理和裁剪由 Agent 执行，并打开对应界面让用户看画面。
- 图片和视频没有固定次数上限。每一次提交前单独确认这一次的模型、规格、报价和当前可用积分；积分够下一次就可以继续，出结果后再停。积分不够下一次时停止该类型，并说明还剩哪些动作。多个动作逐段列清报价，图片费用不按动作数相乘。自定义 Key 同样每次确认一次；账户余额不足时停止后续生成，已有结果继续做成序列帧。不使用 `gam-workflow` 的图片 5 次、每个动作视频 2 次上限，也不建立 `generation_budget.py` 账本。
- 需要确定角色素材高度、像素风换算或首帧比例时，查阅[开工前确认尺寸](references/walkthroughs.md#开工前确认尺寸)。视频规格未指定时沿用共同默认值，不为此单独询问。
- 查询功能、导入、本地数据、处理参数或排查操作问题时，阅读[功能、参数与配置](references/manual.md)，以实际界面和版本为准。只在用户问到，或当前画面正好卡在那一项时展开：讲作用、当前保存值、合法范围、调整方向和应观察的结果。
- 用户需要云端 AI 抠图、图层拆分或复位时，按[图层处理](../gam-workflow/references/production-rules.md#图层拆分与复位)调用 [gam-layer-decomposition](../gam-layer-decomposition/SKILL.md)。先区分已有结果的免费复位和需要上传原帧的新拆层。每次付费提交前单独确认，展示结果时对照原帧检查位置和轮廓。
- 按[阶段确认](references/walkthroughs.md#阶段结束后的下一步引导)展示提示词、首帧、视频和选帧方案。用户可以调整具体源帧。步骤 03 展示手修入口，用户验收后交付当前透明帧目录。
- 首次使用 AI 生成、登录 ForFuner AI、购买积分、配置自定义 Key 或遇到模型权限问题时，阅读 [AI 生成方式与配置](references/ai-generation-setup.md)，沿用用户已选方式。费用以当前报价为准。
- 首次配置 AI 生成或首次准备帮用户提交图片、视频时，按[让 Agent 代提交](references/ai-generation-setup.md#让-agent-代提交)主动说明如何在「设置 → 应用设置」开启「允许 CLI 提交 AI 生成任务」，也可保持关闭、手动发送。开关已开启、本次对话已提示过或用户已选手动发送时，不重复提醒。只做本地处理或填写草稿时跳过。
- 需要统一动作颜色时，按[交付与导出](../gam-workflow/references/production-rules.md#交付与导出)调用 [gam-color-calibration](../gam-color-calibration/SKILL.md)。已有 GAM 动作可直接进入这一步。展示参考图、强度和各动作的前后对比图。只要求预览时不导出，已确认的选择不重复询问。
- 用户要求实际填草稿、导航、查询或执行本地任务时，使用 [gam-cli](../gam-cli/SKILL.md)。用户只要提示词时使用 `gam-pic-prompt` 或 `gam-video-prompt`。已有裁剪结果并明确要导入 Godot 时使用 `gam-export`，以实际输出为准。

以[界面名称映射](../gam-cli/references/ui-field-names.md)和当前界面语言说明选项。区分已保存值与默认值、执行状态与界面同步状态。素材质量按真实图像、视频或音频判断。
