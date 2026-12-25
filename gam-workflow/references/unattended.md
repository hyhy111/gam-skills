# 无人值守制作

`gam-workflow` 默认按本文件执行。不另问用户是否进入无人值守。

## 次数与积分

图片最多 5 次。每个动作的视频最多 2 次；2 次是这一个动作自己的上限，整轮可以把每个点名动作都排进去。每次图片请求只生成一张，每次视频请求只生成一段。失败、取消、超时和返工都计入。图片名额用完就停止提交图片；某个动作的 2 次用完就停止该动作的视频，其他动作仍可使用自己的 2 次。

ForFuner AI 在确认前读取当前可用积分，以及[本轮生成规格](production-rules.md#角色图与视频)的实际报价。打开音频不另加费用，报价请求仍带上音频开，采用接口返回的数字。顶部可用积分用 `gam-agent credit account` 读取，采用回执里的 `total_available`。这一档报价用 `gam-agent credit quote` 读取，采用回执里的 `total`，也就是输入框下方的「预计消耗」。赠送积分不适用于该模型或规格时，以回执里的 `can_submit` 和原因码为准，不适用的赠送额度不算。余额或报价读不出来时不提交，也不用本地积分表估算。

多个动作共用一张角色图。没有角色图时按最多 5 次准备图片预算，已有角色图时省略该项。用户选定的新尾帧按下节单列。将需要新视频的动作按用户顺序交给 [`plan`](#生成任务上限)。脚本先预留图片费用，再分配首次生成名额，全部动作都有首次名额后才分配重试。以输出清单为准。

确认清单列明可用积分、图片次数与单价、图片最高费用、各动作的首次生成和重试次数、单段报价、视频最高费用及合计。积分不足时区分哪些动作无法首次生成、哪些动作仅缺重试额度。例如：

「当前可用积分是 B。角色图最多 5 张，每张 N 积分，最高 5N。视频每段 4 秒、开启音频，每段 M 积分。待机、奔跑、攻击各生成 1 次，余下积分只够待机重试 1 次。视频最高 4M，合计最高 5N+4M。确认后我会做到透明序列帧，再给出调色建议并询问是否导出 Godot。」

用户确认后，先提交清单内所有动作的首次生成，再对验收未通过且有重试额度的动作重试。即使某个动作很早就失败，也不能抢在其他动作首次提交前重试。验收通过即停止该动作，不擅自挪用其他动作或图片的额度。

自定义 Key 不走平台积分，图片仍最多 5 次，每个动作的视频仍最多 2 次。火山账户余额不足时停掉后续视频，已经生成的动作继续做成序列帧。

ForFuner AI 的并行任务数用 `gam-agent credit concurrency` 读取，采用回执里的 `data.concurrency`。这是账号允许同时进行的生成任务数。每次提交前数清尚未结束的图片批次和视频任务；未结束的数量达到并行数时，等其中一个结束再提交。这个数读不出来时，一次只保留一个未结束的生成任务。自定义 Key 没有这项查询，同样一次只保留一个未结束的生成任务。

角色图未选定时，图片重试限于本轮已授权的图片次数。选定后，剩余角色图重试次数停止使用，所有动作沿用该角色图。图片额度用尽仍无合格角色图时，交付可用结果并标出依赖该图的未完成动作。已有视频不占用视频次数，默认进入本地处理。

## 用户要求重做视频

用户不满意并要求重做时，提出[用新尾帧重做视频](production-rules.md#用新尾帧重做视频)。用户选择后，核对该动作的视频余量和尾帧图片授权。尾帧单列为一张图片，计入图片上限，重做视频计入该动作上限。已有角色图时只免去角色图的生成，不能挪用已停用的角色图重试名额。原清单未覆盖时先列明新增任务、实际报价及余额并取得授权，不自动追加费用或重置计数。额度不足时说明限制。授权范围内由 Agent 验收尾帧和重做结果。

## 云端拆层授权

默认使用本地抠图。仅复位已有图层、调色或裁剪时不建生成账本，不占图片或视频名额。`generation_budget.py` 仅支持图片和视频生成，不能代发拆层请求。

- 需要新拆层时，按[图层拆分与复位](production-rules.md#图层拆分与复位)核对原帧、计费渠道、需付费的帧数与费用。在本轮清单中单列拆层并计入相应渠道的预算，已明确授权且实际范围和费用在上限内时直接继续。若选帧后才有准确报价，先完成本地步骤，再就新增费用取得授权。
- 禁止挪用图片或视频额度。代表帧试拆和付费重试均计入拆层预算。记录对应的批次或请求、原帧和已用额度。渠道变化、超出授权或费用不明时暂停该项。提交状态未知时先核对原请求，不能直接重发。

## 生成任务上限

脚本位于本 Skill 的 `scripts/generation_budget.py`，使用 Python 3.10+ 标准库。先按 [CLI 能力检查](../../gam-cli/references/cli.md#按任务检查能力) 检查本次使用的 `image` 或 `video`。ForFuner AI 还需 `quote`，缺 `concurrency` 时串行。缺少对应提交能力或运行中的应用不支持渠道校验时，只准备草稿和继续可做的本地任务，不绕过账本直接提交。

按当前渠道、实时报价和可用额度准备 UTF-8 规格 JSON。下例数字仅演示格式。用平台实际模型名和单价替换示例值，`IMAGE_MODEL` 默认填当前平台清单中 Seedream 5.5 的模型 ID。`max_credits` 不超过可用余额与本轮批准上限，先扣除另行预留的费用。已有角色图时省略 `image`，已有视频不列入 `videos`。自定义 Key 使用 `"source":"api-key"`，图片模型默认填 `seedream-5.5`，省略积分与单价，仍确认用量和渠道。

```json
{
  "source": "forfuner-ai",
  "max_credits": 70,
  "image": {"model":"IMAGE_MODEL","resolution":"2K","ratio":"16:9","attempts":5,"unit":2},
  "videos": [
    {"action":"Idle","model":"VIDEO_MODEL","resolution":"720p","ratio":"16:9","duration":4,"generate_audio":true,"unit":20},
    {"action":"Walk","model":"VIDEO_MODEL","resolution":"720p","ratio":"16:9","duration":4,"generate_audio":true,"unit":20}
  ]
}
```

先执行 `plan`，将输出保存为 UTF-8 的清单文件。展示其中的次数、规格和费用，用户确认后只用这份清单初始化一次。更改规格或降低次数时重新计算再确认。以下路径都需替换为实际绝对路径，`--cli` 及其参数放在最后。

```sh
python3 "<skill-dir>/scripts/generation_budget.py" plan "<规格.json>"
python3 "<skill-dir>/scripts/generation_budget.py" init "<账本目录>" --plan "<已确认清单.json>"
python3 "<skill-dir>/scripts/generation_budget.py" status "<账本目录>"
python3 "<skill-dir>/scripts/generation_budget.py" submit "<账本目录>" image --request-json "<图片请求.json>" --cli "<gam-agent>"
python3 "<skill-dir>/scripts/generation_budget.py" submit "<账本目录>" video --action Idle --request-json "<待机请求.json>" --cli "<gam-agent>"
python3 "<skill-dir>/scripts/generation_budget.py" submit "<账本目录>" video --action Walk --request-json "<行走请求.json>" --cli "<gam-agent>"
python3 "<skill-dir>/scripts/generation_budget.py" submit "<账本目录>" video --action Idle --retry --request-json "<重试请求.json>" --cli "<gam-agent>"
python3 "<skill-dir>/scripts/generation_budget.py" reconcile "<账本目录>" --request-id "<原请求ID>" --cli "<gam-agent>"
```

- 请求 JSON 使用客户端创建请求格式，显式填写与清单一致的模型、分辨率、比例及视频时长、音频开关。动作名取清单原值，检查实际提示词和素材确实对应。仅验收失败且有重试名额时才加 `--retry`。未用完的角色图名额不可挪作新尾帧。
- 每次派发前脚本检查应用开关与规格，平台任务重新核价。客户端按提交瞬间的界面渠道校验 `--expected-source`，不切换渠道。开关没开时按上文处理。报价变贵、来源变化或服务不可用时暂停相应付费提交。
- `status` 的 `reserved_credits` 是已占用名额的费用上限，实际扣费查账单。派发失败不退名额。`pending` 非空时先用 `reconcile` 查询原请求，结果未确认时停止派发。程序重启后查不到原记录，先人工核对用量和任务，不能重建账本重发。
- 旧版总数账本只支持查询。先核对历史请求、动作、消耗和剩余额度，未核实不再提交。确需继续时只为核实后的剩余工作重新取得授权，沿用原轮次上限。Windows 使用安装包内的 `gam-agent.exe`，源码环境可用绝对 Python 路径加 `-m src.cli.agent`。

## 执行与交付

按[共同制作规则](production-rules.md)执行。用户可以中途叫停或修改要求。额度用尽、开关未开或工具缺失时，先完成无需追加授权且可以执行的步骤，再列出未完成项目和原因。已生成的视频继续本地处理。Agent 完成验收，按[交付与导出](production-rules.md#交付与导出)处理调色建议和 Godot 意向。
