"""Remotive remote-job board (remotive.com public API, no key).

Board-wide source: one config entry {"name": "...", "ats": "remotive"} reads the whole
software-development feed. Each job carries its description inline, so no detail() call is
needed. Only India-eligible roles (candidate_required_location worldwide/Asia/India/...) are
kept; the real employer is shown in the title since the pipeline labels `company` by source.
"""
from .common import http_json, strip_html, india_remote_eligible

# Software categories on Remotive (slugs from their /api/remote-jobs?category= endpoint).
CATEGORIES = ["software-dev", "devops", "data"]


def fetch(c):
    out, seen = [], set()
    for cat in c.get("categories", CATEGORIES):
        d = http_json(f"https://remotive.com/api/remote-jobs?category={cat}")
        for j in d.get("jobs", []):
            jid = str(j.get("id") or "")
            if not jid or jid in seen:
                continue
            region = j.get("candidate_required_location") or ""
            if not india_remote_eligible(region):
                continue
            seen.add(jid)
            emp = (j.get("company_name") or "").strip()
            role = (j.get("title") or "").strip()
            desc = strip_html(j.get("description", ""))[:6000]
            out.append({
                "id": jid,
                "title": f"{emp} \u2014 {role}" if emp else role,
                "location": "Remote (India eligible)",
                "url": j.get("url", ""),
                # 'India' token makes the remote-eligibility gate in watcher.evaluate pass;
                # truthful because we only kept India-eligible regions above.
                "desc": f"Remote. Candidate location: {region or 'worldwide'} (open to India).\n{desc}",
            })
    return out
