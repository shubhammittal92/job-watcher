"""Location, title and experience filters."""
import re

MULTI_LOC = re.compile(r"\b\d+\s+locations?\b", re.I)


def classify_location(loc, cfg):
    """Return (rank, label) or None. 0=preferred city, 1=acceptable city, 2=India generic, 3=multi, 4=remote, 5=anywhere.

    accept_all_locations=true keeps EVERY role regardless of location (rank 5), for an open/global search.
    """
    if cfg.get("accept_all_locations"):
        raw = (loc or "").strip()
        return 5, (raw[:60] if raw else "Location not stated")
    s = (loc or "").lower()
    found, rank = [], 1
    for city in cfg["preferred_locations"] + cfg["acceptable_locations"]:
        if city in s:
            name = "Bengaluru" if city in ("bangalore", "bengaluru") else city.title()
            if name not in found:
                found.append(name)
            if city in cfg["preferred_locations"]:
                rank = 0
    if "Navi Mumbai" in found and "Mumbai" in found:
        found.remove("Mumbai")
    if found:
        return rank, " / ".join(found)
    if cfg.get("allow_generic_india", True) and re.search(r"\bindia\b", s):
        if not any(c in s for c in cfg["other_india_cities"]):
            return 2, ("Remote (India)" if "remote" in s else "India (city not stated)")
    if MULTI_LOC.search(s):
        return 3, "Multiple locations (check)"
    if cfg.get("include_remote", True) and re.search(r"\bremote\b|\banywhere\b|\bwork from home\b", s):
        return 4, "Remote (verify India eligibility)"
    return None


def slug_text(job_id):
    """Workday ids are URL paths whose slug often carries the real title ('Tech-Lead--...')."""
    sid = str(job_id or "")
    return re.sub(r"[-_/]+", " ", sid) if sid.startswith("/") else ""


def title_ok(title, cfg, extra=""):
    t = title.lower()
    return bool(re.search(cfg["include_title_regex"], t)) and not re.search(cfg["exclude_title_regex"], t + " " + extra.lower())


_RANGE = re.compile(r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:-|–|—|to)\s*(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\b", re.I)


_SINGLE = re.compile(r"(\d{1,2}(?:\.\d)?)\s*(\+|plus|or more|and above|and more)?\s*(?:years?|yrs?)\b", re.I)


_EXP_WORD = re.compile(r"experience|exp\b|professional|hands[- ]on|working in|background", re.I)


_SOFT = re.compile(r"prefer|bonus|nice to have|desirable|good to have|a plus|is a plus|ideal", re.I)


_BOILER = re.compile(r"our company|our team|we have|we've|founded|since \d{4}|combined|years of history|in business", re.I)


def parse_experience(text, relaxed=False):
    """Return (min_years, max_years_or_None) for the dominant requirement, or None if unclear."""
    found, spans = [], []
    for m in _RANGE.finditer(text):
        found.append((m, float(m.group(1)), float(m.group(2))))
        spans.append(m.span())
    for m in _SINGLE.finditer(text):
        if any(a <= m.start() < b for a, b in spans):
            continue
        found.append((m, float(m.group(1)), None))
    reqs = []
    for m, lo, hi in found:
        if lo > 20 or (hi is not None and (hi > 25 or hi < lo)):
            continue
        before = text[max(0, m.start() - 70):m.start()]
        after = text[m.end():m.end() + 70]
        if not relaxed:
            if not _EXP_WORD.search(before + " " + after):
                continue
            sent_before = re.split(r"[.\n;]", before)[-1]   # same sentence only
            sent_after = re.split(r"[.\n;]", after)[0]
            if _SOFT.search(sent_before + " " + sent_after) or _BOILER.search(before + after):
                continue
        reqs.append((lo, hi))
    if not reqs:
        return None
    return max(reqs, key=lambda r: r[0])  # strictest minimum


def experience_verdict(req, cfg):
    """Return (label, text); label in fit|unknown|too_senior|too_junior.

    Strict cap: a role is excluded if ANY part of its stated requirement exceeds
    max_required_years (default 2) -- so 1-3, 2-3, 2-4 and 3-5 are all rejected even though their
    lower bound may be <= 2. fit_slack is deliberately NOT used to widen this cap.
    """
    me = cfg["my_years"]
    cap = cfg.get("max_required_years", 2)
    if req is None:
        return "unknown", "not stated"
    lo, hi = req
    txt = f"{lo:g}-{hi:g} yrs" if hi is not None else f"{lo:g}+ yrs"
    if lo > cap or (hi is not None and hi > cap):
        return "too_senior", txt
    if lo < cfg.get("min_required_years", 0) or (hi is not None and hi < me - 0.5):
        return "too_junior", txt
    return "fit", txt


# ---------- Relevance scoring (A) ----------
def _compiled_skills(cfg):
    out = []
    for s in cfg.get("skills") or []:
        pats = s.get("match") or [re.escape(s["name"].lower())]
        out.append((s["name"], float(s.get("weight", 1)), re.compile("|".join(pats), re.I)))
    return out


def score_job(title, desc, cfg):
    """Return (score, pct, matched_names): sum of weights of configured skills found in title+desc.

    pct is score as a share of the total possible weight. Fully config-driven (config.json 'skills'),
    so nothing about one person's resume is hardcoded here.
    """
    skills = _compiled_skills(cfg)
    if not skills:
        return 0.0, 0, []
    text = (title or "") + "  " + (desc or "")
    matched, score = [], 0.0
    for name, weight, rx in skills:
        if rx.search(text):
            matched.append(name)
            score += weight
    total = sum(w for _, w, _ in skills) or 1
    return score, round(100 * score / total), matched


# ---------- Normalized de-duplication key (B) ----------
_NONWORD = re.compile(r"[^a-z0-9]+")


def _canon(s):
    return re.sub(r"\s+", " ", _NONWORD.sub(" ", (s or "").lower())).strip()


def norm_key(company, title, loc_label):
    """Stable role identity: company | title | location, normalized for case/punctuation/whitespace only.

    Purpose is to catch a TRUE repost -- the same posting returned with a fresh ATS id keeps its exact
    title, so it collapses to the same key and does not ping twice. Seniority and level words are kept
    on purpose, so 'Backend Engineer I' vs 'Backend Engineer II', or 'Backend Engineer' vs 'Senior
    Backend Engineer' vs 'Backend Engineering Manager', stay distinct and are never merged. Different
    cities stay distinct too. The original ATS id and URL remain on the job for traceability.
    """
    return f"{_canon(company)}|{_canon(title)}|{_canon(loc_label)}"
