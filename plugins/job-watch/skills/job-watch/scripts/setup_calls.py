"""Emit native Notion tool calls for a new dashboard, without storing credentials.

Feed one JSON object on stdin. 'home' is the live home ID; 'pages' maps queue
names to live page IDs; 'databases' maps jobs/runs to objects with id, source,
and optionally default_view (the untouched initial table). 'views' maps
'place/name' to confirmed saved view IDs. For a new layout set 'layout_saved'
only after readback. Populate state from connector responses; consult native-build.md
for ordering, preference content, validation and recovery. The caller executes
each emitted operation with its connected Notion tools and reconciles its result.
"""
import json
import sys
import re
from urllib.parse import parse_qs, urlsplit
from pathlib import Path

BLUEPRINT = json.loads((Path(__file__).resolve().parents[1] / "references" /
                        "notion.json").read_text())


def call(tool, **arguments):
    return {"tool": tool, "arguments": arguments}


def page_identity(value):
    """Compare bare IDs, dashed IDs and slugged Notion URLs by page identity."""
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
    """Validate normalized page-body navigation, separate from relations/row data.

    Each input has id, title and links [{kind,target,label}]. Inline views may
    include source_database_id (the owning DB, from fetch). The target of an
    inline view is the linked block, not its collection. Supply only page-body
    navigation, never metadata, breadcrumb, parent or relation properties.
    """
    for page in pages:
        owner = page_identity(page["id"])
        source_ids = {page_identity(link["source_database_id"]) for link in page["links"]
                      if link["kind"] == "inline" and link.get("source_database_id")}
        owned = {page_identity(db) for db in page.get("owned_databases", [])}
        for link in page["links"]:
            if link["kind"] not in {"page", "database", "mention", "link", "inline"}:
                raise ValueError("Unknown navigation kind; normalize fetched content first")
            target = page_identity(link["target"])
            if owner == target:
                raise ValueError("Page navigation points to itself: " + page["title"])
            if (link["kind"] != "inline" and (target in source_ids or target in owned)
                    and link.get("label", "").strip() == page["title"].strip()):
                raise ValueError("Distinguish the source database label from its containing page: " + page["title"])


def build_calls(state):
    """Emit the next dependency stage; never replace an existing user's layout."""
    if state.get("fresh_build") is not True:
        raise ValueError("This planner is for a verified new build; reconcile an existing home in place")
    home = state.get("home")
    if not home:
        parent = state.get("parent")
        placement = {"parent": {"page_id": parent}} if parent else {"creation_mode": "draft"}
        return [call("notion_create_pages", **placement,
                     pages=[{"properties": {"title": BLUEPRINT["home"]}, "full_width": True}])]

    pages = state.get("pages", {})
    collections = state.get("databases", {})
    targets = [page_identity(home)] + [page_identity(value) for value in pages.values() if value]
    targets.extend(page_identity(db["id"]) for db in collections.values() if db.get("id"))
    if len(targets) != len(set(targets)):
        raise ValueError("Home and each distinct work page must resolve to different page IDs")
    check_navigation(state.get("navigation", []))
    missing_pages = [name for name in BLUEPRINT["children"][:3] if not pages.get(name)]
    calls = []
    if missing_pages:
        calls.append(call("notion_create_pages", parent={"page_id": home},
                          pages=[{"properties": {"title": name}} for name in missing_pages]))
    for key in ("jobs", "runs", "preferences"):
        database = collections.get(key, {})
        if not database.get("id"):
            calls.append(call("notion_create_database", parent={"page_id": home}, **BLUEPRINT[key]))
        elif not database.get("source"):
            calls.append(call("fetch", id=database["id"]))
    if calls:
        return calls

    # Append inline views sequentially; home order depends on this.
    views = list(BLUEPRINT["views"])
    if state.get("exploratory_markets"):
        views.append(BLUEPRINT["optionalExploratoryView"])
    if state.get("tracking_board"):
        views.append(BLUEPRINT["optionalTrackingBoard"])
    for view in views:
        place = view["place"]
        view_key = place + "/" + view["name"]
        if state.get("views", {}).get(view_key):
            continue
        database = collections[view["source"]]
        config = view["configure"]
        if view["name"] == "最近下架":
            cutoff = state.get("recent_closed_since", "one_week_ago")
            if cutoff not in {"today", "yesterday", "one_week_ago", "one_month_ago"}:
                raise ValueError("Choose a supported relative date for recent closures")
            config = config.replace('"one_week_ago"', '"' + cutoff + '"')
        common = {"name": view["name"], "configure": config}
        if place in collections:
            first_tab = next(item for item in views if item["place"] == place)
            if view is first_tab and view["type"] == "table" and database.get("default_view"):
                calls.append(call("notion_update_view", view_id=database["default_view"], **common))
                continue
            placement = {"database_id": database["id"]}
        else:
            page_id = home if place == "home" else pages[place]
            placement = {"parent_page_id": page_id, "show_data_source_title": False}
        calls.append(call("notion_create_view", **placement, **common,
                          type=view["type"], data_source_id=database["source"]))
    preferences = collections["preferences"]["source"]
    if not state.get("preferences_inline"):
        calls.append(call("notion_update_data_source", data_source_id=preferences, is_inline=True))
    if not state.get("preference_row"):
        if state.get("preference_row_missing_confirmed") is True:
            fields = {"名稱": "我的搜尋偏好", **state.get("preference_fields", {})}
            calls.append(call("notion_create_pages", parent={"data_source_id": preferences},
                              pages=[{"properties": fields}]))
        else:
            calls.append(call("query_data_sources", data={"mode": "rows", "data_source_url": preferences,
                                                        "limit": 2}))
    if not state.get("layout_saved"):
        calls.append(call("notion_update_data_source", data_source_id=collections["jobs"]["source"],
                          page_layout=BLUEPRINT["rowLayout"]))
    return calls


if __name__ == "__main__":
    try:
        state = json.load(sys.stdin)
        if sys.argv[1:] == ["--check-navigation"]:
            check_navigation(state["navigation"])
            print("Navigation OK")
        else:
            print(json.dumps(build_calls(state), ensure_ascii=False, indent=2))
    except (KeyError, ValueError, TypeError) as error:
        sys.exit(str(error))

