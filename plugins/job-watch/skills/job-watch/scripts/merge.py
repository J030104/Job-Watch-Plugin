"""Plan one Job Watch row write without credentials or network access.

stdin: {"rows":[{"page_id":"…","properties":{...}}, ...], "observation":{...}}
Rows are the COMPLETE identity inventory, including out-of-scope jobs. Normalize
connector returns to text and date:<name>:start before calling. Observation keys:
country, title, employer, location, url, vacancy, assessment, reason, observed_at,
in_scope (bool), link_evidence (kind: employer or authorized_ats, final_url and
posting_title and employer read from the opened single-job page), run_started_at; requisition is optional.
For an existing tracker supply top-level schema and optional field_map as in job_schema.py. observed_at is the actual ISO timestamp
with UTC offset. Classification labels are those of the bundled Notion schema.
Output: {"action":"create|update|skip","properties":{...},"page_id":...}.
A nonzero exit means do not write. Standard library only.
"""
import json
import re
import sys
from datetime import datetime, timezone

from job_schema import bind_rows, options
from metrics import enrich as enrich_metrics
from decision import build as build_decision, evidence_times
from urllib.parse import parse_qsl, unquote_plus, urlsplit, urlunsplit


ASSESSMENTS = {"符合條件", "待核對", "不符合"}
VACANCIES = {"開放", "待查證", "已關閉"}
FIRST = "date:首次發現:start"
CHECKED = "date:最近查核:start"
CLOSED = "date:下架確認:start"


def read_vacancy(props, field):
    value = props.get(field)
    aliases = {"官方仍刊登": "開放", "雇主平台仍刊登": "開放", "待確認現況": "待查證", "已下架": "已關閉"}
    return aliases.get(value, value)


def write_vacancy(value, field, kind=None):
    if field == "職缺狀態":
        return value
    if field != "核實狀態":
        raise ValueError("Resolve the existing vacancy status field from its schema")
    if value == "開放":
        return "官方仍刊登" if kind == "employer" else "雇主平台仍刊登"
    return {"待查證": "待確認現況", "已關閉": "已下架"}[value]


def job_url(value):
    """Retain job parameters, separators and path spelling. Strip tracking only."""
    parts = urlsplit(value.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise ValueError("Expected a direct public employer or ATS job URL")
    keep = []
    for part in parts.query.split("&"):
        key = unquote_plus(part.partition("=")[0]).casefold()
        if part and not key.startswith("utm_") and key not in {"gclid", "fbclid"}:
            keep.append(part)
    # Some careers apps put the entire job route in the fragment.
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path,
                       "&".join(keep), parts.fragment))


def posting_url(data, evidence):
    """The caller opens the job; validate its reported destination and provenance."""
    if not isinstance(evidence, dict) or evidence.get("kind") not in {"employer", "authorized_ats"}:
        raise ValueError("Missing observed employer or employer-authorized ATS posting")
    url = job_url(data["url"])
    if url != job_url(evidence.get("final_url", "")):
        raise ValueError("Use the final observed posting URL, after redirects")
    def normalize(label):
        return " ".join(label.casefold().split())

    if normalize(evidence.get("employer", "")) != normalize(data["employer"]):
        raise ValueError("Posting evidence must identify the selected employer")
    if normalize(evidence.get("posting_title", "")) != normalize(data["title"]):
        raise ValueError("Use the job title observed on the individual posting")
    parts = urlsplit(url)
    segments = [part.casefold() for part in parts.path.split("/") if part]
    if segments and re.fullmatch(r"[a-z]{2}(?:[-_][a-z]{2})?", segments[0]):
        segments = segments[1:]
    generic = {"careers", "career", "jobs", "roles", "search", "jobsearch", "job-search",
               "openings", "positions", "vacancies", "opportunities", "search-jobs"}
    if all(part in generic for part in segments):
        # Single-page ATSes can address a job by query parameter or hash route.
        fragment = urlsplit(parts.fragment.lstrip("!"))
        query = parse_qsl(parts.query) + parse_qsl(fragment.query)
        job_keys = {"job", "jobid", "job_id", "jobcode", "jobnumber", "gh_jid", "reqid", "id",
                    "requisitionid", "postingid", "jobpostingid", "vacancyid", "positionid"}
        has_job_id = any(key.casefold() in job_keys and val.strip() for key, val in query)
        has_job_route = re.search(r"(?:^|/)(?:jobs?|roles?|positions?|openings?)/[^/?#]+",
                                  fragment.path, re.IGNORECASE)
        if not has_job_id and not has_job_route:
            raise ValueError("A careers index or search-results URL cannot identify an opening")
    return url


def stamp(value):
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("An observation needs its actual time and UTC offset")
    return result.astimezone(timezone.utc)


def identifier(company, requisition):
    # Keep employer ID case; use a structured pair to avoid delimiter collisions.
    return "req:" + json.dumps([company.casefold().strip(), requisition.strip()],
                               ensure_ascii=False, separators=(",", ":"))


def matched_row(rows, key, url, employer, role, req, url_property):
    matches = []
    possible = []
    for row in rows:
        props = row["properties"]
        same_company = props.get("公司", "").casefold().strip() == employer.casefold()
        prior_req = props.get("雇主職缺編號", "").strip()
        prior_url = props.get(url_property)
        try:
            same_url = bool(prior_url and job_url(prior_url) == url)
        except ValueError:
            same_url = False  # Legacy broken link; retain other identity checks.
        same_req = bool(req and same_company and prior_req == req)
        if props.get("去重鍵") == key or same_url or same_req:
            if (prior_req and req and prior_req != req) or (not same_company and not same_req):
                raise ValueError("Conflicting employer or requisition identity; review this candidate")
            matches.append(row)
        elif same_company and props.get("職缺", "").casefold().strip() == role.casefold():
            if not req or not prior_req:
                possible.append(row)
    if len(matches) > 1 or (possible and not matches):
        raise ValueError("Ambiguous duplicate or legacy title; reconcile before writing")
    return matches[0] if matches else None


def tier_patch(observation, market_scope, previous, is_new, schema, reclassify):
    if schema is not None and "市場類別" not in schema:
        return {}, "缺少市場類別欄位" if market_scope and market_scope.get("exploratory") else None
    if schema is not None:
        field = schema["市場類別"]
        if not isinstance(field, dict) or field.get("type", "").lower() != "select" or not {"主要", "探索"}.issubset(options(field)):
            raise ValueError("Resolve the actual market tier selection options before writing")
    prior = previous.get("市場類別")
    if market_scope is None:
        return ({"市場類別": "主要"}, None) if is_new else ({}, None)
    eligible = set(observation.get("eligible_markets", []))
    primary, extra = set(market_scope["primary"]), set(market_scope["exploratory"])
    if primary & extra or eligible - (primary | extra) or not eligible:
        raise ValueError("Use unambiguous, confirmed eligible markets from the saved geography")
    tier = "主要" if eligible & primary else "探索"
    if prior == tier:
        return {}, None
    if prior and not reclassify:
        return {}, "目前名單與觀察到的市場分類不同，保留原有分組"
    return {"市場類別": tier}, None


def plan(rows, observation, url_property="職缺連結", vacancy_property="職缺狀態", schema=None, field_map=None,
         decision_field_map=None, market_scope=None, reclassify_market=False):
    binding = bind_rows(rows, schema, field_map, url_property, vacancy_property)
    if binding is None:
        result = _plan(rows, observation, url_property, vacancy_property)
    else:
        result = _plan(binding.rows(rows), observation, "職缺連結", binding.status_key)
        result["properties"] = binding.write(result["properties"])
    previous = next((row["properties"] for row in rows if row["page_id"] == result.get("page_id")), {})
    scope_patch, scope_gap = tier_patch(observation, market_scope, previous, result["action"] == "create",
                                       schema, reclassify_market)
    result["properties"].update(scope_patch)
    if scope_gap:
        result["decision_gaps"] = {"市場類別": scope_gap}
    if scope_patch and result["action"] == "skip":
        result["action"] = "update"
    if observation.get("decision"):
        result["decision_evidence"] = evidence_times(observation["decision"], job_url(observation["url"]),
                                                     observation["observed_at"])
        extra, gaps = build_decision(observation["decision"], job_url(observation["url"]), previous,
                                     schema, decision_field_map)
        result["properties"].update(extra)
        if extra and result["action"] == "skip":
            result["action"] = "update"
        if gaps:
            result.setdefault("decision_gaps", {}).update(gaps)
    if observation.get("metrics"):
        patch, gaps, metric_baseline = enrich_metrics(observation["metrics"], job_url(observation["url"]),
            previous, schema, observation.get("metric_baseline"))
        result["properties"].update(patch)
        result["metric_baseline"] = metric_baseline
        if gaps:
            result.setdefault("decision_gaps", {}).update(gaps)
        if patch and result["action"] == "skip":
            result["action"] = "update"
    if observation.get("discovery_url"):
        # A locator for run history only; the user-facing posting URL remains verified independently.
        found_at = job_url(observation["discovery_url"])
        result["discovery"] = {"discovery_url": found_at, "direct_url": job_url(observation["url"])}
    return result


def _plan(rows, observation, url_property, vacancy_property):
    if url_property not in {"職缺連結", "來源連結"}:
        raise ValueError("Map the fetched URL property before planning writes")
    data = {}
    for name in ("country", "title", "employer", "location", "url", "vacancy",
                 "assessment", "reason", "observed_at", "run_started_at"):
        value = observation.get(name)
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Missing observation: " + name)
        data[name] = value.strip()
    if type(observation.get("in_scope")) is not bool:
        raise ValueError("in_scope must be a boolean decision from current rules")
    if not re.fullmatch("[A-Z]{2}", data["country"]):
        raise ValueError("Expected the posting's two-letter country code")
    vacancy, assessment = data["vacancy"], data["assessment"]
    if vacancy not in VACANCIES or assessment not in ASSESSMENTS:
        raise ValueError("Unknown vacancy or AI assessment")
    if assessment == "符合條件" and vacancy != "開放":
        raise ValueError("A positive AI assessment needs a verified open vacancy")
    if vacancy == "開放" and observation.get("open_signal") not in {"application_available", "employer_accepting_applications"}:
        raise ValueError("A verified open vacancy requires a current hiring signal")
    observed = stamp(data["observed_at"])
    if observed < stamp(data["run_started_at"]):
        raise ValueError("A current run cannot reuse an earlier posting observation")
    timestamp = observed.isoformat()
    url = posting_url(data, observation.get("link_evidence"))
    req = (observation.get("requisition") or "").strip()
    key = identifier(data["employer"], req) if req else "url:" + url
    row = matched_row(rows, key, url, data["employer"], data["title"], req, url_property)
    fields = {"國別": data["country"], "職缺": data["title"], "公司": data["employer"],
              "地點": data["location"], url_property: url,
              vacancy_property: write_vacancy(vacancy, vacancy_property, observation["link_evidence"]["kind"]),
              "條件評估": assessment, "依據與原因": data["reason"], CHECKED: timestamp}
    if vacancy == "已關閉":
        if not str(observation.get("closure_evidence") or "").strip():
            raise ValueError("A closed role needs explicit employer closure evidence")
        prior = row["properties"] if row else {}
        if read_vacancy(prior, vacancy_property) != "已關閉" or not prior.get(CLOSED):
            fields[CLOSED] = timestamp
            fields["date:下架確認:is_datetime"] = 1
    if req:
        fields["雇主職缺編號"] = req
    if row is None:
        fields.update({"去重鍵": key, FIRST: timestamp, "追蹤進度": "待考慮",
                       "納入名單": "__YES__" if observation["in_scope"] else "__NO__",
                       "已自行核對": "__NO__", "符合我的條件": "__NO__",
                       "date:首次發現:is_datetime": 1, "date:最近查核:is_datetime": 1})
        return {"action": "create", "properties": fields}
    props = row["properties"]
    previous = props.get(CHECKED)
    if previous:
        # Legacy date-only records have day precision, not an invented timestamp.
        if len(previous) == 10:
            if previous > timestamp[:10]:
                raise ValueError("Older evidence would replace a newer check")
        else:
            previous_time = stamp(previous)
            if previous_time > observed:
                raise ValueError("Older evidence would replace a newer check")
            if previous_time == observed:
                fields[CHECKED] = previous
    if not props.get("去重鍵"):
        fields["去重鍵"] = key
    patch = {name: value for name, value in fields.items() if props.get(name) != value}
    if CHECKED in patch:
        patch["date:最近查核:is_datetime"] = 1
    return {"action": "update" if patch else "skip", "page_id": row["page_id"],
            "properties": patch}


if __name__ == "__main__":
    try:
        payload = json.load(sys.stdin)
        print(json.dumps(plan(payload["rows"], payload["observation"], payload.get("url_property", "職缺連結"),
                              payload.get("vacancy_property", "職缺狀態"), payload.get("schema"),
                              payload.get("field_map"), payload.get("decision_field_map"),
                              payload.get("market_scope"), payload.get("reclassify_market", False)), ensure_ascii=False))
    except (ValueError, TypeError, KeyError, AttributeError) as error:
        sys.exit(str(error))

