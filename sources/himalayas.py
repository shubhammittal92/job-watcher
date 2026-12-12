"""Himalayas remote-job board (himalayas.app/jobs/api public JSON, no key).

The feed is large (100k+ jobs), so we read the newest page(s) only and keep engineering roles
whose location restrictions allow an India-based applicant. Description and a stable guid are
inline; no detail() call is needed.
"""
from .common import http_json, strip_html, india_remote_eligible

# Himalayas parentCategories that map to software engineering.
ENG_CATEGORIES = {"software engineering", "engineering", "devops & sysadmin", "data", "all others"}


def _eligible(restrictions):
    """restrictions is a list; empty = worldwide = eligible. Eligible if ANY entry allows India."""
    if not restrictions:
        return True
    return any(india_remote_eligible(r) for r in restrictions)


def _is_eng(job):
    cats = [str(x).lower() for x in (job.get("parentCategories") or []) + (job.get("categories") or [])]
    if any("engineer" in x or "developer" in x or "software" in x or "devops" in x or "backend" in x
           or "full stack" in x or "frontend" in x for x in cats):
        return True
    return not cats   # keep uncategorised; the title filter will still gate it


def fetch(c):
    pages = int(c.get("pages", 8))          # ~20 jobs/page; 8 pages = ~160 newest jobs
    out, cursor = [], None
    for _ in range(pages):
        url = "https://himalayas.app/jobs/api?limit=20" + (f"&cursor={cursor}" if cursor else "")
        d = http_json(url)
        js = d.get("jobs", [])
        if not js:
            break
        for j in js:
            if not _is_eng(j) or not _eligible(j.get("locationRestrictions")):
                continue
            guid = j.get("guid") or j.get("applicationLink") or ""
            if not guid:
                continue
            emp = (j.get("companyName") or "").strip()
            role = (j.get("title") or "").strip()
            desc = strip_html(j.get("description") or j.get("excerpt") or "")[:6000]
            region = ", ".join(j.get("locationRestrictions") or []) or "worldwide"
            out.append({
                "id": guid,
                "title": f"{emp} \u2014 {role}" if emp else role,
                "location": "Remote (India eligible)",
                "url": j.get("applicationLink") or guid,
                "desc": f"Remote. Candidate location: {region} (open to India).\n{desc}",
            })
        cursor = d.get("nextCursor")
        if not cursor:
            break
    return out
