"""Build optional decision fields from observed job evidence; never update verification timestamps."""
import re
from datetime import date, datetime, timezone
from urllib.parse import urlsplit

from job_schema import FIELDS, options

TERMS = {"employment": "雇用類型", "level": "職級", "start": "到職條件",
         "work_rights": "工作資格原文", "pay": "薪資資訊", "work_mode": "工作方式",
         "posted": "刊登依據", "closing": "截止依據"}
DATES = {"posted": "刊登日期", "closing": "截止日期"}
FIELDS_TYPES = {field: "text" for field in [*TERMS.values(), "要求摘要", "符合與缺口", "建議下一步", "到職適配"]}
FIELDS_TYPES.update({"建議優先度": "select", "刊登日期": "date", "截止日期": "date"})
WEIGHTS = {"duty": "工作內容", "required": "必要", "preferred": "加分"}


def exact_date(raw):
    """Calendar dates from explicit, unambiguous employer wording; no inferred year."""
    value = raw.strip()
    iso = re.fullmatch(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})日?", value)
    try:
        if iso:
            return date(*map(int, iso.groups())).isoformat()
        if re.fullmatch(r"\d{4}-\d\d-\d\dT.+", value):
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return None
    for fmt in ("%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def evidence(item, direct_url):
    quotation = item.get("quote")
    if not isinstance(quotation, str) or not quotation.strip() or item.get("url") != direct_url:
        raise ValueError("Evidence needs a short exact excerpt and the observed direct posting URL")
    return quotation.strip()


def evidence_times(decision, direct_url, observation_time):
    """Return each field's actual source/time for the run history, without advancing row dates."""
    def parse(text):
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("Evidence time must include its UTC offset")
        return parsed.astimezone(timezone.utc)
    current = parse(observation_time)
    entries = [(str(i), item) for i, item in enumerate(decision.get("requirements", []))]
    entries = [("requirement:" + key, item) for key, item in entries]
    entries.extend((key, item) for key, item in decision.get("terms", {}).items() if item is not None)
    result = {}
    for key, item in entries:
        evidence(item, direct_url)
        at = parse(item.get("observed_at", observation_time))
        if at > current:
            raise ValueError("Historical source evidence cannot postdate the current observation")
        result[key] = {"url": direct_url, "observed_at": at.isoformat()}
    return result


def column_map(schema, aliases):
    aliases = aliases or {}
    if set(aliases) - FIELDS_TYPES.keys():
        raise ValueError("Unknown decision field mapping")
    protected = set(FIELDS) | {a for spec in FIELDS.values() for a in spec[1:]}
    protected |= {"備註", "個人筆記", "符合度", "要求年資", "工作簽證線索", "最近執行", "首次發現註記"}
    columns = {}
    for name, expected in FIELDS_TYPES.items():
        actual = aliases.get(name, name)
        if actual in protected or actual in columns.values():
            raise ValueError("Decision output collides with an existing or user-owned field")
        if schema is not None:
            if actual not in schema:
                continue
            spec = schema[actual]
            spec = {"type": spec} if isinstance(spec, str) else spec
            kind = spec["type"].lower()
            if ("text" if kind == "rich_text" else kind) != expected:
                raise ValueError("Incompatible enrichment property: " + actual)
            if expected == "select" and not {"優先", "一般", "稍後"}.issubset(options(spec)):
                raise ValueError("Unsupported decision priority options")
        columns[name] = actual
    return columns


def build(decision, direct_url, existing, schema=None, field_map=None):
    """Return a narrow property patch and unresolved facts for this run's history.

    Pass the exact verified direct URL. Missing evidence is intentionally omitted.
    The user can retain old schemas; unavailable additive properties are reported.
    """
    if not direct_url or urlsplit(direct_url).scheme not in {"https", "http"}:
        raise ValueError("Resolve the job's verified direct URL before writing decision fields")
    columns = column_map(schema, field_map)
    values, unresolved = {}, {}
    requirements = decision.get("requirements", [])
    if requirements:
        lines = []
        for item in requirements:
            if item.get("weight") not in WEIGHTS:
                raise ValueError("Distinguish duties, hard requirements and preferences")
            lines.append(WEIGHTS[item["weight"]] + "：" + evidence(item, direct_url))
        values["要求摘要"] = "\n".join(lines) + "\n" + direct_url
    fit = decision.get("fit", {})
    matched, gaps = fit.get("matched", []), fit.get("gaps", [])
    if not all(isinstance(group, list) and all(isinstance(i, str) and i.strip() for i in group)
               for group in (matched, gaps)):
        raise ValueError("Provide explicit matching evidence and candidate gaps as lists")
    if matched or gaps:
        values["符合與缺口"] = "\n".join(label + "：" + "、".join(items)
                                        for label, items in (("符合", matched), ("待核對或落差", gaps)) if items)
    if fit.get("next_action"):
        values["建議下一步"] = fit["next_action"]
    if fit.get("priority"):
        if fit["priority"] not in ("優先", "一般", "稍後"):
            raise ValueError("Invalid suggested decision priority")
        values["建議優先度"] = fit["priority"]
    terms = decision.get("terms", {})
    for key, item in terms.items():
        if key not in TERMS:
            raise ValueError("Unknown employment term: " + key)
        if item is None:
            continue
        quote = evidence(item, direct_url)
        disclosure = ""
        if key == "pay":
            # Keep employer wording even when it cannot support a comparable numeric salary.
            currency, period = item.get("currency", ""), item.get("period", "")
            currency_words = (currency, *{"TWD": ("NT$", "新台幣", "新臺幣"), "USD": ("US$", "美元"),
                                          "HKD": ("HK$", "港幣"), "EUR": ("€",)}.get(currency, ()))
            literal_period = item.get("period_wording", "").strip()
            valid_currency = re.fullmatch(r"[A-Z]{3}", currency) and any(
                word.casefold() in quote.casefold() for word in currency_words)
            valid_period = (period in {"hour", "day", "week", "month", "year", "one_time"}
                            and literal_period and literal_period.casefold() in quote.casefold())
            if not (valid_currency and valid_period and re.search(r"\d", quote)):
                missing = []
                if not re.search(r"\d", quote):
                    missing.append("金額範圍未揭露")
                elif not re.search(r"\d[\d,.]*\s*[kKmM萬千]?\s*(?:[-–—~～至到]|\bto\b)\s*[^\d\s]*\s*\d",
                                   quote, re.IGNORECASE):
                    missing.append("完整薪資區間未確認")
                if not valid_period:
                    missing.append("計薪週期未確認")
                if not valid_currency and re.search(r"\d", quote):
                    missing.append("幣別未另確認")
                disclosure = "\n" + "；".join(missing)
                unresolved["薪資資訊"] = {"observed": quote, "source": direct_url, "unconfirmed": missing}
        if key in DATES:
            value = exact_date(quote)
            typed = DATES[key]
            old_date = existing.get("date:" + columns.get(typed, typed) + ":start")
            if value:
                values[typed] = value
            else:
                unresolved[typed] = {"observed": quote, "source": direct_url}
                if old_date:
                    continue  # Keep the old verified date and its supporting evidence together.
        values[TERMS[key]] = quote + disclosure + "\n" + direct_url
        if key == "pay" and disclosure:
            previous = existing.get(columns.get("薪資資訊", "薪資資訊"))
            if previous and previous != values["薪資資訊"]:
                unresolved["薪資資訊"]["previously_saved"] = previous
    compatibility = decision.get("start_fit")
    if compatibility:
        status = compatibility["status"]
        if status not in {"符合", "不符合", "待確認"}:
            raise ValueError("Invalid start compatibility result")
        if status != "待確認" and (not terms.get("start") or not compatibility.get("candidate_basis")):
            raise ValueError("Start compatibility needs both employer terms and a confirmed candidate constraint")
        if not compatibility.get("reason"):
            raise ValueError("Give the basis of the start assessment")
        values["到職適配"] = status + "：" + compatibility["reason"]
    patch = {}
    for name, value in values.items():
        if name not in columns:
            unresolved[name] = {"reason": "target property unavailable", "value": value}
            continue
        column = columns[name]
        is_date = FIELDS_TYPES[name] == "date"
        field = "date:" + column + ":start" if is_date else column
        if existing.get(field) != value:
            patch[field] = value
            if is_date:
                patch["date:" + column + ":is_datetime"] = 0
    return patch, unresolved

