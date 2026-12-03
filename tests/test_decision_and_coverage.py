import json
import sys
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "plugins" / "job-watch" / "skills" / "job-watch"
sys.path.insert(0, str(SKILL / "scripts"))
import decision
import merge
import run_report


LINK = "https://careers.example.test/job/42"
START = "2026-03-10T08:00:00Z"
CHECK = "2026-03-10T08:12:00Z"
END = "2026-03-10T09:00:00Z"


def term(text, **extra):
    return {"quote": text, "url": LINK, **extra}


def observation():
    return dict(country="TW", title="Backend Engineer", employer="Fixture", location="Taipei", url=LINK,
                vacancy="開放", assessment="待核對", reason="Confirm hiring terms", observed_at=CHECK,
                run_started_at=START, in_scope=True, open_signal="application_available",
                link_evidence={"kind": "employer", "final_url": LINK, "employer": "Fixture",
                               "posting_title": "Backend Engineer"})


class DecisionTest(unittest.TestCase):
    def test_merge_adds_duty_hard_preferred_and_exact_terms_without_touching_tracking(self):
        obs = observation()
        original = merge.plan([], obs)["properties"]
        original.update({"追蹤進度": "已收藏", "個人筆記": "personal note", "已自行核對": "__YES__"})
        payload = dict(requirements=[dict(term("Build the API"), weight="duty"),
                                     dict(term("Two years of engineering"), weight="required"),
                                     dict(term("PhD preferred"), weight="preferred")],
                       fit={"matched": ["Built APIs"], "gaps": ["Permission to work unconfirmed"],
                            "next_action": "Check eligibility", "priority": "一般"},
                       terms={"work_rights": term("Must have work authorization"), "level": term("Mid-level"),
                              "employment": term("Full-time"), "start": term("Start in September"),
                              "work_mode": term("Hybrid, two office days"),
                              "pay": term("NT$70,000 to NT$90,000 / month", currency="TWD", period="month",
                                          period_wording="/ month")},
                       start_fit={"status": "待確認", "reason": "No confirmed availability"})
        row = {"page_id": "existing", "properties": original}
        out = merge.plan([row], dict(obs, decision=payload))
        self.assertEqual(out["action"], "update")
        patch = out["properties"]
        self.assertEqual(out["decision_evidence"]["work_rights"]["observed_at"], "2026-03-10T08:12:00+00:00")
        self.assertIn("加分：PhD preferred", patch["要求摘要"])
        self.assertIn("必要：Two years", patch["要求摘要"])
        self.assertEqual(patch["工作資格原文"], "Must have work authorization\n" + LINK)
        self.assertEqual(patch["薪資資訊"], "NT$70,000 to NT$90,000 / month\n" + LINK)
        self.assertEqual(patch["建議下一步"], "Check eligibility")
        self.assertTrue({"首次發現", "追蹤進度", "個人筆記", "已自行核對", merge.CHECKED}.isdisjoint(patch))
        row["properties"].update(patch)
        self.assertEqual(merge.plan([row], dict(obs, decision=payload))["action"], "skip")

    def test_date_precision_and_missing_terms_preserve_earlier_evidence(self):
        original = {"date:截止日期:start": "2026-05-09", "截止依據": "May 9, 2026\n" + LINK, "工作方式": "Hybrid"}
        patch, unresolved = decision.build({"terms": {"posted": term("2026年3月4日"), "closing": term("May 7"),
                                                      "work_mode": None}}, LINK, original)
        self.assertEqual(patch["date:刊登日期:start"], "2026-03-04")
        self.assertEqual(patch["date:刊登日期:is_datetime"], 0)
        self.assertNotIn("date:截止日期:start", patch)
        self.assertNotIn("截止依據", patch)
        self.assertNotIn("工作方式", patch)
        self.assertEqual(unresolved["截止日期"]["observed"], "May 7")
        for ambiguous in ["May 7", "04/05/2026", "open until filled", "2026-02-30", ""]:
            self.assertIsNone(decision.exact_date(ambiguous))
        self.assertEqual(decision.exact_date("07 May 2026"), "2026-05-07")

    def test_provenance_start_basis_and_existing_schema(self):
        with self.assertRaises(ValueError):
            decision.build({"terms": {"employment": {"quote": "Full time", "url": "https://other.test/jobs"}}}, LINK, {})
        with self.assertRaises(ValueError):
            decision.build({"start_fit": {"status": "符合", "reason": "Assumed available"}}, LINK, {})
        patch, gaps = decision.build({"terms": {"pay": term("$75,000", currency="USD", period="year"),
                                                 "work_mode": term("On-site")}}, LINK, {"薪資資訊": "USD 70,000/year"},
                                     schema={"薪資資訊": "text"})
        self.assertIn("$75,000", patch["薪資資訊"])
        self.assertIn("計薪週期未確認", patch["薪資資訊"])
        self.assertNotIn("USD", patch["薪資資訊"])
        self.assertEqual(gaps["薪資資訊"]["previously_saved"], "USD 70,000/year")
        self.assertIn("工作方式", gaps)
        with self.assertRaises(ValueError):
            decision.build({}, LINK, {}, {"備註": "text"}, {"要求摘要": "備註"})
        with self.assertRaises(ValueError):
            decision.build({}, LINK, {}, {"刊登日期": "text"})

    def test_partial_pay_keeps_literal_source_without_inventing_a_rate(self):
        for literal, unknown_range in [("Negotiable", "金額範圍未揭露"), ("面議", "金額範圍未揭露"),
                                       ("Above 40K TWD", "完整薪資區間未確認")]:
            pay = term(literal, currency="TWD" if "TWD" in literal else "")
            patch, gaps = decision.build({"terms": {"pay": pay}}, LINK, {})
            saved = patch["薪資資訊"]
            self.assertTrue(saved.startswith(literal + "\n"))
            self.assertTrue(saved.endswith(LINK))
            self.assertIn(unknown_range, saved)
            self.assertIn("計薪週期未確認", saved)
            self.assertNotRegex(saved, r"月薪|年薪|每月|每年|monthly|annual")
            self.assertEqual(gaps["薪資資訊"]["observed"], literal)
        patch, gaps = decision.build({"terms": {"pay": None}}, LINK, {"薪資資訊": "Verified figure"})
        self.assertEqual((patch, gaps), ({}, {}))

    def test_detail_fields_add_no_home_columns(self):
        blueprint = json.loads((SKILL / "references" / "notion.json").read_text())
        for name in decision.FIELDS_TYPES:
            self.assertIn('"' + name + '"', blueprint["jobs"]["schema"])
        home = [view for view in blueprint["views"] if view["place"] == "home" and view["source"] == "jobs"]
        self.assertEqual([view["name"] for view in home], ["職缺總覽", "最新找到", "最近下架"])
        for view in home:
            self.assertNotIn("薪資資訊", view["configure"])
        queue = next(view for view in blueprint["views"] if view["place"] == "符合條件")
        self.assertIn("建議下一步", queue["configure"])


class CoverageTest(unittest.TestCase):
    def setUp(self):
        self.plan = run_report.markets(["Taiwan"], ["Japan", "Korea"], 1, 0)
        self.attempts = [{"market": name, "source_url": "https://careers.example.test/jobs",
                          "outcome": "checked_no_hits" if name == "Japan" else "postings_read",
                          "evidence": "Employer careers listing read"} for name in ("Taiwan", "Japan")]
        self.facts = {"vacancy": "open", "direct_url": LINK, "level": "mid"}
        self.rules = {"roles": ["backend"]}
        self.prior = {"run_id": "previous", "jobs": {"job": {"facts": self.facts, "verified_at": START,
                        "ai_fit": "符合條件", "qualified": True, "match_rules": self.rules}}, "match_rules": self.rules}
        self.row = {"market_tier": "primary", "included": True, "effective": "符合條件", "verified_this_run": True,
                    "evaluated_this_run": True, "facts": self.facts, "ai_fit": "符合條件",
                    "receipt": {"run_id": "current", "observed_at": CHECK, "url": LINK, "vacancy": "open"}}

    def finish(self, **changes):
        args = dict(run_id="current", started_at=START, finished_at=END, plan=self.plan,
                    attempts=self.attempts, jobs={"job": self.row}, baseline=self.prior, match_rules=self.rules,
                    inventory_complete=True, quiet_on_no_change=True)
        args.update(changes)
        return run_report.finish(**args)

    def test_rotation_and_separate_verified_coverage(self):
        self.assertEqual(self.plan["exploratory"], ["Japan"])
        self.assertEqual(run_report.markets(["Taiwan"], ["Japan", "Korea"], 1, self.plan["next_cursor"])
                         ["exploratory"], ["Korea"])
        self.assertEqual(run_report.markets(["Taiwan"], [])["exploratory"], [])
        with self.assertRaises(ValueError):
            run_report.markets(["Taiwan"], ["Taiwan"])
        result = self.finish()
        self.assertEqual(result["properties"]["嘗試來源數"], 1)
        self.assertEqual(result["properties"]["核實來源數"], 1)
        self.assertEqual(result["history"]["coverage"]["exploratory"]["Japan"]["verified"], 1)
        self.assertFalse(result["notify"])
        self.assertEqual(result["properties"]["基準執行"], "previous")

    def test_source_rules_and_mixed_changes_have_distinct_bases(self):
        new_facts = dict(self.facts, level="senior")
        source = self.finish(jobs={"job": dict(self.row, facts=new_facts)})
        self.assertEqual(source["properties"]["來源異動數"], 1)
        self.assertEqual(source["properties"]["偏好異動數"], 0)
        self.assertEqual(source["history"]["change_details"]["job"]["previous_facts"], self.facts)
        updated = dict(self.row, ai_fit="不符合", effective="不符合")
        rules = {"roles": ["frontend"]}
        prefs = self.finish(jobs={"job": updated}, match_rules=rules)
        self.assertEqual(prefs["properties"]["偏好異動數"], 1)
        mixed = self.finish(jobs={"job": dict(updated, facts=new_facts)}, match_rules=rules)
        self.assertEqual(mixed["history"]["changes"]["mixed"], ["job"])
        self.assertEqual(mixed["properties"]["偏好異動數"], 0)
        self.assertTrue(mixed["notify"])

    def test_new_evidence_fields_and_reassessment_do_not_fabricate_employer_change(self):
        current = dict(self.row, ai_fit="待核對", effective="待核對",
                       facts=dict(self.facts, essential_tool="Employer explicitly requires it"))
        revised = self.finish(jobs={"job": current}, match_rules={**self.rules, "通知偏好": "silent"})
        self.assertIsNone(revised["properties"]["來源異動數"])
        self.assertIn("來源基準不足", revised["properties"]["涵蓋缺口"])
        self.assertIn("無法比較", revised["properties"]["涵蓋缺口"])
        self.assertNotIn("無已知缺口", revised["properties"]["涵蓋缺口"])
        self.assertFalse(revised["partial"])
        self.assertEqual(revised["properties"]["新增符合數"], 0)
        self.assertEqual(revised["history"]["changes"]["data_completed"], ["job"])
        self.assertEqual(revised["history"]["changes"]["assessment_corrected"], ["job"])
        self.assertEqual(revised["history"]["change_details"]["job"]["first_verified_fields"], ["essential_tool"])
        self.assertFalse(revised["history"]["matching_rules_changed"])
        self.assertTrue(revised["notify"])
        no_basis = dict(self.prior, jobs={"job": {"ai_fit": "符合條件", "qualified": True, "match_rules": self.rules}})
        first_check = self.finish(baseline=no_basis, jobs={"job": current})
        self.assertIsNone(first_check["properties"]["來源異動數"])
        self.assertEqual(first_check["history"]["changes"]["added"], [])
        self.assertEqual(first_check["history"]["changes"]["employer_changed"], [])

    def test_partial_field_evidence_does_not_erase_a_verified_term(self):
        prior = dict(self.prior, jobs={"job": dict(self.prior["jobs"]["job"],
                                                  facts=dict(self.facts, pay="USD 75k/year"))})
        current = dict(self.row, facts=dict(self.facts, pay=None))
        result = self.finish(baseline=prior, jobs={"job": current})
        self.assertEqual(result["properties"]["來源異動數"], 0)
        self.assertEqual(result["next_baseline"]["jobs"]["job"]["facts"]["pay"], "USD 75k/year")

    def test_failed_checks_preserve_verified_facts_and_report_gaps(self):
        current = dict(self.row, effective="待核對", ai_fit="待核對", verified_this_run=False)
        attempts = [dict(self.attempts[0], outcome="inaccessible", reason="Employer page unavailable")]
        result = self.finish(jobs={"job": current}, attempts=attempts, invalidated_ids=["job"])
        self.assertTrue(result["partial"])
        self.assertTrue(result["notify"])
        self.assertEqual(result["properties"]["目前符合數"], 0)
        self.assertIsNone(result["properties"]["來源異動數"])
        self.assertEqual(result["next_baseline"]["jobs"]["job"]["facts"], self.facts)
        self.assertEqual(result["next_baseline"]["jobs"]["job"]["verified_at"], START)
        self.assertIn("本輪尚未檢查來源", result["properties"]["涵蓋缺口"])
        self.assertEqual(result["history"]["changes"]["unresolved_attribution"], ["job"])

    def test_missing_row_new_inventory_and_retry_safety(self):
        result = self.finish(jobs={})
        self.assertTrue(result["partial"])
        self.assertEqual(result["next_baseline"]["jobs"], self.prior["jobs"])
        initial = self.finish(baseline={}, jobs={"historical": self.row, "new": dict(self.row, discovered_this_run=True)})
        self.assertEqual(initial["properties"]["新增符合數"], 1)
        self.assertEqual(initial["history"]["changes"]["added"], ["new"])
        with self.assertRaises(ValueError):
            self.finish(inventory_complete=False)
        with self.assertRaises(ValueError):
            self.finish(baseline=initial["next_baseline"])
        with self.assertRaises(ValueError):
            self.finish(jobs={"job": dict(self.row, verified_this_run=False)})
        with self.assertRaises(ValueError):
            self.finish(jobs={"job": dict(self.row, receipt=dict(self.row["receipt"], observed_at="2025-01-01T00:00:00Z"))})

    def test_exploratory_rows_do_not_inflate_primary_kpis(self):
        extra = dict(self.row, market_tier="exploratory", discovered_this_run=True)
        out = self.finish(jobs={"job": self.row, "another": extra})
        self.assertEqual(out["properties"]["目前符合數"], 1)
        self.assertEqual(out["properties"]["新增符合數"], 0)
        self.assertEqual(out["history"]["qualified_by_market_tier"], {"primary": 1, "exploratory": 1})
        obs = dict(observation(), eligible_markets=["Japan"])
        props = merge.plan([], obs, market_scope=self.plan)["properties"]
        self.assertEqual(props["市場類別"], "探索")
        discovered = merge.plan([], dict(obs, discovery_url="https://discovery.example.test/result"), market_scope=self.plan)
        self.assertEqual(discovered["properties"]["職缺連結"], LINK)
        extra = dict(extra, discovery=discovered["discovery"])
        history = self.finish(jobs={"job": self.row, "another": extra})["history"]
        self.assertEqual(history["discovery"]["another"]["direct_url"], LINK)
        self.assertNotEqual(history["discovery"]["another"]["discovery_url"], LINK)
        row = {"page_id": "saved", "properties": props}
        mixed = dict(obs, eligible_markets=["Japan", "Taiwan"])
        preserved = merge.plan([row], mixed, market_scope=self.plan)
        self.assertEqual(preserved["action"], "skip")
        self.assertIn("市場類別", preserved["decision_gaps"])
        changed = merge.plan([row], mixed, market_scope=self.plan, reclassify_market=True)
        self.assertEqual(changed["properties"], {"市場類別": "主要"})
        blueprint = json.loads((SKILL / "references" / "notion.json").read_text())
        for view in blueprint["views"]:
            if view["source"] == "jobs" and view["place"] in {"home", "符合條件", "待核對", "不符合"}:
                self.assertIn('FILTER "市場類別" = "主要"', view["configure"])
        self.assertIn('FILTER "市場類別" = "探索"', blueprint["optionalExploratoryView"]["configure"])

    def test_existing_run_schema_maps_only_confirmed_additive_fields(self):
        result = self.finish(schema={"Confirmed sources": "number"}, field_map={"核實來源數": "Confirmed sources"})
        self.assertEqual(result["properties"], {"Confirmed sources": 1})
        self.assertIn("新增符合數", result["unavailable_run_fields"])
        self.assertEqual(result["history"]["run_totals"]["目前符合數"], 1)
        with self.assertRaises(ValueError):
            self.finish(schema={"目前符合數": "text"})
