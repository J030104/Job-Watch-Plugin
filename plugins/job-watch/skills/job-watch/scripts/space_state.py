"""Reconcile Space's canonical snapshot through the same evidence/identity gates."""
import merge
import metrics

def plan(records,observation,market_scope=None,reclassify_market=False):
    if market_scope is None:
        raise ValueError("Read saved primary and exploratory markets before matching")
    rows=[{"page_id":r["page_id"],"properties":r["properties"]} for r in records]
    observation=dict(observation)
    numeric=observation.pop("metrics",None)
    baseline=observation.pop("metric_baseline",None)
    result=merge.plan(rows,observation,market_scope=market_scope,reclassify_market=reclassify_market)
    if result["action"]=="create":
        result["properties"]["追蹤進度"]="未檢視"
    previous=next((r["properties"] for r in records if r["page_id"]==result.get("page_id")),{})
    if numeric:
        patch,gaps,following=metrics.enrich(numeric,observation["url"],previous,
                                          {"符合度":"number","要求年資":"number"},baseline)
        result["properties"].update(patch)
        result["metric_baseline"]=following
        if patch and result["action"]=="skip":
            result["action"]="update"
        if gaps:
            result.setdefault("decision_gaps",{}).update(gaps)
    return result
