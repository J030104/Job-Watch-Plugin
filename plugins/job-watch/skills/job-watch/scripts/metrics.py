"""Evidence-backed optional numeric fields; existing user edits always win."""
import math
import re


def number(value, field, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(field + " needs a finite native number")
    if value < 0 or maximum is not None and value > maximum:
        raise ValueError(field + " is outside its supported range")
    return value


def enrich(data, direct_url, existing, schema, baseline=None):
    """No credentials/writes. A managed baseline permits only unchanged own values."""
    values = {}
    if data.get("score") is not None:
        score = data["score"]
        if not score.get("basis") or not score.get("candidate_basis"):
            raise ValueError("A score needs explicit matching rationale and candidate evidence")
        values["符合度"] = number(score["value"], "符合度", 10)
    if data.get("required_years") is not None:
        item = data["required_years"]
        if item.get("weight") != "required" or item.get("url") != direct_url or not item.get("quote"):
            raise ValueError("Required years need mandatory wording from the verified posting")
        value = number(item["value"], "要求年資", 100)
        quote = item["quote"].lower()
        if re.search(r"preferred|加分|優先", quote) and not re.search(r"required|must|mandatory|必備|需要", quote):
            raise ValueError("Preferred experience is not a required-year gate")
        suffix = r"[ \t]*\+?[ \t]*(?:years?|yrs?|年)(?:[a-z \t/(),\x27-]*\bexperience\b|[^0-9。;\n]{0,20}經驗)"
        literals = [float(n) for n in re.findall(r"(\d+(?:\.\d+)?)"+suffix, quote)]
        words = {"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10}
        literals += [n for word,n in words.items() if re.search(r"\b"+word+suffix, quote)]
        if value == 0 and (re.fullmatch(r"no\s+work\s+(?:experience|expe?)\.?", quote.strip()) or re.search(r"no (?:prior |work )?experience (?:is )?(?:required|necessary)|experience (?:is )?not required|經驗不拘|無需.*經驗|不需.*經驗", quote)):
            literals.append(0)
        if value not in literals:
            raise ValueError("Do not invent numeric experience from an unspecified requirement")
        values["要求年資"] = value
    patch, gaps, following = {}, {}, dict(baseline or {})
    for field, value in values.items():
        if schema is None or field not in schema:
            gaps[field] = "Optional numeric property is unavailable; no legacy migration"
            continue
        spec = schema[field]
        kind = spec if isinstance(spec, str) else spec["type"]
        if kind.lower() != "number":
            raise ValueError("Do not reinterpret a text or differently scaled score")
        previous = existing.get(field)
        if previous not in (None, "") and previous != value:
            if field not in (baseline or {}) or previous != baseline[field]:
                gaps[field] = "Existing manual value preserved; proposed value: " + str(value)
                continue
        if previous != value:
            patch[field] = value
        following[field] = value
    return patch, gaps, following
