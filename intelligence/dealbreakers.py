# intelligence/dealbreakers.py
"""
Your dealbreakers, checked the moment a job is saved: no AI call, no browser.
A job that hits one is skipped straight away (with the reason on its timeline)
instead of sitting in the Inbox, being scored, and only failing pre-flight
when the queue reaches it.

  blocked company     company_blacklist (the same rule pre-flight uses)
  salary too low      min_salary_lpa, against the listed salary when it can be
                      read with confidence (the same parser pre-flight uses)
  title word          skip_title_words: any of these whole words in the title
                      ("intern", "sales", "php")
  work mode           search_work_mode: any | remote (remote jobs only) |
                      remote_or_cities (remote, or one of your search places)
  sponsorship         your profile says you need visa sponsorship and the
                      listing says it doesn't sponsor
  experience gap      skip_experience_gap: the listing asks for this many more
                      years than you have (0 = off). Only when your profile
                      has a real number of years (0 there means "not filled in")

Every rule fails SAFE, like pre-flight: when it can't tell (no salary, no
location, no years in the listing) the job is kept. A wrongly kept job costs a
look; a wrongly dropped one is lost without you ever seeing it.

check(job, flat, read) -> "reason" | None
  job    the job dict the sources produce (title, company, location, salary,
         description)
  flat   the profile's flat dict (ProfileDB.summary()["_flat"])
  read   SettingsDB.read
"""

import json
import re

WORK_MODES = ("any", "remote", "remote_or_cities")
MAX_TITLE_WORDS = 60
MAX_GAP = 30

_REMOTE_RX = re.compile(r"\b(remote|anywhere|work from home|wfh|distributed|worldwide)\b", re.I)
_NO_SPONSOR_RX = re.compile(
    r"(not|unable to|cannot|can't|won't|will not|do not|does not|don't)\s+(offer|provide|support|sponsor)\w*"
    r"(\s+\w+){0,3}\s+(visa\s+)?sponsorship"
    r"|no\s+(visa\s+)?sponsorship"
    r"|sponsorship\s+(is\s+)?not\s+(available|offered|provided)"
    r"|without\s+(the\s+need\s+for\s+)?(current\s+or\s+future\s+)?(visa\s+)?sponsorship",
    re.I)
# "5+ years of experience", "minimum 7 years experience", "at least 6 years' experience", "8-10 years of exp"
_YEARS_RX = re.compile(
    r"(?:minimum(?:\s+of)?|at\s+least|min\.?)?\s*(\d{1,2})\s*(?:\+|plus)?\s*(?:-|to|–)?\s*(?:\d{1,2})?\s*"
    r"(?:\+\s*)?years?[’']?\s*(?:of\s+)?(?:relevant\s+|professional\s+|industry\s+|hands[- ]on\s+|work\s+)?"
    r"(?:experience|exp\b)",
    re.I)
_ALIASES = (("bangalore", "bengaluru"), ("gurgaon", "gurugram"), ("bombay", "mumbai"), ("calcutta", "kolkata"),
            ("madras", "chennai"), ("new delhi", "delhi"), ("delhi ncr", "delhi"), ("trivandrum", "thiruvananthapuram"),
            ("cochin", "kochi"), ("poona", "pune"))


# ── cleaning the settings (server/routes/settings.py) ─────────────

def clean_title_words(value: str) -> str:
    """'Sales, intern\nPHP' -> 'sales\nintern\nphp'. ValueError when too long."""
    words = []
    for part in re.split(r"[\n,]", (value or "").replace("\r", "\n")):
        w = part.strip().lower()
        if w and w not in words:
            if len(w) > 60:
                raise ValueError("Each title word to skip can be 60 characters at most")
            words.append(w)
    if len(words) > MAX_TITLE_WORDS:
        raise ValueError(f"At most {MAX_TITLE_WORDS} title words to skip")
    return "\n".join(words)


def clean_work_mode(value: str) -> str:
    v = (value or "").strip().lower() or "any"
    if v not in WORK_MODES:
        raise ValueError(f"search_work_mode must be one of: {', '.join(WORK_MODES)}")
    return v


def clean_gap(value) -> str:
    try:
        n = int(float(str(value).strip() or 0))
    except ValueError:
        raise ValueError("skip_experience_gap must be a whole number of years (0 turns it off)") from None
    if not 0 <= n <= MAX_GAP:
        raise ValueError(f"skip_experience_gap must be between 0 and {MAX_GAP}")
    return str(n)


# ── the rules ─────────────────────────────────────────────────────

def _title_word(title: str, words_text: str) -> str | None:
    t = " " + re.sub(r"[^a-z0-9+#.]+", " ", (title or "").lower()) + " "
    for w in (words_text or "").split("\n"):
        w = w.strip().lower()
        if not w:
            continue
        needle = " " + re.sub(r"[^a-z0-9+#.]+", " ", w).strip() + " "
        if needle.strip() and needle in t:
            return w
    return None


def _places(flat: dict) -> list[str]:
    try:
        places = json.loads(flat.get("search_locations") or "[]")
    except ValueError:
        return []
    return [str(p).strip() for p in places if isinstance(p, str) and str(p).strip()] if isinstance(places, list) else []


def _norm_place(s: str) -> str:
    s = " " + re.sub(r"[^a-z ]+", " ", (s or "").lower()) + " "
    for a, b in _ALIASES:
        s = s.replace(f" {a} ", f" {b} ")
    return re.sub(r"\s+", " ", s).strip()


def _work_mode(job: dict, flat: dict, mode: str) -> str | None:
    if mode == "any":
        return None
    loc = (job.get("location") or "").strip()
    if _REMOTE_RX.search(loc) or _REMOTE_RX.search((job.get("title") or "")):
        return None
    if not loc:
        return None                                   # can't tell: keep
    if mode == "remote":
        return f"not remote ({loc})"
    nloc = _norm_place(loc)
    for p in _places(flat):
        np = _norm_place(p)
        if np and np != "remote" and (np in nloc or nloc in np):
            return None
    return f"not remote and not in your places ({loc})"


def required_years(text: str) -> int | None:
    """The smallest 'N years of experience' the listing asks for, or None."""
    found = []
    for m in _YEARS_RX.finditer(text or ""):
        try:
            n = int(m.group(1))
        except (TypeError, ValueError):
            continue
        if 0 < n <= 40:
            found.append(n)
    return min(found) if found else None


def _experience(job: dict, flat: dict, gap: int) -> str | None:
    if gap <= 0:
        return None
    try:
        have = float(flat.get("experience_years") or 0)
    except (TypeError, ValueError):
        return None
    if have <= 0:
        return None                                   # "0" is the unfilled placeholder
    need = required_years(f"{job.get('title', '')}\n{(job.get('description') or '')[:6000]}")
    if need is None or need - have < gap:
        return None
    return f"asks for {need}+ years of experience; you have {have:g}"


def _sponsorship(job: dict, flat: dict) -> str | None:
    if str(flat.get("require_sponsorship") or "").strip().lower() not in ("yes", "true", "y"):
        return None
    if _NO_SPONSOR_RX.search((job.get("description") or "")[:20000]):
        return "the listing says it doesn't sponsor visas, and you need sponsorship"
    return None


def check(job: dict, flat: dict, read, *, basic: bool = True) -> str | None:
    """The first dealbreaker the job hits, as a short reason, or None. With
    basic=False the blacklist and salary floor are left out (pre-flight has its
    own rules for those)."""
    from applier.preflight import blacklisted_entry, parse_salary_lpa

    if basic:
        entry = blacklisted_entry(job.get("company", ""), read("company_blacklist", "") or "")
        if entry:
            return f"company is on your blacklist ({entry})"

        try:
            floor = max(0.0, float(str(read("min_salary_lpa", "0")).strip() or 0))
        except (TypeError, ValueError):
            floor = 0.0
        listed = (job.get("salary") or "").strip()
        if floor > 0 and listed:
            parsed = parse_salary_lpa(listed)
            if parsed is not None and parsed[1] < floor:
                return f"salary tops out at {parsed[1]:g} LPA, below your floor of {floor:g} LPA"

    word = _title_word(job.get("title", ""), read("skip_title_words", "") or "")
    if word:
        return f"title contains \"{word}\""

    try:
        mode = clean_work_mode(read("search_work_mode", "any"))
    except ValueError:
        mode = "any"
    why = _work_mode(job, flat, mode)
    if why:
        return why

    why = _sponsorship(job, flat)
    if why:
        return why

    try:
        gap = int(clean_gap(read("skip_experience_gap", "0")))
    except ValueError:
        gap = 0
    return _experience(job, flat, gap)
