"""Bind logical Job Watch properties to one fetched Notion schema in both directions.

Input schema is {actual_name: {"type": "...", "options": [{"name":"..."}]}};
simple property types may also be strings. Supply field_map only for ambiguous
or custom display names. All writes use the exact fetched names, including
expanded date keys. Unrelated properties, page content and relations are ignored.
"""
from hashlib import sha256
import json


# Accepted writable types and known names from the standard and earlier trackers.
FIELDS = {
    "職缺": ("title", "職位"), "國別": ("text", "國家"), "公司": ("text",),
    "地點": ("text", "地區"), "職缺連結": ("url", "來源連結"),
    "雇主職缺編號": ("text", "職缺編號"), "去重鍵": ("text",),
    "職缺狀態": ("select", "核實狀態"), "條件評估": ("select",),
    "依據與原因": ("text", "判斷依據"), "首次發現": ("date",),
    "最近查核": ("date", "最後核實"), "下架確認": ("date",),
    "納入名單": ("checkbox",), "已自行核對": ("checkbox",), "符合我的條件": ("checkbox",),
    "追蹤進度": ("select", "追蹤狀態"),
}
STANDARD = {"開放", "待查證", "已關閉"}
LEGACY = {"官方仍刊登", "雇主平台仍刊登", "待確認現況", "已下架"}


def options(spec):
    values = spec.get("options", spec.get("select", {}).get("options", []))
    return {item if isinstance(item, str) else item["name"] for item in values}


def bind_rows(rows, schema, field_map, url_property, vacancy_property):
    if schema is not None:
        return JobSchema(schema, field_map)
    if field_map or url_property != "職缺連結" or vacancy_property != "職缺狀態":
        raise ValueError("Nonstandard trackers require the full fetched schema")
    aliases = {alias for definition in FIELDS.values() for alias in definition[1:]}
    for row in rows:
        props = row["properties"]
        names = {key.split(":")[1] if key.startswith("date:") else key for key in props}
        if "職缺" not in props or names & aliases:
            raise ValueError("Unknown row schema; supply the complete fetched schema")
    return None


class JobSchema:
    def __init__(self, schema, field_map=None):
        explicit = field_map or {}
        if not isinstance(schema, dict) or set(explicit) - FIELDS.keys():
            raise ValueError("Expected the fetched jobs schema and known logical field names")
        self.names = {}
        self.choices = {}
        for logical, (expected, *aliases) in FIELDS.items():
            if logical in explicit:
                candidates = [explicit[logical]] if explicit[logical] in schema else []
            else:
                candidates = [key for key in (logical, *aliases) if key in schema]
            if len(candidates) != 1:
                raise ValueError("Missing or ambiguous schema binding for " + logical)
            actual = candidates[0]
            if actual in {"備註", "個人筆記", "首次發現註記"}:
                raise ValueError("User notes cannot serve as a machine-written field")
            spec = schema[actual]
            spec = {"type": spec} if isinstance(spec, str) else spec
            kind = spec["type"].lower()
            if ("text" if kind == "rich_text" else kind) != expected:
                raise ValueError("Incompatible field type for " + actual)
            self.names[logical] = actual
            if expected == "select":
                self.choices[logical] = options(spec)
        if len(set(self.names.values())) != len(self.names):
            raise ValueError("Different semantic fields cannot share a destination property")
        statuses = self.choices["職缺狀態"]
        if STANDARD.issubset(statuses) == LEGACY.issubset(statuses):
            raise ValueError("Missing or ambiguous vacancy options; inspect before writing")
        self.status_key = "職缺狀態" if STANDARD.issubset(statuses) else "核實狀態"
        if not {"符合條件", "待核對", "不符合"}.issubset(self.choices["條件評估"]):
            raise ValueError("Missing AI assessment choices")
        self.initial_tracking = next((choice for choice in ("待考慮", "未檢視", "Not reviewed")
                                      if choice in self.choices["追蹤進度"]), None)
        if not self.initial_tracking:
            raise ValueError("No supported unperformed initial tracking status")
        self.keys = {}
        for logical, actual in self.names.items():
            internal = self.status_key if logical == "職缺狀態" else logical
            if FIELDS[logical][0] == "date":
                for suffix in ("start", "end", "is_datetime"):
                    self.keys["date:" + internal + ":" + suffix] = "date:" + actual + ":" + suffix
            else:
                self.keys[internal] = actual
        self.signature = sha256(json.dumps(self.keys, sort_keys=True).encode()).hexdigest()

    def read(self, props):
        return {logical: props[actual] for logical, actual in self.keys.items() if actual in props}

    def rows(self, records):
        return [{"page_id": row["page_id"], "properties": self.read(row["properties"])} for row in records]

    def write(self, patch):
        result = {}
        for name, value in patch.items():
            if name not in self.keys:
                raise ValueError("Refusing unmapped output property " + name)
            if name == "追蹤進度":
                if value != "待考慮":
                    raise ValueError("A refresh cannot set an application or interview status")
                value = self.initial_tracking
            result[self.keys[name]] = value
        return result

