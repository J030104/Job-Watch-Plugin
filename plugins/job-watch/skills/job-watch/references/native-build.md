# Native Notion build

Use only when Notion is selected. For ChatGPT Space use [Space build](space-build.md) and no Notion tools. Fresh labels/layout are defined in notion.json; existing trackers retain their actual source properties, identities, custom layouts and saved filters.

Read the live Notion Markdown, view DSL and page-layout specs before corresponding operations. The pure setup_calls.py planner emits one dependency stage at a time. Execute the real returned tool calls; printing payloads is not a build.

## Resumable setup

Start with fresh_build=true. A new root uses the supported private draft flow and full_width=false. Read its private placement before setting private_verified=true or storing personal inputs. Retain the returned home ID.

Create all five work Pages in children order with their Chinese instructions. Raw jobs/preferences databases belong under 全部職缺; raw history under 執行紀錄. Keep raw source titles distinct from work Page titles. Supply databases with returned id, fetched source and initial default_view IDs. Each Page, raw database and root must have a distinct identity.

After both endpoints exist, add only the new-source relations 最近執行 and 搜尋規則, then mark each relations_saved entry after fetched schema readback. Do not add duplicate properties on retry. The planner uses the view DSL in the blueprint; capture saved IDs under exact place/name keys. For inline view responses also record view_blocks[key] as the linked database block ID. The same home preference panel must hold 表格設定, 文字描述 and 市場與門檻 tabs: record its linked ID as panels["偏好設定"] before adding the next tab. The all-jobs/exploratory tabs likewise share panels["職缺清單"]. Never substitute a database mention or a newly copied source for an actual linked view.

The jobs wrapper contains a table, a separate inline 我的追蹤 board, and distinct raw jobs/preferences source navigation. The board filters included non-excluded records, uses compact cards, hides empty groups and sorts first-found descending. New stage 未檢視 comes first. The three queues filter included primary records by effective classification; pending/excluded are native lists. Set exploratory_markets when requested. Raw inventory views remain unfiltered for safe deduplication.

Use actual discovery_since (ISO date or supported relative window) for 最新找到, default last week; recent_closed_since defaults last week. Closed rows require confirmed vacancy closure and a genuine 下架確認 date. Query saved views through all pages and compare actual IDs. Do not replace complete custom filters with one new predicate.

## Chart capability and fallback

Attempt the native donut only when the host supports it and there is no observed entitlement blocker. A created chart block does not prove rendering. Verify in live UI. For an observed missing capability or quota, record chart_mode="unavailable"; never buy a plan, delete/trash/move an older user's chart, or keep retrying it.

The fallback is native relation/formula counts, not a frozen image or invented totals. It creates 原生總覽統計 only in this new build, with a two-way 職缺 relation to the same jobs source and formulas for included primary qualified/pending/excluded/total. Retain databases.overview and one overview_row after query-confirmed absence. The jobs source receives the managed backlink 總覽統計. Link EVERY saved job to that actual summary row; verify complete membership after each batch and before reporting. Manual checkbox changes then recalculate counts. Do not claim unrelated newly inserted manual rows are counted before their relation is linked. On refresh reconcile missing links only within this authorized tracker; preserve other relation values. Hide the managed backlink on the fresh detail layout when available. Verify displayed counts against the queues, including an empty cohort. If formulas/relations cannot work, report the overview incomplete and retain the data.

If a new chart attempt saves an unusable block, keep its identity and record the exact error; do not silently delete it for appearance. Reconcile the new failed block with the user-authorized build scope before replacing the layout. Existing charts and their sources are untouched.

## Preferences, detail pages and page assembly

Read/reuse the single preference row before creating it. Both views edit the same row; preserve original prose. Native numerical 最低符合度 (0–10) and 最高要求年資 (0–100) accept a valid zero and fractional years. Unspecified controls remain empty/unrestricted. Do not insert an assumed profile or cadence. Keep 排程狀態=未啟用 unless a separate successful scheduler operation was explicitly requested.

Apply rowLayout only to this new owned jobs source after reading its schema/layout. It has four grouped sections, direct source near the title, hidden identity key and optional empty fields hidden. Record layout_saved after readback. An existing source's custom layout must be preserved.

When views and sources exist, fetch each new work Page and the root. Pass only its inner content to setup_calls.py --arrange with page="home" or a child label, the same IDs and view_blocks. It returns a guarded no-deletion replacement that keeps the exact full multiset of fetched Page/database tags. Unknown prose, missing/repeated children, extra blocks and self-links block that rewrite. Preserve them for reconciliation, never enable content deletion. Re-fetch immediately. No manual output patch is a substitute for fixing this package.

Home order is overview, 最新找到, 最近下架 plus its evidence explanation, 偏好設定 plus instructions and the compact multi-tab native preference panel, 職缺清單 plus the five links. The jobs/history wrappers include their instructions and distinct raw-source links. All authored copy is concise Traditional Chinese unless the user chose another language.

## Research and acceptance

Run the requested initial [research and refresh](refresh.md). Exact employer/ATS URLs appear in every list and near each detail title; country ISO code is first in listings; hidden identity keys never appear in managed views. Fit score and required years are explicit numerical fields, with optional evidence-backed enrichment in metrics.py. Preserve existing manual scores unless a saved managed baseline still matches their readback value.

Read current table/text rules every run, revisit all currently qualified jobs, preserve status/notes/manual controls/scope/first-found, and keep actual run baselines and complete source gaps. Store primary pending/excluded totals alongside qualified totals. Retain failed work and old Pages.

Validate all destinations, view configurations, filters/sorts/memberships, native grouped details, preference editing and chart/fallback against docs/ACCEPTANCE.md. Do not toggle real user fields. Actual screenshots must show rendering and useful board columns. API save/create success alone is insufficient. Return actual home/run URLs, counts and every unresolved criterion.
