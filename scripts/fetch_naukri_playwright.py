#!/usr/bin/env python3
"""
Optional Playwright-based Naukri fetcher.
Uses NAUKRI_EMAIL and NAUKRI_PASSWORD from environment variables (GitHub Secrets).
Fetches:
  - Global Remote / WFH Engineering Manager & AI jobs
  - Recruiter NVites (invites)
  - Recruiter inbox conversations
"""

import os
import urllib.parse


def fetch_naukri_playwright(prefs: dict, limit: int = 25) -> dict:
    result = {"jobs": [], "invites": [], "conversations": []}
    email = os.environ.get("NAUKRI_EMAIL", "").strip()
    password = os.environ.get("NAUKRI_PASSWORD", "").strip()
    if not email or not password:
        print("[info] NAUKRI_EMAIL / NAUKRI_PASSWORD not set; skipping Naukri Playwright fetch.")
        return result

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("[warn] playwright not installed; skipping Naukri Playwright fetch.")
        return result

    keywords = "engineering manager ai frontend"
    # wfhType=2 filters for Remote / Work from Home jobs on Naukri
    search_url = (
        f"https://www.naukri.com/engineering-manager-remote-jobs"
        f"?k={urllib.parse.quote(keywords)}&wfhType=2&experience=10"
    )

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            )
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                ),
                viewport={"width": 1366, "height": 768},
            )
            page = context.new_page()

            page.goto("https://www.naukri.com/nlogin/login", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3000)

            email_input = page.query_selector('input[placeholder*="Email" i], input#usernameField, input[type="text"]')
            if not email_input:
                print(f"[warn] Naukri login form not found (title: {page.title()!r}); likely blocked on runner IP.")
                browser.close()
                return result

            email_input.fill(email)
            pw_input = page.query_selector('input[type="password"], input#passwordField')
            if pw_input:
                pw_input.fill(password)
            submit_btn = page.query_selector('button[type="submit"]')
            if submit_btn:
                submit_btn.click()
            page.wait_for_timeout(5000)

            # 1. Fetch Remote EM / AI jobs
            page.goto(search_url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(4000)
            cards = page.query_selector_all("article.jobTuple, div.srp-jobtuple-wrapper")
            for idx, card in enumerate(cards[:limit]):
                title_el = card.query_selector("a.title")
                company_el = card.query_selector("a.comp-name, a.subTitle")
                loc_el = card.query_selector("span.locWdth, li.location span")
                if not title_el:
                    continue
                href = title_el.get_attribute("href") or ""
                result["jobs"].append({
                    "id": f"naukri-pw-{idx}-{hash(href) & 0xFFFF}",
                    "title": title_el.inner_text().strip(),
                    "company": company_el.inner_text().strip() if company_el else "Unknown",
                    "location": loc_el.inner_text().strip() if loc_el else "Remote / India",
                    "source": "Naukri",
                    "is_remote": True,
                    "url": href if href.startswith("http") else f"https://www.naukri.com{href}",
                    "tags": ["Remote", "Naukri"],
                    "posted_at": "",
                    "description": "",
                })

            # 2. Fetch Recruiter NVites & Job Alerts (Recommended Jobs)
            page.goto("https://www.naukri.com/mnjuser/recommendedjobs", wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(3000)
            alert_cards = page.query_selector_all("article.jobTuple, div.srp-jobtuple-wrapper, div.jobTupleHeader")
            for idx, card in enumerate(alert_cards[:15]):
                title_el = card.query_selector("a.title")
                company_el = card.query_selector("a.comp-name, a.subTitle")
                if not title_el:
                    continue
                href = title_el.get_attribute("href") or ""
                result["invites"].append({
                    "id": f"naukri-alert-{idx}-{hash(href) & 0xFFFF}",
                    "role": title_el.inner_text().strip(),
                    "company": company_el.inner_text().strip() if company_el else "Naukri Alert",
                    "source": "Naukri Alert",
                    "url": href if href.startswith("http") else f"https://www.naukri.com{href}",
                })

            # 3. Fetch Recruiter Inbox Conversations
            page.goto("https://www.naukri.com/mnjuser/inbox", wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(3000)
            inbox_items = page.query_selector_all("div.inbox-item, div.mail-row, li.msg-item")
            for idx, item in enumerate(inbox_items[:15]):
                text = item.inner_text().strip()
                if not text:
                    continue
                lines = [l.strip() for l in text.splitlines() if l.strip()]
                result["conversations"].append({
                    "id": f"naukri-msg-{idx}",
                    "recruiter": lines[0] if lines else "Recruiter",
                    "subject": lines[1] if len(lines) > 1 else "Naukri Message",
                    "snippet": " ".join(lines[2:])[:220],
                    "source": "Naukri",
                    "url": "https://www.naukri.com/mnjuser/inbox",
                })

            browser.close()
    except Exception as e:
        print(f"[warn] Naukri Playwright fetch failed: {e}")

    return result
