import importlib.util
import json
import re
import sqlite3
import sys
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "plugins" / "job-watch" / "skills" / "job-watch"
sys.path.insert(0, str(SKILL / "scripts"))
import preferences
import recheck
import setup_calls

spec = importlib.util.spec_from_file_location("merge", SKILL / "scripts" / "merge.py")
merge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(merge)
BLUEPRINT = json.loads((SKILL / "references" / "notion.json").read_text())
OBS = dict(country="TW", title="Backend engineer", employer="Fixture", location="Taipei",
           url="https://careers.example.test/roles?job=42&utm_source=test", vacancy="開放",
           assessment="待核對", reason="Work authorization needs confirmation",
           observed_at="2026-01-01T10:00:00+08:00", in_scope=True, run_started_at="2026-01-01T01:00:00Z",
           open_signal="application_available", link_evidence={"kind": "authorized_ats",
           "final_url": "https://careers.example.test/roles?job=42", "posting_title": "Backend engineer", "employer": "Fixture"})


# Fetched property shapes and labels (no user records or workspace IDs).
EXISTING_SCHEMA = {
    "國家": "text", "職位": "title", "公司": "text", "地區": "text", "來源連結": "url",
    "職缺編號": "text", "去重鍵": "text", "判斷依據": "text", "備註": "text",
    "首次發現": "date", "最後核實": "date", "下架確認": "date",
    "納入名單": "checkbox", "已自行核對": "checkbox", "符合我的條件": "checkbox", "目前分類": "formula",
    "條件評估": {"type": "select", "options": ["符合條件", "待核對", "不符合", "legacy"]},
    "核實狀態": {"type": "select", "options": ["官方仍刊登", "雇主平台仍刊登", "待確認現況", "已下架", "legacy"]},
    "追蹤狀態": {"type": "select", "options": ["Not reviewed", "Saved", "Applied", "Interview", "Archived",
                                         "未檢視", "已收藏", "已投遞", "面試中", "已封存", "待比較", "優先評估"]},
    "最近執行": "relation", "要求年資": "number", "符合度": "number", "首次發現註記": "text",
}


class MergeTest(unittest.TestCase):
    def record(self, **changes):
        props = merge.plan([], OBS)["properties"]
        props.update(changes)
        return {"page_id": "fixture-only", "properties": props}

    def test_replay_is_noop_and_dates_are_actual(self):
        row = self.record()
        self.assertEqual(row["properties"][merge.FIRST], "2026-01-01T02:00:00+00:00")
        self.assertEqual(row["properties"]["納入名單"], "__YES__")
        self.assertEqual(merge.plan([row], OBS)["action"], "skip")
        self.assertEqual(merge.plan([row], dict(OBS, observed_at="2026-01-01T02:00:00Z"))["action"], "skip")

    def test_later_evidence_preserves_human_owned_fields_and_key(self):
        row = self.record(**{"個人筆記": "mine", "已自行核對": "__YES__", "符合我的條件": "__YES__",
                             "納入名單": "__NO__", "追蹤進度": "已收藏", "去重鍵": "legacy/key"})
        changed = dict(OBS, observed_at="2026-02-02T02:00:00Z", assessment="不符合",
                       reason="New role minimum exceeds documented experience", requisition="B-42")
        result = merge.plan([row], changed)
        self.assertEqual(result["page_id"], "fixture-only")
        self.assertEqual(set(result["properties"]),
                         {"條件評估", "依據與原因", merge.CHECKED, "date:最近查核:is_datetime", "雇主職缺編號"})

    def test_legacy_unknown_first_found_not_backdated(self):
        row = self.record()
        del row["properties"][merge.FIRST]
        del row["properties"]["去重鍵"]
        result = merge.plan([row], OBS)
        self.assertEqual(set(result["properties"]), {"去重鍵"})

    def test_ambiguous_conflicting_and_stale_matches_block_writes(self):
        for rows, obs in [
            ([self.record(), self.record()], OBS),
            ([self.record(**{"雇主職缺編號": "old"})], dict(OBS, requisition="new")),
            ([self.record()], dict(OBS, url="https://careers.example.test/new")),
            ([self.record(**{merge.CHECKED: "2026-02-01"})], OBS),
            ([self.record(**{merge.CHECKED: "2026-01-01T03:00:00Z"})], OBS),
        ]:
            with self.subTest(rows=rows, obs=obs), self.assertRaises(ValueError):
                merge.plan(rows, obs)

    def test_distinct_requisitions_and_job_parameters_survive(self):
        row = self.record(**{"雇主職缺編號": "A"})
        result = merge.plan([row], dict(OBS, requisition="B", url="https://careers.example.test/roles?job=43",
                                            link_evidence=dict(OBS["link_evidence"], final_url="https://careers.example.test/roles?job=43")))
        self.assertEqual(result["action"], "create")
        self.assertIn("job=43", result["properties"]["職缺連結"])
        self.assertNotIn("utm_", row["properties"]["職缺連結"])
        self.assertIn("#/jobs/B", merge.job_url("https://careers.example.test/#/jobs/B"))

    def test_unconfirmed_cannot_be_ai_match(self):
        for vacancy in ("待查證", "已關閉"):
            with self.assertRaises(ValueError):
                merge.plan([], dict(OBS, vacancy=vacancy, assessment="符合條件"))




class WorkflowContractTest(unittest.TestCase):
    def test_all_listings_board_and_detail_expose_job_url(self):
        for view in BLUEPRINT["views"]:
            if view["source"] == "jobs" and view["type"] != "chart":
                self.assertIn('SHOW "國家", "職位", "公司", "來源連結"', view["configure"])
        sections = BLUEPRINT["rowLayout"]["main"][1]["sections"]
        self.assertIn("來源連結", [p["property"] for s in sections for p in s["properties"]])
        direct = merge.plan([], OBS, schema=EXISTING_SCHEMA)["properties"]
        self.assertNotIn("職缺連結", direct)
        self.assertEqual(direct["來源連結"], OBS["link_evidence"]["final_url"])
        self.assertEqual(direct["核實狀態"], "雇主平台仍刊登")

    def test_new_jobs_need_observed_individual_postings(self):
        for url in ("", "https://careers.example.test/", "https://careers.example.test/en-US/jobs",
                    "https://careers.example.test/careers/search?q=engineer"):
            evidence = dict(OBS["link_evidence"], final_url=url)
            with self.subTest(url=url), self.assertRaises(ValueError):
                merge.plan([], dict(OBS, url=url, link_evidence=evidence))
        for evidence in [None, dict(OBS["link_evidence"], kind="aggregator"),
                         dict(OBS["link_evidence"], posting_title="Other engineer"),
                         dict(OBS["link_evidence"], final_url="https://careers.example.test/search")]:
            with self.assertRaises(ValueError):
                merge.plan([], dict(OBS, link_evidence=evidence))
        with self.assertRaises(ValueError):
            merge.plan([], dict(OBS, run_started_at="2026-06-01T00:00:00Z"))

    def test_existing_schema_roundtrip_preserves_identity_and_user_fields(self):
        obs = dict(OBS, assessment="符合條件", requisition="REQ-42")
        props = merge.plan([], obs, schema=EXISTING_SCHEMA)["properties"]
        self.assertEqual(props["職位"], obs["title"])
        self.assertEqual(props["追蹤狀態"], "未檢視")
        for key in ("國家", "地區", "判斷依據", "職缺編號", "date:最後核實:start", "date:最後核實:is_datetime"):
            self.assertIn(key, props)
        props.update({"追蹤狀態": "優先評估", "備註": "manual note", "最近執行": ["run-id"],
                      "已自行核對": "__YES__", "符合我的條件": "__YES__", "要求年資": 2, "符合度": 80})
        row = {"page_id": "old", "properties": props}
        self.assertEqual(merge.plan([row], obs, schema=EXISTING_SCHEMA)["action"], "skip")
        later = dict(obs, observed_at="2026-02-01T01:00:00Z", reason="New evidence")
        result = merge.plan([row], later, schema=EXISTING_SCHEMA)
        self.assertEqual(result["page_id"], "old")
        self.assertEqual(set(result["properties"]), {"判斷依據", "date:最後核實:start", "date:最後核實:is_datetime"})

    def test_existing_schema_recheck_open_closed_unconfirmed(self):
        obs = dict(OBS, assessment="符合條件", requisition="REQ-42")
        props = merge.plan([], obs, schema=EXISTING_SCHEMA)["properties"]
        row = {"page_id": "id", "properties": props}
        target, = recheck.prepare([row], ["id"], schema=EXISTING_SCHEMA)
        self.assertEqual(target["title"], props["職位"])
        self.assertEqual(target["requisition"], "REQ-42")
        self.assertEqual(target["hold"], {"核實狀態": "待確認現況"})
        self.assertEqual(target["previous"]["判斷依據"], obs["reason"])
        self.assertEqual(target["previous"]["date:最後核實:start"], props["date:最後核實:start"])
        start = "2026-02-01T00:00:00Z"
        attempt = dict(requested_url=props["來源連結"], attempted_at="2026-02-01T00:30:00Z",
                       reason="Current observed evidence")
        with self.assertRaises(ValueError):
            recheck.resolve(target, start, dict(attempt, outcome="unconfirmed"))
        opened = recheck.resolve(target, start, dict(attempt, outcome="open", link_evidence=obs["link_evidence"],
                                                     open_signal="application_available"), schema=EXISTING_SCHEMA)
        self.assertEqual(opened["properties"], {"核實狀態": "雇主平台仍刊登", "來源連結": props["來源連結"],
                         "date:最後核實:start": "2026-02-01T00:30:00+00:00", "date:最後核實:is_datetime": 1})
        closed = recheck.resolve(target, start, dict(attempt, outcome="closed", final_url=props["來源連結"],
                                                     http_status=410), schema=EXISTING_SCHEMA)
        self.assertEqual(closed["properties"]["核實狀態"], "已下架")
        self.assertEqual(set(closed["properties"]), {"核實狀態", "date:最後核實:start", "date:最後核實:is_datetime",
                                                    "date:下架確認:start", "date:下架確認:is_datetime"})
        unknown = recheck.resolve(target, start, dict(attempt, outcome="unconfirmed"), schema=EXISTING_SCHEMA)
        self.assertEqual(unknown["properties"], {"核實狀態": "待確認現況"})
        self.assertEqual({**props, **unknown["properties"]}["date:最後核實:start"], props["date:最後核實:start"])

    def test_schema_rejects_missing_ambiguous_wrong_or_unverified_bindings(self):
        missing = dict(EXISTING_SCHEMA)
        del missing["判斷依據"]
        ambiguous = dict(EXISTING_SCHEMA, 職缺="title")
        for schema in [missing, ambiguous, dict(EXISTING_SCHEMA, 最後核實="text"),
                       dict(EXISTING_SCHEMA, 核實狀態={"type": "select", "options": ["開放"]})]:
            with self.assertRaises(ValueError):
                merge.plan([], OBS, schema=schema)
        out = merge.plan([], OBS, schema=ambiguous, field_map={"職缺": "職位"})
        self.assertIn("職位", out["properties"])
        with self.assertRaises(ValueError):
            merge.plan([], OBS, "來源連結", "核實狀態")
        with self.assertRaises(ValueError):
            merge.plan([], OBS, schema=EXISTING_SCHEMA, field_map={"地點": "公司"})
        with self.assertRaises(ValueError):
            merge.plan([], OBS, schema=EXISTING_SCHEMA, field_map={"依據與原因": "備註"})

    def test_navigation_rejects_self_alias_and_redundant_source_only(self):
        identity = "aabbccdd-1234-5678-9012-abcdef012345"
        link = lambda kind, target, label: {"kind": kind, "target": target, "label": label}
        check = lambda links: setup_calls.check_navigation([{"id": identity, "title": "全部職缺", "links": links}])
        for kind in ("page", "database", "mention", "link", "inline"):
            with self.assertRaises(ValueError):
                check([link(kind, "https://www.notion.so/Job-Watch-" + identity.replace("-", "") + "?pvs=1", "link")])
        inline = dict(link("inline", "linked-view-block", "全部職缺"), source_database_id="jobs-source-db")
        check([inline, link("page", "different-page", "全部職缺")])
        with self.assertRaises(ValueError):
            setup_calls.check_navigation([{"id": identity, "title": "執行紀錄", "owned_databases": ["runs-db"],
                                           "links": [link("database", "runs-db", "執行紀錄")]}])
        setup_calls.check_navigation([{"id": identity, "title": "執行紀錄", "owned_databases": ["runs-db"],
                                       "links": [link("database", "runs-db", "執行紀錄資料庫")]}])
        with self.assertRaises(ValueError):
            check([inline, link("database", "jobs-source-db", "全部職缺")])
        with self.assertRaises(ValueError):
            setup_calls.build_calls({"fresh_build": True, "home": identity,
                                     "pages": {"待核對": identity.replace("-", "")}})

    def test_two_input_modes_share_one_record_and_preserve_conflicts(self):
        views = [v for v in BLUEPRINT["views"] if v["source"] == "preferences" and v.get("panel") == "偏好設定"]
        self.assertEqual([(v["place"], v["type"]) for v in views], [("home", "table")] * 3)
        self.assertIn("目標職務", views[0]["configure"])
        self.assertIn("文字偏好", views[1]["configure"])
        self.assertIn('"文字偏好" RICH_TEXT', BLUEPRINT["preferences"]["schema"])
        props = {"搜尋地區": "台灣", "文字偏好": "  想找後端，也考慮日本。\n"}
        proposed = [{"field": "目標職務", "value": "後端"}, {"field": "搜尋地區", "value": "台灣、日本"}]
        result = preferences.reconcile(props, proposed)
        self.assertEqual(result["original_prose"], props["文字偏好"])
        self.assertEqual(result["effective"], {"搜尋地區": "台灣", "目標職務": "後端"})
        self.assertEqual(result["unresolved"], proposed[1:])
        self.assertNotIn("目標職務", props)

    def test_recheck_visits_all_positive_rows_and_holds_until_fresh_evidence(self):
        props = merge.plan([], dict(OBS, assessment="符合條件"))["properties"]
        rows = [{"page_id": "first", "properties": props},
                {"page_id": "manual", "properties": dict(props, 條件評估="不符合",
                                                         已自行核對="__YES__", 符合我的條件="__YES__")},
                {"page_id": "recover", "properties": dict(props, 職缺狀態="待查證")},
                {"page_id": "outside", "properties": dict(props, 納入名單="__NO__")}]
        targets = recheck.prepare(rows, ["first", "manual"])
        self.assertEqual([r["page_id"] for r in targets], ["first", "manual", "recover"])
        self.assertTrue(all(r["hold"] == {"職缺狀態": "待查證"} for r in targets))
        with self.assertRaises(ValueError):
            recheck.prepare(rows, ["first", "missing-from-pagination"])
        start = "2026-02-01T00:00:00Z"
        result = dict(attempted_at="2026-02-01T00:10:00Z", requested_url=props["職缺連結"],
                      final_url=props["職缺連結"], reason="Observed employer status")
        opened = recheck.resolve(targets[0], start, dict(result, outcome="open", link_evidence=OBS["link_evidence"],
                                                         open_signal="application_available"))
        self.assertEqual(opened["properties"]["職缺狀態"], "開放")
        closed = recheck.resolve(targets[1], start, dict(result, outcome="closed", http_status=410))
        self.assertEqual(closed["properties"]["職缺狀態"], "已關閉")
        self.assertIn(merge.CLOSED, closed["properties"])
        self.assertNotIn("符合我的條件", closed["properties"])
        failure = recheck.resolve(targets[2], start, dict(result, outcome="unconfirmed", reason="Access denied"))
        self.assertEqual(failure["properties"], {"職缺狀態": "待查證"})
        self.assertTrue(recheck.audit(targets, [opened, closed, failure])["partial"])
        with self.assertRaises(ValueError):
            recheck.audit(targets, [opened, closed])
        for invalid in [dict(result, outcome="closed", http_status=403),
                        dict(result, outcome="closed", http_status=404, final_url="https://careers.example.test/"),
                        dict(result, outcome="open", attempted_at=OBS["observed_at"])]:
            with self.assertRaises(ValueError):
                recheck.resolve(targets[0], start, invalid)

    def test_recent_closures_use_observed_date_and_keep_history(self):
        view, = [v for v in BLUEPRINT["views"] if v["name"] == "最近下架"]
        for clause in ['FILTER "核實狀態" = "已下架"', 'FILTER "下架確認" >= "{closed_since}"',
                       'SORT BY "下架確認" DESC']:
            self.assertIn(clause, view["configure"])
        obs = dict(OBS, vacancy="已關閉", assessment="不符合", closure_evidence="Posting states position filled")
        props = merge.plan([], obs)["properties"]
        self.assertEqual(props[merge.CLOSED], props[merge.CHECKED])
        row = {"page_id": "closed-role", "properties": props}
        later = dict(obs, observed_at="2026-02-01T02:00:00Z")
        self.assertNotIn(merge.CLOSED, merge.plan([row], later)["properties"])
        with self.assertRaises(ValueError):
            merge.plan([], dict(obs, closure_evidence=""))


if __name__ == "__main__":
    unittest.main()
