# applier/convert.py
"""
Fitting an answer you have to the shape a form asks for. Pure functions, no
browser, no LLM: what the answer bank, the universal filler and the adapters
call before giving up on a dropdown or typing a value in the wrong unit.

match_option(answer, options, label="")
    The option that says the same thing as `answer`, or None. On top of plain
    spelling (answers.fit_to_options does that) it understands:
      yes / no         "Yes" picks "Yes, I am authorised to work in India"
      notice period    "30" / "1 month" / "Immediate" against "15 days",
                       "1 Month", "2-3 months", "Immediately", "More than 3
                       months"; a value that falls BETWEEN two options (45
                       days among 30 / 60) is not rounded either way: None
      ranges           "4" years against "0-2 years", "3-5 years", "5+ years";
                       "12" LPA against "10-15 LPA", "Above 15 LPA"
    It never guesses: an answer no option contains is None, and the caller
    asks you instead of picking the first option.

convert_for_label(value, key, label)
    A profile fact in the unit the question asks for: notice period in days
    when the label says months or weeks, a salary in lakhs when the label says
    rupees per year or per month. None when the label's unit is foreign (USD)
    or unknown, so the value is left as it was.
"""

import re

YES_WORDS = ("yes", "y", "true", "i am", "i do", "i will", "i have")
NO_WORDS = ("no", "n", "false", "i am not", "i do not", "i don't", "i will not", "i won't")

_NUM = r"(\d+(?:\.\d+)?)"
_DAY_UNITS = {"day": 1, "days": 1, "d": 1, "week": 7, "weeks": 7, "wk": 7, "wks": 7, "w": 7,
              "month": 30, "months": 30, "mo": 30, "mos": 30, "mon": 30, "m": 30}
_IMMEDIATE_RX = re.compile(r"\b(immediate(ly)?|right away|asap|no notice|already serving|currently not employed|0 days)\b", re.I)
_NOTICE_LABEL_RX = re.compile(r"\b(notice|join|joining|start date|availability|available to start|how soon)\b", re.I)
_YEARS_LABEL_RX = re.compile(r"\b(years?|experience|exp)\b", re.I)
_SALARY_LABEL_RX = re.compile(r"\b(ctc|salary|compensation|pay|lpa|package|remuneration)\b", re.I)
_FOREIGN_RX = re.compile(r"(\$|€|£|\b(usd|eur|gbp|aud|cad|sgd|aed|dollars?|euros?|pounds?)\b)", re.I)


def _f(s) -> float | None:
    try:
        return float(str(s).replace(",", ""))
    except (TypeError, ValueError):
        return None


# ── yes / no ──────────────────────────────────────────────────────

def _yes_no(text: str) -> str | None:
    t = re.sub(r"[^a-z' ]+", " ", (text or "").lower()).strip()
    for w in sorted(NO_WORDS, key=len, reverse=True):             # "i am not" before "i am"
        if t == w or t.startswith(w + " "):
            return "no"
    for w in sorted(YES_WORDS, key=len, reverse=True):
        if t == w or t.startswith(w + " "):
            return "yes"
    return None


# ── amounts and ranges ────────────────────────────────────────────

def days(text) -> float | None:
    """A notice period in days: '30', '30 days', '1 month', '2 weeks',
    'Immediate' (0), '1.5 months'. None when there is no number and no
    'immediate'."""
    t = str(text or "").strip().lower()
    if not t:
        return None
    if _IMMEDIATE_RX.search(t):
        return 0.0
    m = re.search(_NUM + r"\s*([a-z]+)?", t)
    if not m:
        return None
    n = float(m.group(1))
    unit = (m.group(2) or "days").rstrip(".")
    return n * _DAY_UNITS.get(unit, 1 if unit not in ("year", "years", "yr", "yrs") else 365)


def _to_unit(text: str, kind: str) -> float | None:
    if kind == "days":
        return days(text)
    m = re.search(_NUM, str(text or "").replace(",", ""))
    if not m:
        return None
    v = float(m.group(1))
    if kind == "lpa" and re.search(r"\b(cr|crore)s?\b", str(text).lower()):
        v *= 100
    return v


def option_range(option: str, kind: str) -> tuple[float, float] | None:
    """(low, high) an option covers, in days / years / LPA. 'Immediate' is
    (0, 0); '3-5 years' (3, 5); '5+ years' and 'More than 5' (5, inf); 'Less
    than 1 year' and 'Up to 15 days' (0, n); '30 days' (30, 30)."""
    t = str(option or "").strip().lower().replace("–", "-").replace("—", "-")
    if not t:
        return None
    if kind == "days" and _IMMEDIATE_RX.search(t) and not re.search(r"\d", t):
        return (0.0, 0.0)
    unit = ""
    if kind == "days":
        um = re.search(r"\b(days?|weeks?|wks?|months?|mos?)\b", t)
        unit = um.group(1) if um else ""

    def conv(n: str) -> float:
        return days(f"{n} {unit}") if kind == "days" else (float(n) * (100 if re.search(r"\bcr", t) else 1))

    m = re.search(_NUM + r"\s*(?:[a-z]+\s*)?(?:-|to)\s*" + _NUM, t)
    if m:
        lo, hi = conv(m.group(1)), conv(m.group(2))
        return (min(lo, hi), max(lo, hi))
    m = re.search(_NUM, t)
    if not m:
        return None
    n = conv(m.group(1))
    if re.search(r"(\+|\bplus\b|more than|above|over|greater than|>|at least|or more|and above|minimum)", t):
        return (n, float("inf"))
    if re.search(r"(less than|under|below|<|up ?to|upto|or less|within|max(imum)?|not more than)", t):
        return (0.0, n)
    return (n, n)


def _kind(answer: str, options: list[str], label: str) -> str | None:
    joined = " ".join(options).lower()
    if _NOTICE_LABEL_RX.search(label or "") or re.search(r"\b(immediate|days?|weeks?|months?)\b", joined) \
            and not _YEARS_LABEL_RX.search(label or ""):
        if re.search(r"\b(immediate|days?|weeks?|months?)\b", joined + " " + (answer or "").lower()):
            return "days"
    if _SALARY_LABEL_RX.search(label or "") or re.search(r"\b(lpa|lakhs?|lacs?|ctc)\b", joined):
        return None if _FOREIGN_RX.search(joined) else "lpa"
    if _YEARS_LABEL_RX.search(label or "") or re.search(r"\b(years?|yrs?)\b", joined):
        return "years"
    if re.search(r"\d", joined) and re.fullmatch(r"\s*\d+(\.\d+)?\s*", answer or ""):
        return "number"
    return None


def match_option(answer, options, label: str = "") -> str | None:
    """The option meaning the same as `answer` (see the module docstring), or None."""
    ans = str(answer or "").strip()
    opts = [str(o).strip() for o in options or [] if str(o).strip()]
    if not ans or not opts:
        return None
    for o in opts:
        if o.casefold() == ans.casefold():
            return o

    yn = _yes_no(ans)
    if yn:
        picks = [o for o in opts if _yes_no(o) == yn]
        if len(picks) == 1:
            return picks[0]
        if picks:
            return None                                   # two different "yes" options: not ours to choose

    kind = _kind(ans, opts, label)
    if kind is None:
        return None
    v = _to_unit(ans, kind)
    if v is None:
        return None
    ranged = [(o, option_range(o, kind)) for o in opts]
    ranged = [(o, r) for o, r in ranged if r is not None]
    inside = [(o, r) for o, r in ranged if r[0] <= v <= r[1]]
    if inside:
        # On a boundary ("3" in "1-3" and in "3-5"), the option that STARTS there; then the narrowest.
        inside.sort(key=lambda x: (x[1][0] != v, x[1][1] - x[1][0]))
        return inside[0][0]
    # Between two options (a 45-day notice among 30 / 60 / 90): not ours to round. You are asked.
    return None


# ── units for typed answers ───────────────────────────────────────

def convert_for_label(value, key: str, label: str) -> str | None:
    """`value` (a profile fact under `key`) in the unit `label` asks for, or None
    to leave it as it is."""
    v = _f(value)
    lab = (label or "").lower()
    if v is None or not lab:
        return None
    if key == "notice_period_days":
        if re.search(r"\bmonths?\b", lab) and not re.search(r"\bdays?\b", lab):
            return f"{round(v / 30, 1):g}"
        if re.search(r"\bweeks?\b", lab) and not re.search(r"\bdays?\b", lab):
            return f"{round(v / 7, 1):g}"
        return None
    if key in ("current_ctc_lpa", "expected_ctc_lpa"):
        if _FOREIGN_RX.search(lab) or re.search(r"\b(lpa|lakhs?|lacs?|in l)\b", lab):
            return None
        rupees = re.search(r"(₹|\binr\b|\brupees?\b|\brs\.?)", lab)
        if re.search(r"\b(per month|monthly|a month|/ ?month|pm)\b", lab) and rupees:
            return f"{round(v * 100000 / 12):d}"
        if rupees and re.search(r"\b(per annum|annual|yearly|per year|a year|p\.?a\.?|/ ?year)\b|ctc|salary", lab):
            return f"{round(v * 100000):d}"
        return None
    return None


UNIT_KEYS = ("notice_period_days", "current_ctc_lpa", "expected_ctc_lpa")


def fit_fields(fields, flat: dict | None) -> int:
    """After a page is analysed and the answer bank has run: put each value in
    the shape its field asks for. A dropdown or radio value that isn't one of
    its options becomes the option that means it (or nothing, and the field is
    yours to answer when it is mandatory); a profile fact typed in a field that
    asks for another unit is converted. Returns how many fields changed."""
    flat = flat or {}
    changed = 0
    for f in fields:
        ftype = (f.field_type or "").lower()
        value = (f.db_value or "").strip()
        if not value or ftype in ("file", "upload", "checkbox"):
            continue
        if ftype in ("select", "radio") and f.options:
            if any(str(o).strip().casefold() == value.casefold() for o in f.options):
                continue
            from applier.answers import fit_to_options
            fitted = fit_to_options(value, f.options, f.label)
            if fitted is None:
                f.db_value = ""
                f.needs_manual = bool(f.is_required)
            else:
                f.db_value = fitted
            changed += 1
            continue
        key = (f.field_key or "").strip()
        if key in UNIT_KEYS and value == str(flat.get(key, "")).strip():
            converted = convert_for_label(value, key, f.label)
            if converted is not None and converted != value:
                f.db_value = converted
                changed += 1
    return changed
