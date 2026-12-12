"""RemoteOK remote-job board (remoteok.com/api public JSON, no key).

The API returns a legal-notice object as element 0, then one object per job. Description is
inline. Only India-eligible roles are kept (location worldwide/Asia/India/unrestricted);
US-only / Europe-only / single-foreign-country postings are dropped.
"""
from .common import http_json, strip_html, india_remote_eligible


def fetch(c):
    data = http_json("https://remoteok.com/api")
    out = []
    for j in data:
        if not isinstance(j, dict) or "legal" in j:   # element 0 is the API legal notice
            continue
        jid = str(j.get("id") or j.get("slug") or "")
        if not jid:
            continue
        region = j.get("location") or ""
        if not india_remote_eligible(region):
            continue
        emp = (j.get("company") or "").strip()
        role = (j.get("position") or j.get("title") or "").strip()
        desc = strip_html(j.get("description", ""))[:6000]
        tags = " ".join(j.get("tags") or [])
        out.append({
            "id": jid,
            "title": f"{emp} \u2014 {role}" if emp else role,
            "location": "Remote (India eligible)",
            "url": j.get("url") or j.get("apply_url") or "",
            "desc": f"Remote. Candidate location: {region or 'worldwide'} (open to India). {tags}\n{desc}",
        })
    return out
