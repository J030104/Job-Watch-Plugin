import copy
import json
import re
import sqlite3
import sys
import unittest
from pathlib import Path
SKILL=Path(__file__).resolve().parents[1]/"plugins/job-watch/skills/job-watch"
sys.path.insert(0,str(SKILL/"scripts"))
import setup_calls as setup
import preferences
import metrics
import space_calls
import space_render
import space_state
B=setup.BLUEPRINT

def simulate(chart_mode=None):
    state={"fresh_build":True,"private_verified":True}
    if chart_mode:state["chart_mode"]=chart_mode
    calls=[]
    for index in range(100):
        pending=setup.build_calls(state)
        if not pending:return state,calls
        op,=pending; calls.append(op); a=op["arguments"]; tool=op["tool"]
        if tool=="notion_create_pages" and not state.get("home"):
            state["home"]="home-fixture"
        elif tool=="notion_create_pages" and a.get("parent",{}).get("page_id"):
            for p in a["pages"]:state.setdefault("pages",{})[p["properties"]["title"]]="page-"+p["properties"]["title"]
        elif tool=="notion_create_database":
            key=next(k for k in ("jobs","runs","preferences","overview") if B[k]["title"]==a["title"])
            state.setdefault("databases",{})[key]={"id":key+"-db","source":key+"-source","default_view":key+"-default"}
        elif tool=="query_data_sources":
            key="overview" if a["data"]["data_source_url"]=="overview-source" else "preference"
            state[key+"_row_missing_confirmed"]=True
        elif tool=="notion_create_pages":
            key="overview" if a["parent"]["data_source_id"]=="overview-source" else "preference"
            state[key+"_row"]=key+"-row"
        elif tool=="notion_update_data_source":
            if "page_layout" in a:state["layout_saved"]=True
            else:
                key="jobs" if a["data_source_id"]=="jobs-source" else "runs"
                state.setdefault("relations_saved",{})[key]=True
        elif tool in ("notion_create_view","notion_update_view"):
            v=next(v for v in setup.views_for(state) if not state.get("views",{}).get(v["key"]))
            state.setdefault("views",{})[v["key"]]="view-"+str(index)
            if v["place"] not in state["databases"]:
                panel=v.get("panel"); block=state.get("panels",{}).get(panel) if panel else None
                block=block or "block-"+str(index)
                state.setdefault("view_blocks",{})[v["key"]]=block
                if panel:state.setdefault("panels",{})[panel]=block
        else:raise AssertionError(op)
    raise AssertionError("Setup failed to converge")

class NativeContractTest(unittest.TestCase):
    def test_setup_resume_parentage_and_idempotency(self):
        state,calls=simulate()
        self.assertFalse(calls[0]["arguments"]["pages"][0]["full_width"])
        pages=next(c for c in calls if c["tool"]=="notion_create_pages" and c["arguments"].get("parent",{}).get("page_id"))
        self.assertEqual([p["properties"]["title"] for p in pages["arguments"]["pages"]],B["children"])
        for c in calls:
            if c["tool"]=="notion_create_database":
                self.assertEqual(c["arguments"]["parent"]["page_id"],
                                 "page-執行紀錄" if c["arguments"]["title"]==B["runs"]["title"] else "page-全部職缺")
        self.assertEqual(setup.build_calls(state),[])
        self.assertEqual(state["view_blocks"]["home/表格設定"],state["view_blocks"]["home/文字描述"])
        self.assertEqual(state["view_blocks"]["home/表格設定"],state["view_blocks"]["home/市場與門檻"])
        self.assertNotEqual(state["view_blocks"]["全部職缺/全部職缺"],state["view_blocks"]["全部職缺/我的追蹤"])
        with self.assertRaises(ValueError):setup.build_calls({"fresh_build":True,"home":"h"})
    def test_fallback_counts_are_native_relational_formulas(self):
        state,calls=simulate("unavailable")
        self.assertFalse(any(c["arguments"].get("type")=="chart" for c in calls))
        overview=next(c["arguments"] for c in calls if c["tool"]=="notion_create_database" and c["arguments"]["title"]==B["overview"]["title"])
        self.assertIn("RELATION('jobs-source', DUAL '總覽統計')",overview["schema"])
        for category in space_render.CATEGORIES:self.assertIn('"'+category+'" FORMULA',overview["schema"])
        self.assertIn('current.prop("納入名單")',overview["schema"])
        self.assertIn('current.prop("市場類別") == "主要"',overview["schema"])
        self.assertEqual(setup.build_calls(state),[])
    def test_exact_tag_assembly_and_unknown_edits_are_preserved(self):
        state,_=simulate()
        state["pages"]={n:format(i+100,"032x") for i,n in enumerate(B["children"])}
        state["view_blocks"]={k:format(i+200,"032x") for i,k in enumerate(state["view_blocks"])}
        def tag(kind,key,title=""):return '<'+kind+' url="https://example.test/'+key+'">'+title+'</'+kind+'>'
        tags=[tag("page",state["pages"][n],n) for n in B["children"]]
        tags += [tag("database",state["view_blocks"][k]) for k in ["home/職缺總覽","home/最新找到","home/最近下架","home/表格設定"]]
        state.update(page="home",body="\n\n".join(reversed(tags)))
        result=setup.arrange(state)
        self.assertFalse(result["arguments"]["allow_deleting_content"])
        text=result["arguments"]["content"]
        headings=["## 最新找到","## 最近下架","## 偏好設定","## 職缺清單"]
        self.assertEqual([text.index(h) for h in headings],sorted(text.index(h) for h in headings))
        self.assertCountEqual([m[0] for m in setup.TAG.finditer(text)],tags)
        with self.assertRaises(ValueError):setup.arrange(dict(state,body=state["body"]+"\nMy manual note"))
        with self.assertRaises(ValueError):setup.arrange(dict(state,body=state["body"]+"\n"+tags[0]))
    def test_view_semantics_and_grouped_details(self):
        for label in ["待核對","不符合"]:
            v=next(v for v in B["views"] if v["place"]==label)
            self.assertEqual(v["type"],"list")
        board=next(v for v in B["views"] if v["name"]=="我的追蹤")
        for clause in ['FILTER "納入名單" = TRUE','FILTER "目前分類" != "不符合"',
                       'GROUP BY "追蹤狀態" HIDE EMPTY','CARD LAYOUT compact','SORT BY "首次發現" DESC']:
            self.assertIn(clause,board["configure"])
        sections=B["rowLayout"]["main"][1]["sections"]
        self.assertEqual([x["name"] for x in sections],["重點與下一步","核對與追蹤","工作條件","日期與證據"])
        props=[p for section in sections for p in section["properties"]]
        self.assertIn({"property":"去重鍵","visibility":"hide"},props)
        for v in B["views"]:
            if v["source"]=="jobs" and v["type"]!="chart":
                self.assertIn('SHOW "國家", "職位", "公司", "來源連結"',v["configure"])
                self.assertNotIn("去重鍵",v["configure"])
    def test_classification_truth_table_matches_space(self):
        expression=re.search(r"FORMULA\('(.+?)'\)",B["jobs"]["schema"]).group(1)
        db=sqlite3.connect(":memory:"); self.addCleanup(db.close)
        db.create_function("if",3,lambda yes,a,b:a if yes else b)
        db.create_function("empty",1,lambda v:not v)
        for ai in space_render.CATEGORIES:
            for reviewed in [False,True]:
                for positive in [False,True]:
                    for status,canonical in [("官方仍刊登","開放"),("雇主平台仍刊登","開放"),("待確認現況","待查證"),("已下架","已關閉"),("","")]:
                        for url in ["","https://careers.example.test/job/42"]:
                            p={"核實狀態":status,"來源連結":url,"條件評估":ai,"已自行核對":reviewed,"符合我的條件":positive}
                            db.create_function("prop",1,p.__getitem__)
                            actual=db.execute("SELECT "+expression).fetchone()[0]
                            expected=space_render.effective({**p,"職缺狀態":canonical,"職缺連結":url})
                            self.assertEqual(actual,expected)

class NumericContractTest(unittest.TestCase):
    def test_zero_fraction_and_prose_conflict(self):
        p={"最高要求年資":0,"最低符合度":7.5,"文字偏好":"只接受新鮮人。"}
        result=preferences.reconcile(p,[{"field":"最高要求年資","value":2}])
        self.assertEqual(result["effective"]["最高要求年資"],0)
        self.assertEqual(result["original_prose"],p["文字偏好"])
        self.assertEqual(len(result["unresolved"]),1)
        self.assertEqual(preferences.reconcile({"最高要求年資":0.5},[])["effective"]["最高要求年資"],0.5)
    def test_invalid_numeric_controls(self):
        for value in [True,False,"3",-1,float("nan"),float("inf")]:
            with self.subTest(value=value),self.assertRaises(ValueError):
                preferences.reconcile({"最高要求年資":value},[])
        with self.assertRaises(ValueError):preferences.reconcile({"最低符合度":11},[])
    def test_evidence_and_manual_metric_ownership(self):
        url="https://careers.example.test/job/42"
        data={"score":{"value":8.5,"basis":"Required skills match","candidate_basis":"Documented project"},
              "required_years":{"value":0,"weight":"required","quote":"No work experience required","url":url}}
        schema={"符合度":"number","要求年資":"number"}
        patch,gaps,baseline=metrics.enrich(data,url,{},schema)
        self.assertEqual(patch,{"符合度":8.5,"要求年資":0})
        patch,gaps,_=metrics.enrich(data,url,{"符合度":6},schema,{"符合度":9})
        self.assertNotIn("符合度",patch); self.assertIn("符合度",gaps)
        patch,_,_=metrics.enrich(data,url,{"符合度":6},schema,{"符合度":6})
        self.assertEqual(patch["符合度"],8.5)
        bad=copy.deepcopy(data);bad["required_years"]["quote"]="Experience preferred"
        with self.assertRaises(ValueError):metrics.enrich(bad,url,{},schema)

class SpaceContractTest(unittest.TestCase):
    def record(self,index,**changes):
        p={"國別":"TW","職缺":"Role "+str(index),"公司":"Fixture","職缺連結":"https://careers.example.test/job/"+str(index),
           "職缺狀態":"開放","條件評估":"待核對","市場類別":"主要","納入名單":"__YES__",
           "已自行核對":"__NO__","符合我的條件":"__NO__","追蹤進度":"未檢視","個人筆記":"",
           "date:首次發現:start":"2026-01-01T00:00:00Z"}
        p.update(changes)
        return {"page_id":"fixture-"+str(index),"page_url":"https://pages.example.test/"+str(index),"properties":p}
    def test_space_setup_uses_actual_space_and_private_gate(self):
        calls=space_calls.build_calls({"fresh_build":True})
        self.assertEqual(calls[0]["tool"],"chatgpt_space_create_space")
        state={"fresh_build":True,"space":{"id":"space-fixture","root_page_id":"root-fixture"}}
        self.assertEqual([c["tool"] for c in space_calls.build_calls(state)],
                         ["chatgpt_space_read_page","chatgpt_space_get_page_sharing"])
        state.update(private_verified=True,creation_key="fictional-test",pages={})
        for name in space_calls.BLUEPRINT["children"]:
            c,=space_calls.build_calls(state)
            self.assertEqual(c["arguments"]["title"],name)
            self.assertEqual(c["arguments"]["parent_page_id"],"root-fixture")
            state["pages"][name]={"id":"page-"+name}
        self.assertEqual(space_calls.build_calls(state),[])
        with self.assertRaises(ValueError):space_calls.build_calls({"fresh_build":True,"space_creation_uncertain":True})

    def test_space_rejects_duplicate_or_missing_child_identities(self):
        state={"fresh_build":True,"space":{"id":"space-fixture","root_page_id":"root-fixture"},
               "private_verified":True,"creation_key":"fictional-test","pages":{}}
        names=space_calls.BLUEPRINT["children"]
        for pages in ({names[0]:{"id":"root-fixture"}},
                      {names[0]:{"id":"same"},names[1]:{"id":"same"}},
                      {names[0]:{"url":"https://pages.example.test/1"}}):
            state["pages"]=pages
            with self.assertRaises(ValueError):space_calls.build_calls(state)


    def test_native_table_widths_use_guarded_read_and_keep_other_metadata(self):
        b={"id":"table-fixture","hash":"observed-hash","markdown":"| 設定 | 值 |\n| --- | --- |\n| 規則 | long text |","metadata":{"other":"preserved"}}
        page={"content":{"blocks":[b]}}
        ops=space_render.table_layout_operations(page)
        self.assertEqual(ops,[{"op":"set_block_metadata","block_id":"table-fixture","expected_hash":"observed-hash",
                             "metadata":{"layout":"normal","tableWidths":[[130,560]]}}])
        self.assertNotIn("other",ops[0]["metadata"])
        b["metadata"].update(ops[0]["metadata"])
        self.assertEqual(space_render.table_layout_operations(page),[])

    def test_tracking_keeps_direct_source_visible_without_breaking_identity(self):
        records=[self.record(1)]
        text=space_render.tracking(records)
        self.assertIn("[來源](https://careers.example.test/job/1)",text)
        self.assertEqual(set(space_render.read_tracking(text,records)),{records[0]["page_url"]})
        records[0]["properties"]["職缺連結"]=""
        self.assertIn("來源待核對",space_render.tracking(records))

    def test_native_tables_fit_the_observed_reading_column(self):
        r=self.record(1)
        texts=[space_render.listing([r]),"| 設定 | 值 |\n| --- | --- |\n| rule | long |",
               "| 項目 | 來源事實／核對事項 |\n| --- | --- |\n| fact | long |"]
        texts += [t for t in space_render.tracking([r]).split("\n\n") if t.startswith("|")]
        for i,text in enumerate(texts):
            page={"content":{"blocks":[{"id":str(i),"hash":"observed","markdown":text}]}}
            op,=space_render.table_layout_operations(page)
            self.assertLessEqual(sum(op["metadata"]["tableWidths"][0]),700)

    def test_failed_source_check_never_revokes_negative_decisions(self):
        r=self.record(1,職缺狀態="待查證",條件評估="不符合")
        self.assertEqual(space_render.effective(r["properties"]),"不符合")
        r=self.record(2,職缺狀態="待查證",已自行核對="是",符合我的條件="否")
        self.assertEqual(space_render.effective(r["properties"]),"不符合")
        r["properties"]["符合我的條件"]="是"
        self.assertEqual(space_render.effective(r["properties"]),"待核對")
        r["properties"]["職缺狀態"]="開放"
        self.assertEqual(space_render.effective(r["properties"]),"符合條件")


    def test_rich_note_layout_survives_refresh_json_and_classification_move(self):
        cases=[("<p>first</p><p>second</p>","first\nsecond"),
               ("<p>a</p><p></p><p>b</p><p></p>","a\n\nb\n"),
               (r"<p>C:\\tools\\new\\\\cache</p>",r"C:\tools\new\\cache"),
               (r"<p>escaped \| entity &#124; literal &amp;#124;</p>","escaped | entity | literal &#124;"),
               ("<p>&lt;tag&gt;</p>","<tag>")]
        for markup,expected in cases:
            records=[self.record(1)]
            text=space_render.tracking(records).replace("| 否 | 否 |  |","| 否 | 否 | "+markup+" |",1)
            manual=space_render.read_tracking(text,records)
            self.assertEqual(manual[records[0]["page_url"]]["個人筆記"],expected)
            following=space_render.preserve_tracking(records,manual)
            following=json.loads(json.dumps(following))
            following[0]["properties"]["條件評估"]="不符合"
            self.assertNotIn("_note_cell_markup",following[0]["properties"])
            self.assertNotIn("tracking_note_markup",following[0]["properties"])
            final=space_render.tracking(following)
            self.assertIn(markup,final.split("# 其他紀錄")[1])
            again=space_render.preserve_tracking(following,space_render.read_tracking(final,following))
            self.assertEqual(again[0]["properties"]["個人筆記"],expected)
            self.assertEqual(again[0]["tracking_note_markup"],markup)

    def test_code_note_repeated_backslashes_survive_complete_pipeline(self):
        for value in [r"C:\tools\\cache",r"literal \\n and \n","actual\nnew line | <tag>"]:
            records=[self.record(1,個人筆記=value)]
            markup=space_render.note_cell(value)
            for _ in range(2):
                records=space_render.preserve_tracking(records,space_render.read_tracking(space_render.tracking(records),records))
                self.assertEqual(records[0]["properties"]["個人筆記"],value)
                self.assertEqual(records[0]["tracking_note_markup"],markup)

    def test_note_rendering_metadata_rejects_stale_or_active_markup(self):
        for markup in ['<p><img src="https://example.test/x"></p>','<pre><code><script>x</script></code></pre>',
                       '<p>![image](https://example.test/x)</p>','<p>x</p>extra']:
            with self.assertRaises(ValueError):space_render.read_note(markup)
        for count in range(5):
            image="\\"*count+"![image](https://example.test/pixel)"
            for markup in [image,"<p>"+image+"</p>"]:
                with self.assertRaises(ValueError):space_render.read_note(markup)
            code=space_render.note_cell(image)
            self.assertEqual(space_render.read_note(code),image)
        record=self.record(1,個人筆記="current")
        record["tracking_note_markup"]="<p>stale</p>"
        with self.assertRaises(ValueError):space_render.tracking([record])
        with self.assertRaises(ValueError):
            space_render.preserve_tracking([self.record(1)],{record["page_url"]:{"個人筆記":"current","_note_cell_markup":"<p>stale</p>"}})

    def test_classification_queue_uses_actual_newest_discovery_order(self):
        older=self.record(1)
        newer=self.record(2,**{"date:首次發現:start":"2026-02-01T00:00:00Z"})
        records=[older,newer]
        output=space_render.queue_listing(records)
        self.assertLess(output.index("Role 2"),output.index("Role 1"))
        self.assertEqual([r["page_id"] for r in records],["fixture-1","fixture-2"])

    def test_tracking_roundtrip_preserves_manual_inputs_and_dates(self):
        records=[self.record(1),self.record(2,條件評估="不符合",個人筆記="keep | pipe\nsecond line",追蹤進度="已收藏")]
        text=space_render.tracking(records)
        self.assertIn("# 目前追蹤\n",text);self.assertIn("# 其他紀錄\n",text)
        manual=space_render.read_tracking(text,records)
        final=space_render.preserve_tracking(records,manual)
        self.assertEqual(final[1]["properties"]["個人筆記"],"keep | pipe\nsecond line")
        self.assertEqual(final[1]["properties"]["追蹤進度"],"已收藏")
        self.assertEqual(final[0]["properties"]["date:首次發現:start"],records[0]["properties"]["date:首次發現:start"])
        with self.assertRaises(ValueError):space_render.read_tracking(text.split("# 其他紀錄")[0],records)
    def test_queues_scope_closure_gate_and_chart_share_counts(self):
        records=[self.record(1,條件評估="符合條件"),self.record(2),self.record(3,條件評估="不符合"),
                 self.record(4,條件評估="符合條件",市場類別="探索"),
                 self.record(5,職缺狀態="已關閉",已自行核對="__YES__",符合我的條件="__YES__",
                             **{"date:下架確認:start":"2026-01-03T00:00:00Z"}),
                 self.record(6,條件評估="符合條件",職缺連結="")]
        counts=space_render.summary(records)
        self.assertEqual(counts,{"符合條件":1,"待核對":2,"不符合":2})
        recent=space_render.closed_recently(records,"2026-01-05T00:00:00Z")
        self.assertEqual([r["page_id"] for r in recent],["fixture-5"])
        visual=space_render.overview_html(counts,"2026-01-05T00:00:00Z")
        self.assertIn('data-total="5"',visual);self.assertNotIn("https://",visual)
        self.assertNotIn("<script",visual)
    def test_root_order_and_real_links(self):
        pages={n:{"url":"https://pages.example.test/"+str(i)} for i,n in enumerate(space_calls.BLUEPRINT["children"])}
        blocks=space_render.root_blocks([self.record(1,個人筆記="# 其他紀錄",追蹤進度="已收藏")],pages,"2026-01-05T00:00:00Z",{"最低符合度":7,"最高要求年資":0,"文字偏好":"Original criteria."})
        headings=[b[2:] for b in blocks if b.startswith("# ")]
        self.assertEqual(headings,space_calls.BLUEPRINT["home_order"])
        self.assertEqual(blocks[0],"# 我的追蹤")
        self.assertEqual(space_render.read_note(blocks[1].splitlines()[-1].split("|")[-2].strip()),"# 其他紀錄")
        self.assertTrue(blocks[1].startswith("| 國家 | 職位 | 追蹤狀態"))
        self.assertIn("| 最高要求年資 | 0 |","\n".join(blocks))
        self.assertIn("Original criteria.",blocks)
        self.assertNotIn("表格設定與文字描述","\n".join(blocks))
        self.assertIn("原始職缺",space_render.listing([self.record(1)]))

class SpaceScopeRegressionTest(unittest.TestCase):
    def test_exploratory_new_record_never_defaults_to_primary(self):
        obs={"country":"CA","title":"Firmware Engineer","employer":"Fixture","location":"Toronto",
             "url":"https://careers.example.test/job/42","vacancy":"開放","assessment":"待核對",
             "reason":"Work rights unknown","observed_at":"2026-01-01T01:00:00Z",
             "run_started_at":"2026-01-01T00:00:00Z","in_scope":True,
             "open_signal":"application_available","eligible_markets":["CA"],
             "link_evidence":{"kind":"employer","final_url":"https://careers.example.test/job/42",
                              "posting_title":"Firmware Engineer","employer":"Fixture"}}
        with self.assertRaises(ValueError):space_state.plan([],obs)
        result=space_state.plan([],obs,market_scope={"primary":["TW"],"exploratory":["CA"]})
        self.assertEqual(result["properties"]["市場類別"],"探索")

class PreservationRegressionTest(unittest.TestCase):
    def test_note_newline_and_literal_backslash_n_stay_distinct(self):
        for note in ["line one\\nline two",r"line one\nline two","pipe | and <tag> and \\\\"]:
            encoded=space_render.note_cell(note)
            self.assertEqual(space_render.read_note(encoded),note)
    def test_missing_source_legacy_record_renders_pending_without_link(self):
        r=SpaceContractTest().record(1,職缺連結="",條件評估="符合條件")
        self.assertEqual(space_render.effective(r["properties"]),"待核對")
        self.assertIn("來源待核對",space_render.listing([r]))
    def test_version_numbers_and_preferred_years_are_not_required_experience(self):
        for quote in ["Python 3 is required","3 years of experience preferred","No experience preferred"]:
            with self.assertRaises(ValueError):
                metrics.enrich({"required_years":{"value":3,"weight":"required","quote":quote,
                    "url":"https://careers.example.test/job/42"}},"https://careers.example.test/job/42",{},
                    {"要求年資":"number"})

    def test_long_and_parenthesized_required_experience(self):
        for value,quote in [
            (3,"3+ years of production embedded hardware platform software development experience"),
            (2,"2+ years of hardware platform development (drivers, boot firmware and device interfaces) experience"),
            (3,"Three years of production embedded hardware platform software development experience")]:
            patch,_,_=metrics.enrich({"required_years":{"value":value,"weight":"required","quote":quote,
                "url":"https://careers.example.test/job/42"}},"https://careers.example.test/job/42",{},
                {"要求年資":"number"})
            self.assertEqual(patch["要求年資"],value)
    def test_experience_match_does_not_cross_requirement_boundaries(self):
        for quote in ["3 years of study. Professional experience required",
                      "3 years of study; professional experience required",
                      "3 years of study\nProfessional experience required",
                      "3 years of study, 2 years of professional experience required"]:
            with self.assertRaises(ValueError):
                metrics.enrich({"required_years":{"value":3,"weight":"required","quote":quote,
                    "url":"https://careers.example.test/job/42"}},"https://careers.example.test/job/42",{},
                    {"要求年資":"number"})

    def test_native_paragraph_snapshot_matches_rendered_punctuation_escapes(self):
        markup=r"<p>native</p><p>literal \\n and C:\\tools\\\\cache, \*star\*, entity &#92;*, escaped \&amp;</p>"
        expected="native\n"+r"literal \n and C:\tools\\cache, *star*, entity \*, escaped &amp;"
        record=SpaceContractTest().record(1)
        for _ in range(2):
            text=space_render.tracking([record]).replace("| 否 | 否 |  |","| 否 | 否 | "+markup+" |",1)
            manual=space_render.read_tracking(text,[record])
            self.assertEqual(manual[record["page_url"]]["個人筆記"],expected)
            record=space_render.preserve_tracking([record],manual)[0]
            record=json.loads(json.dumps(record))
            self.assertEqual(record["tracking_note_markup"],markup)

class FollowUpRegressionTest(unittest.TestCase):
    @staticmethod
    def observation():
        url="https://careers.example.test/job/42"
        return {"country":"CA","title":"Firmware Engineer","employer":"Fixture","location":"Toronto",
            "url":url,"requisition":"FW-42","observed_at":"2026-01-01T01:00:00Z",
            "run_started_at":"2026-01-01T00:00:00Z","in_scope":True,"eligible_markets":["CA"],
            "vacancy":"開放","assessment":"待核對","reason":"Work rights unknown",
            "open_signal":"application_available","link_evidence":{"kind":"employer",
                "final_url":url,"posting_title":"Firmware Engineer","employer":"Fixture"}}
    def test_space_default_stage_does_not_migrate_existing_legacy_input(self):
        scope={"primary":["TW"],"exploratory":["CA"]}
        obs=self.observation()
        first=space_state.plan([],obs,market_scope=scope)
        self.assertEqual(first["properties"]["追蹤進度"],"未檢視")
        previous={**first["properties"],"追蹤進度":"待考慮","個人筆記":"Keep this manual note"}
        untouched=copy.deepcopy(previous)
        later={**obs,"observed_at":"2026-01-02T01:00:00Z","run_started_at":"2026-01-02T00:00:00Z"}
        result=space_state.plan([{"page_id":"fixture-role","properties":previous}],later,market_scope=scope)
        following={**previous,**result["properties"]}
        self.assertEqual(following["追蹤進度"],"待考慮")
        self.assertEqual(following["個人筆記"],"Keep this manual note")
        self.assertEqual(previous,untouched)
    def test_exact_no_experience_field_abbreviations_are_zero(self):
        url="https://careers.example.test/job/42"
        for quote in ["No Work Expe.","No Work Exp.","No work experience"]:
            patch,_,_=metrics.enrich({"required_years":{"value":0,"weight":"required","quote":quote,"url":url}},url,{},{"要求年資":"number"})
            self.assertEqual(patch["要求年資"],0)
    def test_unknown_or_preferred_experience_never_becomes_zero(self):
        url="https://careers.example.test/job/42"
        for quote in ["No work experience information available","No work expe preferred","No work experience disclosed"]:
            with self.assertRaises(ValueError):
                metrics.enrich({"required_years":{"value":0,"weight":"required","quote":quote,"url":url}},url,{},{"要求年資":"number"})
    def test_job_creation_keys_are_stable_and_scoped(self):
        key=space_calls.job_creation_key("root-fixture-a","req:fixture-42")
        self.assertEqual(key,space_calls.job_creation_key("root-fixture-a","req:fixture-42"))
        self.assertNotEqual(key,space_calls.job_creation_key("root-fixture-a","req:fixture-43"))
        self.assertNotEqual(key,space_calls.job_creation_key("root-fixture-b","req:fixture-42"))
        self.assertLessEqual(len(key),200)
        self.assertRegex(key,r"^[A-Za-z0-9._:-]+$")
    def test_job_creation_keys_require_real_scoping_inputs(self):
        for root,identity in [("","req:fixture-42"),("root-fixture",""),(" root-fixture","req:fixture-42"),
                              ("https://pages.example.test/root","req:fixture-42"),("page_space_fixture","req:fixture-42")]:
            with self.assertRaises(ValueError):space_calls.job_creation_key(root,identity)
    def test_compact_listing_preserves_full_detail_wording(self):
        full="核對必要條件與工作權，"+"補充相關資格證據。"*20
        row=SpaceContractTest().record(1,建議下一步=full)
        output=space_render.listing([row])
        projected=output.splitlines()[-1].split("|")[-2].strip()
        self.assertLessEqual(len(projected),48)
        self.assertTrue(projected.endswith("…"))
        self.assertEqual(row["properties"]["建議下一步"],full)

class CurrentGuidanceAndChildPagesTest(unittest.TestCase):
    def record(self,**changes):
        return SpaceContractTest().record(1,建議下一步="保留為優先核對項目，儘快確認申請窗口。",**changes)
    def test_manual_rejection_overrides_current_guidance_without_rewriting_ai(self):
        row=self.record(已自行核對="是",符合我的條件="否")
        before=copy.deepcopy(row)
        text=space_render.listing([row])
        self.assertIn("已依人工判斷排除",text)
        self.assertNotIn("優先核對",text)
        self.assertEqual(row,before)
        self.assertEqual(row["properties"]["條件評估"],"待核對")
    def test_closed_or_ai_excluded_role_never_inherits_priority_guidance(self):
        for changes,expected in [({"職缺狀態":"已關閉"},"已確認下架"),({"條件評估":"不符合"},"保留排除紀錄")]:
            row=self.record(**changes)
            self.assertIn(expected,space_render.current_next_step(row["properties"]))
            self.assertNotIn("優先核對",space_render.listing([row]))
    def test_active_unreviewed_role_retains_its_full_ai_recommendation(self):
        row=self.record()
        self.assertEqual(space_render.current_next_step(row["properties"]),row["properties"]["建議下一步"])
    def test_all_child_bodies_avoid_repeating_native_titles(self):
        row=self.record()
        for name in space_calls.BLUEPRINT["children"]:
            blocks=space_render.child_page_blocks(name,[row],"https://pages.example.test/root","2026-01-01T01:00:00Z")
            self.assertEqual(blocks,space_render.validate_child_blocks(name,blocks))
            self.assertIn("https://pages.example.test/root",blocks[0])
        all_blocks=space_render.child_page_blocks("全部職缺",[row],"https://pages.example.test/root","2026-01-01T01:00:00Z")
        self.assertIn("# 主要市場",all_blocks)
        self.assertIn("# 探索市場",all_blocks)
    def test_child_title_guard_rejects_duplicate_headings_in_combined_blocks(self):
        for heading in ["# 不符合","## 不符合","### 不符合 ###","# 不符合\n\n保留人工排除紀錄"]:
            with self.assertRaises(ValueError):
                space_render.validate_child_blocks("不符合",[heading])
    def test_child_guard_preserves_fenced_evidence_and_actual_history_links(self):
        evidence="~~~text\n# 執行紀錄\n原樣保留\n~~~"
        blocks=[evidence,"[實際run](https://pages.example.test/run)"]
        before=copy.deepcopy(blocks)
        result=space_render.child_page_blocks("執行紀錄",[],"https://pages.example.test/root","2026-01-01T01:00:00Z",blocks)
        self.assertEqual(result[1:],blocks)
        self.assertEqual(blocks,before)
