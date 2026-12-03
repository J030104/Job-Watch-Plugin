"""Combine editable table fields and freeform input for one run, without writes.

stdin: {"properties":{...},"proposals":[{"field":"搜尋地區","value":"台灣"},...]}.
The caller reads the SAME preference record in both views and interprets the
literal prose into proposals. The snapshot retains the text verbatim. Explicit
structured settings win pending resolution; no user-owned field is mutated.
"""
import json
import sys
from metrics import number


FIELDS = ("目標職務", "搜尋地區", "學經歷與技能", "工作資格", "公司偏好", "必要條件", "排除條件", "版面與更新頻率",
          "主要市場", "探索市場", "市場輪替", "可到職條件", "通知偏好", "最低符合度", "最高要求年資", "規則版本", "更新偏好", "時區")


def reconcile(properties, proposals):
    structured = {key: properties[key] for key in FIELDS if key in properties and properties[key] not in (None, "", [], {})}
    for key, maximum in (("最低符合度", 10), ("最高要求年資", 100)):
        if key in structured:
            number(structured[key], key, maximum)
    prose = properties.get("文字偏好") or ""
    effective = dict(structured)
    conflicts = []
    for proposal in proposals:
        field, value = proposal["field"], proposal["value"]
        if field in {"最低符合度", "最高要求年資"}:
            number(value, field, 10 if field == "最低符合度" else 100)
        if field not in FIELDS or not prose.strip() or not str(value).strip():
            raise ValueError("Proposals need a supported field, value and actual source prose")
        if field in effective and effective[field] != value:
            conflicts.append(dict(proposal))
        elif proposal.get("uncertain") or proposal.get("conflicts_with"):
            conflicts.append(dict(proposal))
        else:
            effective[field] = value
    return {"structured": structured, "original_prose": prose, "proposals": proposals,
            "effective": effective, "unresolved": conflicts}


if __name__ == "__main__":
    data = json.load(sys.stdin)
    print(json.dumps(reconcile(data["properties"], data.get("proposals", [])), ensure_ascii=False))

