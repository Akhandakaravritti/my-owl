#!/usr/bin/env python3
"""
Optional Playwright-based Naukri fetcher.
Uses NAUKRI_EMAIL and NAUKRI_PASSWORD from environment variables (GitHub Secrets).
"""

import os
import urllib.parse


def fetch_naukri_playwright(prefs: dict, limit: int = 25) -> list[dict]:
    email = os.environ.get("NAUKRI_EMAIL", "").strip()
    password = os.environ.get("NAUKRI_PASSWORD", "").strip()
    if not email or not password:
        print("[info] NAUKRI_EMAIL / NAUKRI_PASSWORD not set; skipping Naukri Playwright fetch.")
        return []

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("[warn] playwright not installed; skipping Naukri Playwright fetch.")
        return []

    jobs = []
    keywords = ", ".join(prefs.get("target_roles", ["Engineering Manager", "Technical Lead"])[:2])
    search_url = f"https://www.naukri.com/{urllib.parse.quote(keywords.lower().replace(', ', '-').replace(' ', '-'))}-jobs"

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            page = context.new_page()

            # Attempt login
            page.goto("https://www.naukri.com/nlogin/login", timeout=30000)
            page.fill('input[placeholder*="Email" i], input#usernameField', email)
            page.fill('input[type="password"], input#passwordField', password)
            page.click('button[type="submit"]')
            page.wait_for_timeout(4000)

            # Navigate to search results
            page.goto(search_url, timeout=30000)
            page.wait_for_timeout(4000)

            cards = page.query_selector_all("article.jobTuple, div.srp-jobtuple-wrapper")
            for idx, card in enumerate(cards[:limit]):
                title_el = card.query_selector("a.title")
                company_el = card.query_selector("a.comp-name, a.subTitle")
                loc_el = card.query_selector("span.locWdth, li.location span")
                if not title_el:
                    continue
                href = title_el.get_attribute("href") or ""
                jobs.append({
                    "id": f"naukri-pw-{idx}-{hash(href) & 0xFFFF}",
                    "title": title_el.inner_text().strip(),
                    "company": company_el.inner_text().strip() if company_el else "Unknown",
                    "location": loc_el.inner_text().strip() if loc_el else "India",
                    "source": "Naukri",
                    "url": href if href.startswith("http") else f"https://www.naukri.com{href}",
                    "tags": [],
                    "posted_at": "",
                    "description": "",
                })
            browser.close()
    except Exception as e:
        print(f"[warn] Naukri Playwright fetch failed: {e}")

    return jobs
