"""Build and check the approved per-action schedule without contacting a provider."""

import json
import subprocess

SOURCES = ("forfuner-ai", "api-key")


def amount(value, name):
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer")
    return value


def build_plan(spec):
    if not isinstance(spec, dict) or spec.get("source") not in SOURCES:
        raise ValueError("Specify source: forfuner-ai or api-key")
    platform = spec["source"] == "forfuner-ai"
    balance = amount(spec.get("max_credits"), "max_credits") if platform else 0
    remaining = balance
    videos = spec.get("videos", [])
    if not isinstance(videos, list):
        raise ValueError("videos must be a list in the approved order")
    plan = {"source": spec["source"], "max_credits": balance, "videos": []}

    def item(raw, video):
        if not isinstance(raw, dict):
            raise ValueError("Each generation specification must be an object")
        fields = ["model", "resolution", "ratio"]
        if video:
            fields.append("action")
        if any(not isinstance(raw.get(k), str) or not raw[k].strip() or raw[k] != raw[k].strip() for k in fields):
            raise ValueError(f"Required nonempty fields: {fields}")
        data = {k: raw[k] for k in fields}
        if video:
            if type(raw.get("duration")) is not int or raw["duration"] not in (4, 5, 6):
                raise ValueError("Video duration must be 4, 5 or 6")
            if type(raw.get("generate_audio")) is not bool:
                raise ValueError("Specify generate_audio explicitly")
            data.update(duration=raw["duration"], generate_audio=raw["generate_audio"])
        data["unit"] = amount(raw.get("unit"), "unit") if platform else 0
        data["attempts"] = 0
        return data

    if "image" in spec:
        image = plan["image"] = item(spec["image"], False)
        count = amount(spec["image"].get("attempts", 5), "image attempts")
        if count > 5:
            raise ValueError("At most 5 image attempts")
        image["attempts"] = min(count, remaining // image["unit"]) if image["unit"] else count
        remaining -= image["attempts"] * image["unit"]

    actions = set()
    for raw in videos:
        video = item(raw, True)
        action = video["action"].casefold()
        if action in actions:
            raise ValueError("Duplicate action")
        actions.add(action)
        if amount(raw.get("attempts", 2), "video attempts") > 2:
            raise ValueError("At most 2 video attempts per action")
        plan["videos"].append(video)
    for attempt in (1, 2):
        for index, video in enumerate(plan["videos"]):
            if videos[index].get("attempts", 2) >= attempt and remaining >= video["unit"]:
                video["attempts"] += 1
                remaining -= video["unit"]
        if any(v["attempts"] == 0 for v in plan["videos"]):
            break
    plan["total"] = balance - remaining
    return plan


def read_receipt(cli, *args):
    result = subprocess.run([*cli, *args], capture_output=True, timeout=30, check=False)
    if result.returncode == 0:
        receipt = json.loads(result.stdout)
        if isinstance(receipt, dict) and receipt.get("ok") is True and isinstance(receipt.get("data"), dict):
            return receipt["data"]
    raise ValueError(f"Cannot confirm {args[0]} {args[1]}; check client capabilities, connection and account")


def check_dispatch(cli, plan, kind, item, payload):
    source = plan["source"]
    fields = ["model", "resolution", "ratio"]
    if kind == "video":
        fields.extend(("duration", "generate_audio"))
    if any(type(payload.get(k)) is not type(item[k]) or payload[k] != item[k] for k in fields):
        raise ValueError("Request specifications differ from the approved plan")
    if payload.get("source", source) != source:
        raise ValueError("Source differs from the approved plan")
    permission = read_receipt(cli, "generation", "permission")
    if permission.get("supports_expected_source") is not True:
        raise ValueError("Update GAM to support --expected-source before unattended generation")
    if permission.get("enabled") is not True:
        raise ValueError("CLI generation is disabled")
    if source == "api-key":
        return
    args = ["--kind", kind, "--model", item["model"], "--resolution", item["resolution"]]
    if kind == "video":
        args.extend(("--ratio", item["ratio"], "--duration", str(item["duration"])))
        args.append("--generate-audio" if item["generate_audio"] else "--no-generate-audio")
    else:
        args.extend(("--count", "1"))
    quote = read_receipt(cli, "credit", "quote", *args)
    if quote.get("can_submit") is not True or amount(quote.get("total"), "quote") > item["unit"]:
        raise ValueError("Current quote unavailable, unaffordable or over the approved unit price")


def video_slots(plan):
    return [v for attempt in (1, 2) for v in plan["videos"] if v["attempts"] >= attempt]


def confirmed(receipt, request_id):
    if not isinstance(receipt, dict) or receipt.get("operation") != "generation.submit":
        return False
    if receipt.get("ok") is True:
        data = receipt.get("data")
        return isinstance(data, dict) and data.get("request_id") == request_id and data.get("persisted") is True
    error = receipt.get("error")
    return isinstance(error, dict) and error.get("code") in {
        "CLI_GENERATION_DISABLED",
        "GENERATION_SOURCE_MISMATCH",
        "GENERATION_SOURCE_UNAVAILABLE",
        "INPUT_INVALID",
        "INVALID_DURATION",
        "GENERATION_FAILED",
        "PLATFORM_NOT_CONFIGURED",
    }
