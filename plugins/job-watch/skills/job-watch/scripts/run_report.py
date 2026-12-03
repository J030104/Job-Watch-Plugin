"""Plan market rotation or reconcile a completed Job Watch run from saved readbacks.

Use "markets" or "finish" with JSON stdin. The returned properties update the
existing run row. Persist history and next_baseline in that same run's page body.
No scheduler, filesystem state, source lookup or employer contact is performed.
"""
import json
import sys
from urllib.parse import urlsplit

from merge import stamp


def markets(primary, exploratory, exploratory_per_run=None, cursor=0):
    """User-configured markets only. Rotation cursor is stored in run history."""
    if not all(isinstance(group, list) and all(isinstance(v, str) and v.strip() for v in group)
               for group in (primary, exploratory)):
        raise ValueError("Provide named primary and exploratory markets")
    if len(set(primary + exploratory)) != len(primary) + len(exploratory):
        raise ValueError("Resolve duplicate or overlapping markets before counting coverage")
    size = len(exploratory) if exploratory_per_run is None else exploratory_per_run
    if type(size) is not int or size < 0 or type(cursor) is not int or cursor < 0:
        raise ValueError("Market count and rotation cursor must be nonnegative integers")
    take = min(size, len(exploratory))
    selected = [exploratory[(cursor + n) % len(exploratory)] for n in range(take)]
    return {"primary": primary, "exploratory": selected,
            "next_cursor": (cursor + take) % len(exploratory) if exploratory else 0}


def coverage(plan, attempts):
    requested = {market: tier for tier in ("primary", "exploratory") for market in plan[tier]}
    if len(requested) != len(plan["primary"]) + len(plan["exploratory"]):
        raise ValueError("Primary and exploratory market totals must stay distinct")
    tried, verified, gaps = set(), set(), []
    per_market = {name: {"attempted": set(), "verified": set()} for name in requested}
    for attempt in attempts:
        market, source, outcome = attempt["market"], attempt["source_url"], attempt["outcome"]
        if market not in requested or urlsplit(source).scheme not in {"https", "http"} or not urlsplit(source).hostname:
            raise ValueError("Each attempted source needs a real URL and an in-scope market")
        if outcome not in {"postings_read", "checked_no_hits", "inaccessible", "inconclusive"}:
            raise ValueError("Invalid source outcome")
        tried.add(source)
        per_market[market]["attempted"].add(source)
        if outcome in {"postings_read", "checked_no_hits"}:
            if not attempt.get("evidence"):
                raise ValueError("A verified source needs an observed result")
            verified.add(source)
            per_market[market]["verified"].add(source)
        else:
            if not attempt.get("reason"):
                raise ValueError("An incomplete source needs a reason")
            gaps.append({"market": market, "source": source, "reason": attempt["reason"]})
    summary = {}
    for tier in ("primary", "exploratory"):
        summary[tier] = {}
        for name in plan[tier]:
            totals = per_market[name]
            summary[tier][name] = {key: len(items) for key, items in totals.items()}
            if not totals["attempted"]:
                gaps.append({"market": name, "reason": "本輪尚未檢查來源"})
    return summary, len(tried), len(verified), gaps


def matching_basis(rules):
    # Presentation and notification edits cannot explain a change in eligibility.
    if not isinstance(rules, dict):
        return None
    ignored = {"通知偏好", "版面與更新頻率", "市場輪替", "display", "notifications", "cadence"}
    return {key: value for key, value in rules.items() if key not in ignored and value not in (None, "", [], {})}


def mapped_run_fields(properties, schema, field_map):
    if schema is None and not field_map:
        return properties, []
    if schema is None or set(field_map or {}) - properties.keys():
        raise ValueError("Custom run fields require their fetched schema and explicit matching keys")
    mapped, missing = {}, []
    for key, value in properties.items():
        actual = (field_map or {}).get(key, key)
        if actual not in schema:
            missing.append(key)
            continue
        column = schema[actual]
        kind = column if isinstance(column, str) else column["type"]
        allowed = {"number"} if type(value) is int or value is None else {"text", "rich_text"}
        if kind.lower() not in allowed or actual in mapped:
            raise ValueError("Incompatible or ambiguous run property: " + actual)
        mapped[actual] = value
    return mapped, missing


def finish(run_id, started_at, finished_at, plan, attempts, jobs, baseline, match_rules, inventory_complete,
           quiet_on_no_change=False, run_gaps=None, invalidated_ids=None, schema=None, field_map=None):
    """jobs are all read-back rows, keyed by page_id; baseline is previous saved state.

    Each current row has included (bool), effective (currently displayed class),
    verified_this_run (bool), evaluated_this_run (bool), facts (material employer
    facts, excluding timestamps/phrasing) and ai_fit (AI's match class). Record
    distinct job IDs even if sourced through multiple markets. match_rules are
    resolved matching criteria only, excluding presentation/scheduling.
    """
    if not inventory_complete:
        raise ValueError("Complete the inventory readback before comparing counts or advancing a baseline")
    if not run_id or baseline.get("run_id") == run_id:
        raise ValueError("Use the previous run as baseline; replay this run against that same baseline")
    start, end = stamp(started_at), stamp(finished_at)
    if end < start:
        raise ValueError("Run completion cannot precede startup")
    initial = not baseline.get("run_id")
    previous = baseline.get("jobs", {})
    if not isinstance(jobs, dict) or not isinstance(previous, dict) or not isinstance(match_rules, dict):
        raise ValueError("Provide source fingerprints by stable page ID and a structured matching rule snapshot")
    match_rules = matching_basis(match_rules)
    by_market, attempted, verified, gaps = coverage(plan, attempts)
    gaps.extend(run_gaps or [])
    changes = {key: [] for key in ("added", "newly_qualified", "employer_changed", "preferences_changed",
                                   "mixed", "assessment_corrected", "membership_changed", "unresolved_attribution",
                                   "data_completed", "source_baseline_unavailable")}
    following = dict(previous)
    comparable_pages = set()
    active_by_tier = {"primary": 0, "exploratory": 0}
    primary_categories = {"符合條件": 0, "待核對": 0, "不符合": 0}
    details, discovery = {}, {}
    failed_rechecks = set(invalidated_ids or [])
    for page, row in jobs.items():
        if (type(row["included"]) is not bool or type(row["verified_this_run"]) is not bool or
                type(row["evaluated_this_run"]) is not bool or row["effective"] not in {"符合條件", "待核對", "不符合"}):
            raise ValueError("A saved row needs scope, verification, evaluation and effective classification")
        tier = row.get("market_tier")
        if tier not in active_by_tier:
            raise ValueError("Resolve the saved primary/exploratory tier for every row before publishing KPIs")
        if row["included"] and tier == "primary":
            primary_categories[row["effective"]] += 1
        market_qualified = row["included"] and row["effective"] == "符合條件"
        active_by_tier[tier] += int(market_qualified)
        qualified = market_qualified and tier == "primary"
        before = previous.get(page)
        state = dict(before or {})
        if row.get("discovery"):
            provenance = row["discovery"]
            for key in ("direct_url", "discovery_url"):
                link = urlsplit(provenance[key])
                if link.scheme not in {"http", "https"} or not link.hostname or link.username or link.password:
                    raise ValueError("Invalid public discovery provenance")
            discovery[page] = {key: provenance[key] for key in ("discovery_url", "direct_url")}
        if row["verified_this_run"]:
            observed_facts = row["facts"]
            facts = observed_facts
            if not isinstance(facts, dict) or facts.get("vacancy") not in {"open", "closed"} or not facts.get("direct_url"):
                raise ValueError("Only observed employer facts can replace the last verified source baseline")
            receipt = row["receipt"]
            at = stamp(receipt["observed_at"])
            if (not start <= at <= end or receipt.get("run_id") != run_id or
                    receipt.get("url") != facts["direct_url"] or receipt.get("vacancy") != facts["vacancy"] or
                    urlsplit(facts["direct_url"]).scheme not in {"http", "https"} or not urlsplit(facts["direct_url"]).hostname):
                raise ValueError("An employer-fact baseline requires this run's successful direct-source receipt")
            old = (before or {}).get("facts", {})
            legacy_date = (before or {}).get("verified_at")
            passed = {key: value for key, value in observed_facts.items() if value is not None and value != ""}
            dates = dict((before or {}).get("fact_verified_at", {key: legacy_date for key in old if legacy_date}))
            comparable = {key for key in passed if dates.get(key) and old.get(key) not in (None, "")}
            added_fields = sorted(passed.keys() - comparable)
            changed_fields = sorted(key for key in comparable if old[key] != passed[key])
            facts = {**old, **passed}
            genuinely_new = before is None and row.get("discovered_this_run") is True
            if genuinely_new:
                changes["added"].append(page)
            elif added_fields:
                changes["data_completed"].append(page)
                changes["source_baseline_unavailable"].append(page)
                details[page] = {"first_verified_fields": added_fields}
            if comparable:
                comparable_pages.add(page)
            source_changed = bool(changed_fields)
            if source_changed:
                changes["employer_changed"].append(page)
                details.setdefault(page, {}).update(previous_facts=old, previous_verified_at=legacy_date,
                                                    current_facts=facts, verified_changed_fields=changed_fields,
                                                    current_verified_at=at.isoformat())
            dates.update({key: at.isoformat() for key in passed})
            state.update(facts=facts, verified_at=at.isoformat(), fact_verified_at=dates)
        else:
            source_changed = False
            if row["included"] and before and before.get("qualified_in_market", before.get("qualified")):
                failed_rechecks.add(page)
        if row["evaluated_this_run"]:
            ai_fit = row["ai_fit"]
            if ai_fit not in {"符合條件", "待核對", "不符合"}:
                raise ValueError("Unknown AI qualification assessment")
            if before and "ai_fit" in before and ai_fit != before["ai_fit"]:
                old_rules = matching_basis(before.get("match_rules"))
                rules_changed = old_rules is not None and old_rules != match_rules
                details.setdefault(page, {}).update(previous_fit=before["ai_fit"], current_fit=ai_fit,
                                                    previous_rules=old_rules, current_rules=match_rules)
                if not row["verified_this_run"] or old_rules is None or (rules_changed and added_fields and not source_changed):
                    changes["unresolved_attribution"].append(page)
                elif rules_changed and source_changed:
                    changes["mixed"].append(page)
                elif rules_changed:
                    changes["preferences_changed"].append(page)
                elif not source_changed:
                    changes["assessment_corrected"].append(page)
            state.update(ai_fit=ai_fit, match_rules=match_rules)
        if market_qualified and not row["verified_this_run"]:
            raise ValueError("A currently qualified job lacks a successful verification in this run")
        if qualified and ((before is not None and before.get("qualified") is False) or
                          (before is None and row.get("discovered_this_run") is True)):
            changes["newly_qualified"].append(page)
        if before and "qualified" in before and before["qualified"] != qualified:
            changes["membership_changed"].append(page)
        state.update(qualified=qualified, market_tier=tier, qualified_in_market=market_qualified)
        following[page] = state
    # Missing IDs never imply employer closure. Preserve the prior known facts.
    for page in previous.keys() - jobs.keys():
        gaps.append({"page_id": page, "reason": "本輪盤點找不到前次記錄，保留基準待核對"})
    for page in sorted(failed_rechecks):
        gaps.append({"page_id": page, "reason": "本輪未能確認仍開放"})
    partial = bool(gaps)
    old_run_rules = matching_basis(baseline.get("match_rules"))
    rule_change = not initial and old_run_rules is not None and old_run_rules != match_rules
    materially_changed = initial or rule_change or any(changes.values())
    def market_text(group):
        return "\n".join(f"{name}：已核實 {n['verified']}／嘗試 {n['attempted']} 個來源"
                         for name, n in by_market[group].items()) or "本輪未排入"
    source_count = len(changes["employer_changed"])
    if not source_count and (not comparable_pages or changes["source_baseline_unavailable"] or failed_rechecks):
        source_count = None  # No reliable zero across the comparison; show the coverage/baseline reason.
    gap_lines = [gap["reason"] for gap in gaps]
    if source_count is None:
        if changes["source_baseline_unavailable"] or not comparable_pages:
            gap_lines.append("來源基準不足：缺少前後兩次可比的核實資料，無法比較來源異動。")
        elif failed_rechecks:
            gap_lines.append("本輪有職缺未能重新核實，無法比較完整的來源異動。")
    properties = {"主要市場覆蓋": market_text("primary"), "探索市場覆蓋": market_text("exploratory"),
                  "嘗試來源數": attempted, "核實來源數": verified, "新增符合數": len(changes["newly_qualified"]),
                  "來源異動數": source_count, "偏好異動數": len(changes["preferences_changed"]),
                  "目前符合數": active_by_tier["primary"], "待核對": primary_categories["待核對"],
                  "排除數": primary_categories["不符合"], "涵蓋缺口": "\n".join(gap_lines) or "無已知缺口",
                  "基準執行": baseline.get("run_id") or "首次盤點"}
    mapped, unavailable = mapped_run_fields(properties, schema, field_map)
    return {"properties": mapped, "unavailable_run_fields": unavailable, "partial": partial,
            "notify": bool(unavailable) or partial or materially_changed or not quiet_on_no_change,
            "history": {"source_comparable_page_ids": sorted(comparable_pages), "discovery": discovery, "qualified_by_market_tier": active_by_tier, "run_totals": properties, "change_details": details, "started_at": start.isoformat(), "finished_at": end.isoformat(),
                        "coverage": by_market, "attempts": attempts, "gaps": gaps, "changes": changes,
                        "matching_rules_changed": rule_change, "initial_inventory": initial,
                        "next_cursor": plan.get("next_cursor"), "previous_run_id": baseline.get("run_id")},
            "next_baseline": {"run_id": run_id, "jobs": following, "match_rules": match_rules}}


if __name__ == "__main__":
    try:
        inputs = json.load(sys.stdin)
        if sys.argv[1:] == ["markets"]:
            result = markets(**inputs)
        elif sys.argv[1:] == ["finish"]:
            result = finish(**inputs)
        else:
            sys.exit("Use markets or finish")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, TypeError, KeyError) as error:
        sys.exit(str(error))

