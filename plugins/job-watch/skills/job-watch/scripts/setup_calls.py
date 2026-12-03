"""Plan resumable native Notion setup; execute returned calls through the host.
State contains only live returned IDs, never guessed page IDs. Keep state private.
Every stage returns one dependency step. Read back before marking it complete.
Use --arrange with fresh_build, page, body and the same state to assemble a NEW
page from its exact fetched child/view tags; deletion is always disabled.
"""
import json
import sys
import re
from collections import Counter
from datetime import datetime
from urllib.parse import parse_qs, urlsplit
from pathlib import Path
import preferences

BLUEPRINT = json.loads((Path(__file__).resolve().parents[1] / "references/notion.json").read_text())


def call(tool, **arguments):
    return {"tool": tool, "arguments": arguments}


def page_identity(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Missing live navigation target")
    value = value.strip()
    parts = urlsplit(value)
    leaf = parts.path.rstrip("/").split("/")[-1] if parts.scheme else value
    if parts.scheme and parse_qs(parts.query).get("p"):
        leaf = parse_qs(parts.query)["p"][0]
    match = re.search(r"([a-f0-9]{32}|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12})$", leaf, re.I)
    return match.group(1).replace("-", "").lower() if match else value


def check_navigation(pages):
    for page in pages:
        owner = page_identity(page["id"])
        sources = {page_identity(link["source_database_id"]) for link in page["links"]
                   if link["kind"] == "inline" and link.get("source_database_id")}
        owned = {page_identity(db) for db in page.get("owned_databases", [])}
        for link in page["links"]:
            if link["kind"] not in {"page", "database", "mention", "link", "inline"}:
                raise ValueError("Unknown navigation kind; normalize fetched content first")
            target = page_identity(link["target"])
            if owner == target:
                raise ValueError("Page navigation points to itself: " + page["title"])
            if (link["kind"] != "inline" and target in sources | owned
                    and link.get("label", "").strip() == page["title"].strip()):
                raise ValueError("Distinguish source database and work page labels")


def date_window(value):
    if value in {"today", "yesterday", "one_week_ago", "one_month_ago"}:
        return value
    if not isinstance(value, str):
        raise ValueError("Use an observed ISO date or supported relative window")
    datetime.fromisoformat(value.replace("Z", "+00:00"))
    return value


def views_for(state):
    views = [dict(v) for v in BLUEPRINT["views"]]
    if state.get("tracking_board") is False:
        views = [v for v in views if v["name"] != "我的追蹤"]
    if state.get("exploratory_markets"):
        views.append(dict(BLUEPRINT["optionalExploratoryView"]))
    for v in views:
        v["key"] = v["place"] + "/" + v["name"]
        if v["key"] == "home/職缺總覽" and state.get("chart_mode") == "unavailable":
            v = {**BLUEPRINT["chartFallback"], "key": v["key"]}
        v["configure"] = v["configure"].replace("{discovery_since}", date_window(
            state.get("discovery_since", "one_week_ago"))).replace("{closed_since}", date_window(
            state.get("recent_closed_since", "one_week_ago")))
        yield v


def build_calls(state):
    if state.get("fresh_build") is not True:
        raise ValueError("Only new builds; preserve existing user layouts")
    home = state.get("home")
    if not home:
        parent = state.get("parent")
        placement = {"parent": {"page_id": parent}} if parent else {"creation_mode": "draft"}
        return [call("notion_create_pages", **placement,
                     pages=[{"properties": {"title": BLUEPRINT["home"]}, "full_width": False}])]
    if state.get("private_verified") is not True:
        raise ValueError("Confirm private draft placement before dependent writes")
    pages, sources = state.get("pages", {}), state.get("databases", {})
    targets = [page_identity(home)] + [page_identity(x) for x in pages.values() if x]
    targets += [page_identity(db["id"]) for db in sources.values() if db.get("id")]
    if len(targets) != len(set(targets)):
        raise ValueError("Home, work pages and raw databases must have distinct identities")
    check_navigation(state.get("navigation", []))
    missing = [name for name in BLUEPRINT["children"] if not pages.get(name)]
    if missing:
        return [call("notion_create_pages", parent={"page_id": home}, pages=[
            {"properties": {"title": name}, "content": BLUEPRINT["copy"][name],
             "full_width": False} for name in missing])]
    for key in ("jobs", "runs", "preferences"):
        db = sources.get(key, {})
        parent = pages["執行紀錄" if key == "runs" else "全部職缺"]
        if not db.get("id"):
            return [call("notion_create_database", parent={"page_id": parent}, **BLUEPRINT[key])]
        if not db.get("source"):
            return [call("fetch", id=db["id"])]
    if state.get("chart_mode") == "unavailable":
        db = sources.get("overview", {})
        if not db.get("id"):
            schema = BLUEPRINT["overview"]["schema"].replace("{jobs_source}", sources["jobs"]["source"])
            return [call("notion_create_database", parent={"page_id": pages["全部職缺"]},
                         title=BLUEPRINT["overview"]["title"], schema=schema)]
        if not db.get("source"):
            return [call("fetch", id=db["id"])]
        if not state.get("overview_row"):
            if state.get("overview_row_missing_confirmed") is not True:
                return [call("query_data_sources", data={"mode": "rows",
                    "data_source_url": db["source"], "limit": 2})]
            return [call("notion_create_pages", parent={"data_source_id": db["source"]},
                         pages=[{"properties": {"總覽": "職缺總覽"}}])]
    # Add relations only to fresh owned sources after both endpoints exist.
    relations = state.get("relations_saved", {})
    for key, field, destination in (("jobs", "最近執行", "runs"), ("runs", "搜尋規則", "preferences")):
        if not relations.get(key):
            target = sources[destination]["source"]
            if not re.fullmatch(r"collection://[a-fA-F0-9-]+|[A-Za-z0-9_-]+", target):
                raise ValueError("Use a verified collection identity for relations")
            return [call("notion_update_data_source", data_source_id=sources[key]["source"],
                         statements='ADD COLUMN "' + field + '" RELATION(\'' + target + '\')')]
    saved = state.get("views", {})
    for v in views_for(state):
        if saved.get(v["key"]):
            continue
        db, place = sources[v["source"]], v["place"]
        common = {"name": v["name"], "configure": v["configure"]}
        if place in sources:
            if not db.get("default_view"):
                return [call("fetch", id=db["id"])]
            return [call("notion_update_view", view_id=db["default_view"], **common)]
        panel = v.get("panel")
        if panel and state.get("panels", {}).get(panel):
            placement = {"database_id": state["panels"][panel]}
        else:
            if panel and any(saved.get(x["key"]) for x in views_for(state) if x.get("panel") == panel):
                raise ValueError("Read back the linked database ID before adding another panel tab")
            placement = {"parent_page_id": home if place == "home" else pages[place],
                         "show_data_source_title": False}
        return [call("notion_create_view", **placement, **common, type=v["type"],
                     data_source_id=db["source"])]
    if not state.get("preference_row"):
        if state.get("preference_row_missing_confirmed") is not True:
            return [call("query_data_sources", data={"mode": "rows",
                "data_source_url": sources["preferences"]["source"], "limit": 2})]
        fields = {"求職條件": "我的搜尋偏好", "排程狀態": "未啟用", **state.get("preference_fields", {})}
        preferences.reconcile(fields, [])
        return [call("notion_create_pages", parent={"data_source_id": sources["preferences"]["source"]},
                     pages=[{"properties": fields}])]
    if not state.get("layout_saved"):
        return [call("notion_update_data_source", data_source_id=sources["jobs"]["source"],
                     page_layout=BLUEPRINT["rowLayout"])]
    return []


TAG = re.compile(r'<(page|database)\b[^>]*\burl="([^"]+)"[^>]*>[\s\S]*?</\1>')


def arrange(state):
    """Keep exact fetched child tags and reject unrecognized prose in new pages."""
    if state.get("fresh_build") is not True or state.get("private_verified") is not True:
        raise ValueError("Arrange only this verified new private build")
    body, page = state["body"], state["page"]
    if any(x in body for x in ("<ancestor-path>", "<properties>", "<content>", "<page-layout>")):
        raise ValueError("Pass only the fetched inner content, never its envelope")
    tags = {}
    matches = list(TAG.finditer(body))
    for m in matches:
        identity = page_identity(m[2])
        if identity in tags:
            raise ValueError("Duplicate child/view reference")
        tags[identity] = m[0]
    remainder = TAG.sub("", body)
    for text in list(BLUEPRINT["copy"].values()) + ["## 最新找到", "## 最近下架", "## 偏好設定",
            "## 職缺清單", "## 職缺總覽", "## 我的追蹤", "## 原始資料"]:
        remainder = remainder.replace(text, "")
    if remainder.strip():
        raise ValueError("Unknown content may contain user edits; preserve it and reconcile")
    used = set()
    def take(value):
        identity = page_identity(value)
        if identity not in tags or identity in used:
            raise ValueError("Missing or repeated live child/view tag: " + str(value))
        used.add(identity)
        return tags[identity]
    def view(key):
        return take(state["view_blocks"][key])
    pages, databases = state["pages"], state["databases"]
    if page == "home":
        parts = []
        if state.get("chart_mode") == "unavailable":
            parts += ["## 職缺總覽", BLUEPRINT["copy"]["fallback"]]
        parts += [view("home/職缺總覽"), "## 最新找到", view("home/最新找到"),
                  "## 最近下架", BLUEPRINT["copy"]["closure"], view("home/最近下架"),
                  "## 偏好設定", BLUEPRINT["copy"]["preferences"], view("home/表格設定"),
                  "## 職缺清單"]
        parts += [take(pages[n]) for n in BLUEPRINT["children"]]
        page_id = state["home"]
    elif page == "全部職缺":
        parts = [BLUEPRINT["copy"][page], view(page+"/全部職缺")]
        if state.get("tracking_board") is not False:
            parts += [view(page+"/我的追蹤")]
        parts += [take(databases["jobs"]["id"]), take(databases["preferences"]["id"])]
        if state.get("chart_mode") == "unavailable":
            parts += [take(databases["overview"]["id"])]
        page_id = pages[page]
    elif page == "執行紀錄":
        parts = [BLUEPRINT["copy"][page], view(page+"/執行紀錄"), take(databases["runs"]["id"])]
        page_id = pages[page]
    elif page in BLUEPRINT["children"][:3]:
        parts = [BLUEPRINT["copy"][page], view(page+"/"+page)]
        page_id = pages[page]
    else:
        raise ValueError("Unknown work page")
    if set(tags) != used:
        raise ValueError("Extra live child blocks must be reconciled, never discarded")
    content = "\n\n".join(parts)
    if Counter(m[0] for m in TAG.finditer(body)) != Counter(m[0] for m in TAG.finditer(content)):
        raise ValueError("All complete child/view tags must remain byte-for-byte identical")
    if any(page_identity(m[2]) == page_identity(page_id) for m in matches):
        raise ValueError("No authored page self-link")
    return call("notion_update_page", page_id=page_id, command="replace_content",
                content=content, allow_deleting_content=False, full_width=False)


if __name__ == "__main__":
    try:
        state = json.load(sys.stdin)
        if sys.argv[1:] == ["--check-navigation"]:
            check_navigation(state["navigation"])
            print("Navigation OK")
        elif sys.argv[1:] == ["--arrange"]:
            print(json.dumps(arrange(state), ensure_ascii=False, indent=2))
        else:
            print(json.dumps(build_calls(state), ensure_ascii=False, indent=2))
    except (KeyError, ValueError, TypeError) as error:
        sys.exit(str(error))
