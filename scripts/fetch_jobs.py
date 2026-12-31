#!/usr/bin/env python3
"""
Daily job fetcher for the personalized GitHub Pages Career Dashboard.
Prioritizes Global Remote Engineering Manager, Technical Lead, Frontend Architect,
and AI/MCP roles tailored to Anulesh's CV & experience.
"""

import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from fetch_email_alerts import fetch_email_alerts
from fetch_naukri_playwright import fetch_naukri_playwright

ROOT = Path(__file__).resolve().parent.parent
PREFS_PATH = ROOT / "data" / "preferences.json"
OUT_PATH = ROOT / "data" / "jobs.json"

REMOTE_MARKERS = ("remote", "worldwide", "anywhere", "global", "work from home", "wfh")
AI_MARKERS = ("ai", "genai", "llm", "agent", "mcp", "machine learning", "gemini", "openai")
LEAD_MARKERS = ("manager", "lead", "architect", "staff", "principal", "head of", "director")


def load_preferences() -> dict:
    with open(PREFS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def is_remote_job(job: dict) -> bool:
    if job.get("is_remote"):
        return True
    text = f"{job.get('location', '')} {job.get('title', '')} {' '.join(job.get('tags', []))}".lower()
    return any(m in text for m in REMOTE_MARKERS)


def score_job(job: dict, prefs: dict) -> int:
    title = job.get("title", "").lower()
    text = " ".join([
        job.get("title", ""),
        job.get("company", ""),
        job.get("location", ""),
        " ".join(job.get("tags", [])),
        job.get("description", ""),
    ]).lower()

    for bad in prefs.get("exclude_keywords", []):
        if bad.lower() in title:
            return 0

    score = 15
    # Role match (EM / Tech Lead / Architect / AI Lead)
    if any(role.lower() in title for role in prefs.get("target_roles", [])):
        score += 30
    elif any(m in title for m in LEAD_MARKERS):
        score += 18

    # AI / GenAI / Agentic bonus
    if any(m in text for m in AI_MARKERS):
        score += 15

    # Core CV skill hits
    skill_hits = sum(1 for s in prefs.get("skills", []) if s.lower() in text)
    score += min(skill_hits * 5, 25)

    # Global Remote first preference
    remote = is_remote_job(job)
    job["is_remote"] = remote
    if prefs.get("prefer_global_remote", True) and remote:
        score += 20
    elif any(loc.lower() in job.get("location", "").lower() for loc in prefs.get("locations", [])):
        score += 10

    return min(score, 100)


def _get_json(url: str, headers: dict | None = None) -> dict | list:
    req = urllib.request.Request(
        url,
        headers=headers or {"User-Agent": "my-owl-job-dashboard/2.0"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_remoteok(limit: int = 40) -> list[dict]:
    jobs = []
    try:
        data = _get_json("https://remoteok.com/api")
        for item in data[1 : limit + 1]:
            if not isinstance(item, dict) or not item.get("position"):
                continue
            jobs.append({
                "id": f"remoteok-{item.get('id', '')}",
                "title": item.get("position", ""),
                "company": item.get("company", "Unknown"),
                "location": item.get("location", "Worldwide Remote") or "Worldwide Remote",
                "source": "RemoteOK",
                "is_remote": True,
                "url": item.get("url", ""),
                "tags": item.get("tags", [])[:6],
                "posted_at": item.get("date", ""),
                "description": (item.get("description", "") or "")[:300],
            })
    except Exception as e:
        print(f"[warn] RemoteOK fetch failed: {e}")
    return jobs


def fetch_remotive(limit: int = 40) -> list[dict]:
    jobs = []
    try:
        payload = _get_json("https://remotive.com/api/remote-jobs?category=software-dev&limit=50")
        for item in payload.get("jobs", [])[:limit]:
            jobs.append({
                "id": f"remotive-{item.get('id', '')}",
                "title": item.get("title", ""),
                "company": item.get("company_name", "Unknown"),
                "location": item.get("candidate_required_location", "Worldwide") or "Worldwide",
                "source": "Remotive",
                "is_remote": True,
                "url": item.get("url", ""),
                "tags": item.get("tags", [])[:6],
                "posted_at": item.get("publication_date", ""),
                "description": (item.get("description", "") or "")[:300],
            })
    except Exception as e:
        print(f"[warn] Remotive fetch failed: {e}")
    return jobs


def fetch_himalayas(limit: int = 40) -> list[dict]:
    jobs = []
    try:
        payload = _get_json(f"https://himalayas.app/jobs/api?limit={limit}")
        for idx, item in enumerate(payload.get("jobs", [])[:limit]):
            locs = item.get("locationRestrictions") or ["Worldwide Remote"]
            jobs.append({
                "id": f"himalayas-{item.get('guid', idx)}",
                "title": item.get("title", ""),
                "company": item.get("companyName", "Unknown"),
                "location": ", ".join(locs) if isinstance(locs, list) else str(locs),
                "source": "Himalayas",
                "is_remote": True,
                "url": item.get("applicationLink", "") or item.get("guid", ""),
                "tags": (item.get("categories") or [])[:6],
                "posted_at": str(item.get("pubDate", "")),
                "description": (item.get("excerpt", "") or "")[:300],
            })
    except Exception as e:
        print(f"[warn] Himalayas fetch failed: {e}")
    return jobs


def fetch_arbeitnow(limit: int = 30) -> list[dict]:
    jobs = []
    try:
        payload = _get_json("https://www.arbeitnow.com/api/job-board-api")
        for item in payload.get("data", [])[:limit]:
            jobs.append({
                "id": f"arbeitnow-{item.get('slug', '')}",
                "title": item.get("title", ""),
                "company": item.get("company_name", "Unknown"),
                "location": item.get("location", "Remote") or "Remote",
                "source": "Arbeitnow",
                "is_remote": bool(item.get("remote", False)),
                "url": item.get("url", ""),
                "tags": item.get("tags", [])[:6],
                "posted_at": str(item.get("created_at", "")),
                "description": (item.get("description", "") or "")[:300],
            })
    except Exception as e:
        print(f"[warn] Arbeitnow fetch failed: {e}")
    return jobs


def fetch_naukri_api(prefs: dict, limit: int = 25) -> list[dict]:
    keywords = ", ".join(prefs.get("target_roles", ["Engineering Manager", "Technical Lead"])[:3])
    params = urllib.parse.urlencode({
        "noOfResults": limit,
        "urlType": "search_by_keyword",
        "searchType": "adv",
        "keyword": keywords,
        "wfhType": 2,
        "pageNo": 1,
        "k": keywords,
        "seoKey": "engineering-manager-remote-jobs",
        "src": "jobsearchDesk",
    })
    url = f"https://www.naukri.com/jobapi/v3/search?{params}"
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "appid": "109",
        "systemid": "109",
        "Accept": "application/json",
        "Referer": "https://www.naukri.com/",
    }
    naukri_cookie = os.environ.get("NAUKRI_COOKIE", "").strip()
    if naukri_cookie:
        headers["Cookie"] = naukri_cookie
    jobs = []
    try:
        payload = _get_json(url, headers=headers)
        for item in payload.get("jobDetails", [])[:limit]:
            loc = ", ".join(
                p.get("label", "")
                for p in item.get("placeholders", [])
                if p.get("type") == "location"
            ) or "Remote / India"
            tags = [t.strip() for t in (item.get("tagsAndSkills", "") or "").split(",") if t.strip()][:6]
            jd_url = item.get("jdURL", "")
            if jd_url and not jd_url.startswith("http"):
                jd_url = f"https://www.naukri.com{jd_url}"
            jobs.append({
                "id": f"naukri-{item.get('jobId', '')}",
                "title": item.get("title", ""),
                "company": item.get("companyName", "Unknown"),
                "location": loc,
                "source": "Naukri",
                "is_remote": "remote" in loc.lower() or "work from home" in loc.lower(),
                "url": jd_url or "https://www.naukri.com",
                "tags": tags,
                "posted_at": str(item.get("createdDate", "")),
                "description": (item.get("jobDescription", "") or "")[:300],
            })
    except Exception as e:
        print(f"[warn] Naukri API fetch failed: {e}")
    return jobs


def main() -> None:
    prefs = load_preferences()
    pw_data = fetch_naukri_playwright(prefs)
    email_data = fetch_email_alerts()

    raw_jobs = (
        pw_data.get("jobs", [])
        + email_data.get("jobs", [])
        + fetch_naukri_api(prefs)
        + fetch_remotive()
        + fetch_himalayas()
        + fetch_remoteok()
        + fetch_arbeitnow()
    )

    seen_ids = set()
    scored = []
    for job in raw_jobs:
        jid = job.get("id")
        if not jid or jid in seen_ids:
            continue
        seen_ids.add(jid)
        s = score_job(job, prefs)
        if s > 0:
            job["match_score"] = s
            scored.append(job)

    # Sort Global Remote first, then highest match score
    scored.sort(key=lambda j: (j.get("is_remote", False), j["match_score"]), reverse=True)

    output = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total": len(scored),
        "remote_count": sum(1 for j in scored if j.get("is_remote")),
        "jobs": scored,
        "invites": pw_data.get("invites", []) + email_data.get("invites", []),
        "conversations": pw_data.get("conversations", []) + email_data.get("conversations", []),
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    print(f"Wrote {len(scored)} jobs ({output['remote_count']} global remote) to {OUT_PATH}")


if __name__ == "__main__":
    main()
