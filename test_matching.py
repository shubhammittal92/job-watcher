"""Tests for relevance scoring (A) and normalized repost de-dup (B).

Run with: python test_matching.py   (no test framework needed)
"""
import json
from pathlib import Path

from filters import norm_key, score_job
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


def test_norm_key_collapses_reposts():
    # same role, different ATS ids / level suffix / location string -> same key
    a = norm_key("Razorpay", "Backend Engineer I", "Bengaluru")
    b = norm_key("Razorpay", "Backend Engineer II", "Bengaluru")
    c = norm_key("Razorpay", "Backend Engineer", "Bengaluru")
    assert a == b == c, (a, b, c)


def test_norm_key_keeps_distinct_roles():
    backend = norm_key("Acme", "Backend Engineer I", "Hyderabad")
    frontend = norm_key("Acme", "Frontend Engineer I", "Hyderabad")
    other_city = norm_key("Acme", "Backend Engineer I", "Bengaluru")
    assert backend != frontend
    assert backend != other_city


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
    assert "Match 56%: Java, AWS / Cloud, Backend / REST APIs" in msg


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\nAll {len(tests)} tests passed.")
