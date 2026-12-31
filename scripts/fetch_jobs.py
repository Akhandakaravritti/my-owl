#!/usr/bin/env python3
"""
Daily job fetcher for the personalized GitHub Pages dashboard.
Fetches jobs from configured sources, scores them against data/preferences.json,
and writes data/jobs.json.
"""

import json
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PREFS_PATH = ROOT / "data" / "preferences.json"
OUT_PATH = ROOT / "data" / "jobs.json"


def load_preferences() -> dict:
    with open(PREFS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def score_job(job: dict, prefs: dict) -> int:
    text = " ".join([
        job.get("title", ""),
        job.get("company", ""),
        job.get("location", ""),
        " ".join(job.get("tags", [])),
        job.get("description", ""),
    ]).lower()

    for bad in prefs.get("exclude_keywords", []):
        if bad.lower() in text:
            return 0

    score = 20
    for role in prefs.get("target_roles", []):
        if role.lower() in job.get("title", "").lower():
            score += 25
            break

    skill_hits = sum(1 for s in prefs.get("skills", []) if s.lower() in text)
    score += min(skill_hits * 8, 40)

    loc_text = job.get("location", "").lower()
    if any(loc.lower() in loc_text for loc in prefs.get("locations", [])):
        score += 15

    return min(score, 100)


def fetch_remoteok(limit: int = 40) -> list[dict]:
    url = "https://remoteok.com/api"
    req = urllib.request.Request(url, headers={"User-Agent": "my-owl-job-dashboard/1.0"})
    jobs = []
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for item in data[1 : limit + 1]:
            if not isinstance(item, dict) or not item.get("position"):
                continue
            jobs.append({
                "id": f"remoteok-{item.get('id', '')}",
                "title": item.get("position", ""),
                "company": item.get("company", "Unknown"),
                "location": item.get("location", "Remote") or "Remote",
                "source": "RemoteOK",
                "url": item.get("url", ""),
                "tags": item.get("tags", [])[:6],
                "posted_at": item.get("date", ""),
                "description": (item.get("description", "") or "")[:300],
            })
    except Exception as e:
        print(f"[warn] RemoteOK fetch failed: {e}")
    return jobs


def fetch_arbeitnow(limit: int = 40) -> list[dict]:
    url = "https://www.arbeitnow.com/api/job-board-api"
    req = urllib.request.Request(url, headers={"User-Agent": "my-owl-job-dashboard/1.0"})
    jobs = []
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        for item in payload.get("data", [])[:limit]:
            jobs.append({
                "id": f"arbeitnow-{item.get('slug', '')}",
                "title": item.get("title", ""),
                "company": item.get("company_name", "Unknown"),
                "location": item.get("location", "Remote") or "Remote",
                "source": "Arbeitnow",
                "url": item.get("url", ""),
                "tags": item.get("tags", [])[:6],
                "posted_at": str(item.get("created_at", "")),
                "description": (item.get("description", "") or "")[:300],
            })
    except Exception as e:
        print(f"[warn] Arbeitnow fetch failed: {e}")
    return jobs


def main() -> None:
    prefs = load_preferences()
    raw_jobs = fetch_remoteok() + fetch_arbeitnow()

    scored = []
    for job in raw_jobs:
        s = score_job(job, prefs)
        if s > 0:
            job["match_score"] = s
            scored.append(job)

    scored.sort(key=lambda j: j["match_score"], reverse=True)

    output = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "total": len(scored),
        "jobs": scored,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)
    print(f"Wrote {len(scored)} jobs to {OUT_PATH}")


if __name__ == "__main__":
    main()
