"""Tests for relevance scoring (A) and normalized repost de-dup (B).

Run with: python test_matching.py   (no test framework needed)
"""
import json
from pathlib import Path

from filters import experience_verdict, norm_key, parse_experience, score_job
from notifier import format_message

CFG = json.loads((Path(__file__).parent / "config.json").read_text())


def test_score_strong_backend_job():
    title = "Backend Software Engineer"
    desc = "Build REST APIs in Java on AWS (Lambda, S3). Experience with Redis caching a plus."
    score, pct, skills = score_job(title, desc, CFG)
    assert score >= CFG["strong_match_min_score"], (score, skills)
    assert "Java" in skills and "AWS / Cloud" in skills and "Redis / Caching" in skills
    assert 0 < pct <= 100


def test_score_weak_unrelated_job():
    score, pct, skills = score_job("Salesforce Administrator", "Manage CRM dashboards and reports.", CFG)
    assert score < CFG["strong_match_min_score"], (score, skills)


def test_experience_cap_strict_2_years():
    # (req tuple) -> expected verdict label under the strict <=2 cap
    cases = {
        (0, 2): "fit",        # 0-2 yrs
        (1, 2): "fit",        # 1-2 yrs
        (2, 2): "fit",        # exactly 2
        (0, 1): "fit",        # 0-1 yrs
        (1, 3): "too_senior",  # 1-3 yrs -> upper bound 3 > 2, excluded
        (2, 3): "too_senior",  # 2-3 yrs
        (2, 4): "too_senior",  # 2-4 yrs
        (3, 5): "too_senior",  # 3-5 yrs
        (3, None): "too_senior",  # 3+ yrs
        (2, None): "fit",     # 2+ yrs -> floor 2, allowed
        None: "unknown",      # unspecified -> included as "not stated"
    }
    for req, expected in cases.items():
        label, _ = experience_verdict(req, CFG)
        assert label == expected, (req, label, expected)


def test_experience_parsed_from_text_then_capped():
    # end-to-end: parse a JD snippet, then apply the cap
    snippets = {
        "Looking for 1-3 years of experience in backend.": "too_senior",
        "Requires 3-5 years of professional experience.": "too_senior",
        "0-2 years of experience building web apps.": "fit",
        "We want engineers with 1-2 years experience.": "fit",
        "Great opportunity for new grads.": "unknown",   # no number stated
    }
    for text, expected in snippets.items():
        req = parse_experience(text)
        label, _ = experience_verdict(req, CFG)
        assert label == expected, (text, req, label, expected)


def test_unknown_experience_is_included():
    assert experience_verdict(None, CFG)[0] == "unknown"
    assert CFG.get("send_unknown_experience", True) is True


def test_fit_slack_cannot_widen_cap():
    # even if fit_slack were large, a 3-5 role must still be rejected
    cfg = dict(CFG, fit_slack=10)
    assert experience_verdict((3, 5), cfg)[0] == "too_senior"
    assert experience_verdict((2, 3), cfg)[0] == "too_senior"


def test_score_is_presence_not_frequency():
    # Java mentioned 10x must not beat Java mentioned once -- scoring is by presence, not count.
    once = score_job("Software Engineer", "We use Java.", CFG)[0]
    many = score_job("Software Engineer", "Java Java Java Java Java Java Java Java Java Java", CFG)[0]
    assert once == many, (once, many)


def test_pct_is_weighted_coverage():
    # pct = matched weight / total weight, never exceeds 100, independent of shortlist odds.
    _, pct_all, _ = score_job(
        "Backend Engineer",
        "Java backend REST microservices on AWS Lambda S3 with Redis caching, React TypeScript, "
        "LLM Bedrock RAG, SQL DynamoDB.", CFG)
    assert pct_all == 100, pct_all
    _, pct_none, _ = score_job("Office Manager", "Scheduling and facilities.", CFG)
    assert pct_none == 0, pct_none


def test_norm_key_collapses_true_repost():
    # identical title + location, different ATS id -> same normalized key (caught as repost).
    a = norm_key("Razorpay", "Backend Engineer", "Bengaluru")
    b = norm_key("Razorpay", "Backend Engineer", "Bengaluru")
    assert a == b


def test_norm_key_keeps_levels_distinct():
    assert norm_key("Acme", "Backend Engineer I", "Hyderabad") != norm_key("Acme", "Backend Engineer II", "Hyderabad")


def test_norm_key_keeps_seniority_distinct():
    assert norm_key("Acme", "Backend Engineer", "Hyderabad") != norm_key("Acme", "Senior Backend Engineer", "Hyderabad")


def test_norm_key_keeps_manager_distinct():
    assert norm_key("Acme", "Backend Engineer", "Hyderabad") != norm_key("Acme", "Backend Engineering Manager", "Hyderabad")


def test_norm_key_keeps_cities_distinct():
    assert norm_key("Acme", "Backend Engineer", "Hyderabad") != norm_key("Acme", "Backend Engineer", "Bengaluru")


def test_format_message_flags_and_sorts_strong_first():
    jobs = [
        {"company": "A", "title": "Backend Engineer", "url": "u1", "loc_rank": 0,
         "loc_label": "Hyderabad", "exp_label": "fit", "exp_text": "1-2 yrs",
         "score": 4, "match_pct": 15, "match_skills": ["Redis / Caching"], "strong": False},
        {"company": "B", "title": "Software Engineer", "url": "u2", "loc_rank": 1,
         "loc_label": "Pune", "exp_label": "fit", "exp_text": "0-2 yrs",
         "score": 15, "match_pct": 56, "match_skills": ["Java", "AWS / Cloud", "Backend / REST APIs"], "strong": True},
    ]
    msg = format_message(jobs, CFG)
    assert "1 strong match" in msg
    assert "\u2b50" in msg
    # strong job (B) must appear before the weak job (A) despite worse location rank
    assert msg.index("B: Software Engineer") < msg.index("A: Backend Engineer")
    assert "Skill match 56%: Java, AWS / Cloud, Backend / REST APIs" in msg


def test_india_remote_eligibility():
    from sources.common import india_remote_eligible
    for ok in ["", "Worldwide", "Anywhere", "India", "Asia", "APAC", "Asia-Pacific", "Global"]:
        assert india_remote_eligible(ok), ok
    for no in ["USA", "US Only", "United States", "Canada Only", "Europe", "UK Only", "EMEA", "LATAM", "Sri Lanka"]:
        assert not india_remote_eligible(no), no



if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\nAll {len(tests)} tests passed.")
