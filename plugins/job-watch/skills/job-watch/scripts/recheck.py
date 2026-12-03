"""Two-phase revisit of saved roles. Run with "prepare" or "resolve" and JSON stdin.

prepare: {rows, qualified_ids, [resume_ids], [schema], [field_map]}
resolve: {target, run_started_at, observation, [schema], [field_map]}; target is one saved prepare result.
Persist the targets and prior evidence in the run first. Stage every 'hold'
patch in Notion, read it back, then open each target URL and resolve it in that
run. Resolve returns a narrow Notion patch and evidence to retain in the log.
"""
import json
import sys

from job_schema import JobSchema, bind_rows
from merge import CHECKED, CLOSED, job_url, posting_url, read_vacancy, stamp, write_vacancy


def checked(value):
    return value in (True, 1, "__YES__")


def prepare(rows, qualified_ids, resume_ids=(), url_property="職缺連結", vacancy_property="職缺狀態",
            schema=None, field_map=None):
    binding = bind_rows(rows, schema, field_map, url_property, vacancy_property)
    if binding is None:
        return _prepare(rows, qualified_ids, resume_ids, url_property, vacancy_property)
    targets = _prepare(binding.rows(rows), qualified_ids, resume_ids, "職缺連結", binding.status_key)
    for target in targets:
        target.update(schema_key=binding.signature, url_property=binding.names["職缺連結"],
                      vacancy_property=binding.names["職缺狀態"], previous=binding.write(target["previous"]),
                      hold=binding.write(target["hold"]))
    return targets


def _prepare(rows, qualified_ids, resume_ids, url_property, vacancy_property):
    if url_property not in {"職缺連結", "來源連結"}:
        raise ValueError("Resolve the existing direct job URL property")
    targets = []
    required = set(qualified_ids) | set(resume_ids)
    seen = set()
    for row in rows:
        page, props = row["page_id"], row["properties"]
        if page in seen:
            raise ValueError("Duplicate page IDs in preflight inventory")
        seen.add(page)
        human = checked(props.get("已自行核對"))
        fits = checked(props.get("符合我的條件")) if human else props.get("條件評估") == "符合條件"
        vacancy = read_vacancy(props, vacancy_property)
        recover = checked(props.get("納入名單")) and fits and vacancy != "已關閉"
        if page not in required and not recover:
            continue
        targets.append({"page_id": page, "url": props.get(url_property), "title": props.get("職缺"),
                        "employer": props.get("公司"), "requisition": props.get("雇主職缺編號"),
                        "url_property": url_property, "vacancy_property": vacancy_property,
                        "previous": {key: props.get(key) for key in (vacancy_property, CHECKED, CLOSED, "依據與原因")},
                        "hold": {vacancy_property: write_vacancy("待查證", vacancy_property)}})
    if required - seen:
        raise ValueError("Missing currently qualified or resumed rows; finish paginating before writing")
    return targets


def resolve(target, run_started_at, observation, schema=None, field_map=None):
    if not target.get("schema_key") and schema is None:
        if target["url_property"] != "職缺連結" or target["vacancy_property"] != "職缺狀態":
            raise ValueError("Rebuild the legacy target from the fetched schema before resolving")
        return _resolve(target, run_started_at, observation)
    if schema is None:
        raise ValueError("Resolve requires the same fetched schema used to prepare targets")
    binding = JobSchema(schema, field_map)
    if binding.signature != target.get("schema_key"):
        raise ValueError("Schema changed after preparation; reconcile before writing")
    normalized = dict(target, url_property="職缺連結", vacancy_property=binding.status_key,
                      previous=binding.read(target["previous"]))
    result = _resolve(normalized, run_started_at, observation)
    result["properties"] = binding.write(result["properties"])
    return result


def _resolve(target, run_started_at, observation):
    at = stamp(observation["attempted_at"])
    if at < stamp(run_started_at):
        raise ValueError("Every target needs a fresh attempt in this run")
    previous_check = target["previous"].get(CHECKED)
    if previous_check:
        older = at.date().isoformat() < previous_check if len(previous_check) == 10 else at < stamp(previous_check)
        if older:
            raise ValueError("Older check cannot replace a newer vacancy observation")
    field = target["vacancy_property"]
    verdict = observation["outcome"]
    note = observation.get("reason", "").strip()
    if not note:
        raise ValueError("Record the observed evidence or specific failure")
    patch = {field: write_vacancy("待查證", field)}
    if verdict != "unconfirmed":
        if not target["url"] or job_url(observation["requested_url"]) != job_url(target["url"]):
            raise ValueError("Recheck must visit the saved direct job URL")
        evidence = observation.get("link_evidence", {})
        if verdict == "open":
            if observation.get("open_signal") not in {"application_available", "employer_accepting_applications"}:
                raise ValueError("Need an observed open hiring signal")
            url = posting_url({"url": evidence["final_url"], "title": target["title"],
                               "employer": target["employer"]}, evidence)
            if job_url(target["url"]) != url and (not target.get("requisition") or
                    target["requisition"] != evidence.get("requisition")):
                raise ValueError("A changed URL requires the same verified employer requisition")
            patch.update({field: write_vacancy("開放", field, evidence["kind"]), target["url_property"]: url})
        elif verdict == "closed":
            # A generic redirect, auth wall or labeled network error is insufficient.
            if job_url(observation["final_url"]) != job_url(target["url"]):
                raise ValueError("Redirect alone is not closure")
            if observation.get("http_status") not in {404, 410} and not observation.get("closed_notice", "").strip():
                raise ValueError("Need explicit closed notice or confirmed posting-specific HTTP 404/410")
            patch[field] = write_vacancy("已關閉", field)
            previous = target["previous"]
            if read_vacancy(previous, field) != "已關閉" or not previous.get(CLOSED):
                patch.update({CLOSED: at.isoformat(), "date:下架確認:is_datetime": 1})
        else:
            raise ValueError("Unknown vacancy check outcome")
        patch.update({CHECKED: at.isoformat(), "date:最近查核:is_datetime": 1})
    return {"page_id": target["page_id"], "properties": patch, "outcome": verdict,
            "attempted_at": at.isoformat(), "evidence": note}


def audit(targets, outcomes):
    expected = {item["page_id"] for item in targets}
    observed = [item["page_id"] for item in outcomes]
    if len(observed) != len(set(observed)) or set(observed) != expected:
        raise ValueError("Every qualified target needs exactly one read-back outcome")
    return {"checked": len(observed), "partial": any(item["outcome"] == "unconfirmed" for item in outcomes)}


if __name__ == "__main__":
    try:
        data = json.load(sys.stdin)
        if sys.argv[1:] == ["prepare"]:
            result = prepare(**data)
        elif sys.argv[1:] == ["resolve"]:
            result = resolve(**data)
        elif sys.argv[1:] == ["audit"]:
            result = audit(**data)
        else:
            sys.exit("Use prepare, resolve or audit")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError) as error:
        sys.exit(str(error))

