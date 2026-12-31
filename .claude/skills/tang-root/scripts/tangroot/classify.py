"""规则分类：按文件名关键词推断内容类别、地域、支系、层级。判不出的留「未定」，交给复核。"""
from __future__ import annotations

from tangroot.config import load_config

UNDETERMINED = "未定"


def _first_match(groups: dict[str, list[str]], name: str) -> str:
    for key, keywords in groups.items():
        if any(keyword in name for keyword in keywords):
            return key
    return UNDETERMINED


def classify_by_name(name: str, media_type: str, cfg: dict) -> dict:
    rules = cfg["classification"]
    hit = next((r for r in rules["rules"] if any(k in name for k in r["any"])), None)
    if hit:
        category, rule, confidence = hit["category"], hit["id"], "high"
    elif media_type == "video":
        category, rule, confidence = "yingxiang", "视频", "medium"
    else:
        category, rule, confidence = rules["unknown_category"], None, "low"
    region = _first_match(rules["regions"], name)
    branch = _first_match(rules["branches"], name)
    tier = rules["tier_defaults"].get(category)
    if tier == "T1" and category in rules["downgrade_t1_categories"] and region not in rules["keep_t1_regions"]:
        tier = "T2"
    needs_ai = hit is None or (category == "zupu" and region == UNDETERMINED)
    return {"category": category, "region": region, "branch": branch, "tier": tier,
            "rule": rule, "confidence": confidence, "needs_ai": needs_ai}


def inherit_container(rec: dict, container: dict) -> bool:
    """压缩包成员判不出的字段继承所属压缩包（类别、地域、支系、层级）。

    继承来的类别不必复核；但疑似重复的记录仍需复核确认是否同一页。
    地域继承之后重查层级降级（他乡谱牒 T1 降 T2）。
    继承完成后按 classify_by_name 同一公式重算待复核标记。
    """
    if not container.get("category") or container["category"] == UNDETERMINED:
        return False
    changed = False
    if rec["category"] == UNDETERMINED:
        rec["category"] = container["category"]
        rec["tier"] = container.get("tier")  # 类别继承时层级跟随压缩包（其已含降级结果）
        rec["classify"] = {"by": "rule", "rule": "继承压缩包", "confidence": "medium",
                           "needs_ai": bool(rec.get("suspect_dup_of"))}
        changed = True
    for key in ("region", "branch"):
        if rec[key] == UNDETERMINED and container.get(key) not in (UNDETERMINED, None):
            rec[key] = container[key]
            changed = True
    rules = load_config()["classification"]
    if (rec["tier"] == "T1" and rec["category"] in rules["downgrade_t1_categories"]
            and rec["region"] not in rules["keep_t1_regions"]):
        rec["tier"] = "T2"  # 他乡谱牒降 T2
        changed = True
    if changed and rec["category"] != UNDETERMINED:
        # 继承后重算待复核：与 classify_by_name 同一公式；疑似重复始终要复核
        rec["classify"]["needs_ai"] = bool(rec.get("suspect_dup_of")) or (
            rec["category"] == "zupu" and rec["region"] == UNDETERMINED)
    return changed
