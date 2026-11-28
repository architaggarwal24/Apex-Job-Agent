# applier/origin.py
"""
Where an application may be filled in. The job's own page is opened, its Apply
button is clicked, and the form that appears is filled with your profile and
resume. Before anything is typed, the page the button led to must be one of:

  * the site of the page being applied on (job["url"], usually the company's
    ATS form - applier/target.py) or of the listing it was found on
    (job["listing_url"])
  * a known application or job-board site (KNOWN_APPLY_SITES: Greenhouse,
    Lever, Workday, LinkedIn ...)
  * the hiring company's own site, judged by its name (careers.acme.com for
    "Acme Corp")

Anywhere else, the pass stops before filling a single field and says where the
button led, so a listing cannot pass your details to a look-alike page. The
browser agent on the runner (runner/agent.py) is held to the same list of sites.

Pure helpers, no I/O.
"""

import re
from urllib.parse import urlsplit

KNOWN_APPLY_SITES = (
    "greenhouse.io", "lever.co", "myworkdayjobs.com", "myworkday.com", "workday.com", "ashbyhq.com",
    "smartrecruiters.com", "icims.com", "jobvite.com", "bamboohr.com", "workable.com", "recruitee.com",
    "breezy.hr", "teamtailor.com", "personio.de", "personio.com", "successfactors.com", "taleo.net",
    "oraclecloud.com", "darwinbox.in", "keka.com", "zohorecruit.com", "zohorecruit.in", "freshteam.com",
    "linkedin.com", "indeed.com", "naukri.com", "instahyre.com", "wellfound.com", "cutshort.io",
)
_SECOND_LEVEL = {"co", "com", "net", "org", "ac", "gov", "edu"}
# Words in company names that say nothing about the company's domain.
_NAME_NOISE = {"inc", "ltd", "llc", "llp", "plc", "pvt", "private", "limited", "corp", "corporation", "co",
               "company", "group", "the", "technologies", "technology", "tech", "solutions", "services",
               "software", "labs", "india", "global", "systems", "and"}


def site_of(host: str) -> str:
    """boards.greenhouse.io -> greenhouse.io; jobs.tata.co.in -> tata.co.in."""
    parts = [p for p in (host or "").lower().strip(".").split(".") if p]
    if len(parts) >= 3 and parts[-2] in _SECOND_LEVEL and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


def host_of(url: str) -> str:
    try:
        return (urlsplit(url or "").hostname or "").lower()
    except ValueError:
        return ""


def is_web_url(url: str) -> bool:
    """Only http(s) pages are ever opened for an application (no file:, javascript:, data: ...)."""
    try:
        parts = urlsplit((url or "").strip())
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def _on(host: str, site: str) -> bool:
    return bool(site) and (host == site or host.endswith("." + site))


def _company_words(company: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", (company or "").lower())
    return [w for w in words if w not in _NAME_NOISE and len(w) >= 3]


_LEGAL = {"inc", "ltd", "llc", "llp", "plc", "pvt", "private", "limited", "corp", "corporation", "co", "the"}
_CAREER_WORDS = ("", "careers", "career", "jobs", "hq", "inc", "corp", "group", "global", "india", "tech", "hr")


def is_company_site(host: str, company: str) -> bool:
    """careers.acme.com, acme-corp.io or acmejobs.in for "Acme Corp": the site's name (before its
    suffix) is exactly the company's name, its first distinctive word, or that word plus a careers
    word. Not looser than that: acme-jobs-portal-login.com is someone else's site."""
    words = _company_words(company)
    if not words or not host:
        return False
    name = site_of(host).split(".")[0].replace("-", "")
    full = "".join(w for w in re.findall(r"[a-z0-9]+", company.lower()) if w not in _LEGAL)    # acmetechnologies
    return name in ("".join(words), full) or any(name == words[0] + w for w in _CAREER_WORDS)


def allowed_sites(job: dict) -> list[str]:
    """The sites a form for this job may be filled on (the company's own site aside)."""
    sites = []
    for key in ("url", "listing_url"):
        s = site_of(host_of((job or {}).get(key) or ""))
        if s and s not in sites:
            sites.append(s)
    return sites + [s for s in KNOWN_APPLY_SITES if s not in sites]


def landing_problem(page_url: str, job: dict) -> str | None:
    """None when the page may be filled in for this job, else why not (in words)."""
    if not is_web_url(page_url):
        return f"The Apply button led to a page that is not a web address ({(page_url or '')[:60]}). Nothing was filled in."
    host = host_of(page_url)
    if any(_on(host, s) for s in allowed_sites(job)) or is_company_site(host, (job or {}).get("company", "")):
        return None
    where = site_of(host_of((job or {}).get("url") or "")) or "the job's site"
    return (f"The Apply button led to {host}, which is not {where}, a known application site or "
            f"{(job or {}).get('company') or 'the company'}'s own site, so nothing was filled in. "
            f"Open the job yourself to check where it applies, or apply there by hand.")
