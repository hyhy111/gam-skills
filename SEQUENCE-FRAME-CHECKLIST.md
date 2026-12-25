# 序列帧工作流验收清单

制作步骤以[共同制作规则](gam-workflow/references/production-rules.md)为准。按本次交付范围验收，已有结果只读检查。

## 人工验收

- [ ] 写图片提示词前已执行 [`gam-agent model status --load-local`](gam-cli/references/cli.md#检查抠图环境)，未就绪时未触发下载。用户未指定底色时，已按实际抠图模型选择默认底色。使用已就绪的 BiRefNet 时用白底，其他情况用绿幕。
- [ ] 对照[配色示例](gam-pic-prompt/references/examples.md#保留配色与默认背景冲突)检查白底遇到白色系、绿幕遇到绿色系时，均保留用户要求的角色配色并改用洋红色背景。提示词只要求主体避开最终底色的色系。
- [ ] CLI 新提取的序列从源视频索引 5 或更晚开始，替换后也没有取到索引 0～4。桌面手动选帧和已有序列不受影响。
- [ ] 按[逐步引导](gam-guide/references/walkthroughs.md#阶段结束后的下一步引导)或[无人值守清单](gam-workflow/references/unattended.md#生成任务上限)核对确认记录、报价、渠道和实际任务。提交状态未知时先核查原请求。
- [ ] 对照[选帧规则](gam-workflow/references/production-rules.md#步骤-01-选帧)播放循环。默认待机只有局部衣料轻摆，身体和装备静止。没有可动衣料时保留静姿。行走检查完整步态和接缝，非等间隔动作检查关键姿势与节奏。
- [ ] 查看全部可见帧的轮廓、残色、错帧和比例变化。对照原片确认脚底位置与有意位移，复查隐藏帧、手修及音效触发位置。
- [ ] 根据[交付范围](gam-workflow/references/production-rules.md#交付与导出)检查实际输出目录。只要求预览时确认未写入成品。调色时比较各动作与参考图的颜色。
- [ ] 要求 [Godot 导入](gam-export/SKILL.md)时，逐个播放动作，核对帧率、偏移、循环和音效。检查已有脚本是否按授权保留或更新。

## 开发时自动检查

在初始化了 Skills 子模块的 GAM 客户端仓库根目录运行以下命令。测试使用本地代码与模拟回执，无需启动客户端或提交生成任务。

```sh
python -m pytest -q tests/test_gam_cli_docs.py .agents/skills/gam-cli/tests .agents/skills/gam-workflow/tests .agents/skills/gam-export/tests
node --test .agents/skills/gam-install/tests/*.test.mjs
cd frontend
node --experimental-strip-types --test tests/gam-cli-docs.test.mjs
```
