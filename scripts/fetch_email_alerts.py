#!/usr/bin/env python3
"""
Fetches job alerts, Naukri NVites, and recruiter emails via IMAP (Zoho Mail / Gmail).
Uses EMAIL_ADDRESS, EMAIL_APP_PASSWORD, and optional EMAIL_IMAP_HOST (default: imap.zoho.in).
"""

import email
import imaplib
import os
import re
from email.header import decode_header
from html import unescape


PLATFORMS = ("naukri", "shine", "indeed", "linkedin")


def _decode_str(val: str | None) -> str:
    if not val:
        return ""
    parts = decode_header(val)
    out = []
    for text, enc in parts:
        if isinstance(text, bytes):
            out.append(text.decode(enc or "utf-8", errors="replace"))
        else:
            out.append(text)
    return "".join(out).strip()


def _extract_body(msg: email.message.Message) -> str:
    html_body = ""
    text_body = ""
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            if ctype == "text/html" and not html_body:
                payload = part.get_payload(decode=True)
                if payload:
                    html_body = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
            elif ctype == "text/plain" and not text_body:
                payload = part.get_payload(decode=True)
                if payload:
                    text_body = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            raw = payload.decode(msg.get_content_charset() or "utf-8", errors="replace")
            if msg.get_content_type() == "text/html":
                html_body = raw
            else:
                text_body = raw
    return html_body or text_body


def _detect_source(sender: str, subject: str) -> str:
    combined = f"{sender} {subject}".lower()
    if "naukri" in combined:
        return "Naukri"
    if "shine" in combined:
        return "Shine"
    if "indeed" in combined:
        return "Indeed"
    if "linkedin" in combined:
        return "LinkedIn"
    return "Email"


def fetch_email_alerts(limit: int = 40) -> dict:
    result = {"jobs": [], "invites": [], "conversations": []}
    addr = os.environ.get("EMAIL_ADDRESS", "").strip()
    pwd = os.environ.get("EMAIL_APP_PASSWORD", "").strip()
    host = os.environ.get("EMAIL_IMAP_HOST", "imap.zoho.in").strip() or "imap.zoho.in"

    if not addr or not pwd:
        print("[info] EMAIL_ADDRESS / EMAIL_APP_PASSWORD not set; skipping IMAP email alerts.")
        return result

    try:
        mail = imaplib.IMAP4_SSL(host, 993)
        mail.login(addr, pwd)
        mail.select("INBOX")

        status, data = mail.search(None, "ALL")
        if status != "OK" or not data or not data[0]:
            mail.logout()
            return result

        msg_ids = data[0].split()[-100:]  # Inspect latest 100 emails
        for mid in reversed(msg_ids):
            if len(result["jobs"]) + len(result["invites"]) >= limit:
                break
            st, msg_data = mail.fetch(mid, "(RFC822)")
            if st != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                continue

            msg = email.message_from_bytes(msg_data[0][1])
            sender = _decode_str(msg.get("From"))
            subject = _decode_str(msg.get("Subject"))
            date_str = _decode_str(msg.get("Date"))

            combined = f"{sender} {subject}".lower()
            if not any(p in combined for p in PLATFORMS) and "job" not in combined and "nvite" not in combined:
                continue

            source = _detect_source(sender, subject)
            body = _extract_body(msg)
            links = re.findall(r'https?://[^\s"\'<>]+', body)
            job_link = next(
                (u for u in links if any(k in u.lower() for k in ("job", "view", "apply", "naukri", "indeed", "shine", "linkedin"))),
                links[0] if links else "#",
            )
            plain_snippet = unescape(re.sub(r"<[^>]+>", " ", body))
            plain_snippet = re.sub(r"\s+", " ", plain_snippet).strip()[:220]

            mid_str = mid.decode() if isinstance(mid, bytes) else str(mid)

            # Classify NVites / Recruiter messages vs Job Alerts
            if any(k in combined for k in ("nvite", "invite", "recruiter", "interested in your profile", "message from")):
                result["invites"].append({
                    "id": f"email-inv-{mid_str}",
                    "role": subject,
                    "company": sender,
                    "source": f"{source} Invite",
                    "url": job_link,
                })
                result["conversations"].append({
                    "id": f"email-msg-{mid_str}",
                    "recruiter": sender,
                    "subject": subject,
                    "snippet": plain_snippet,
                    "source": source,
                    "url": job_link,
                })
            else:
                result["jobs"].append({
                    "id": f"email-job-{mid_str}",
                    "title": subject,
                    "company": sender.split("<")[0].strip() or source,
                    "location": "Remote / India",
                    "source": source,
                    "is_remote": "remote" in combined or "remote" in plain_snippet.lower(),
                    "url": job_link,
                    "tags": [source, "Email Alert"],
                    "posted_at": date_str,
                    "description": plain_snippet,
                })

        mail.logout()
        print(
            f"[info] IMAP ({host}): fetched {len(result['jobs'])} jobs, "
            f"{len(result['invites'])} invites, {len(result['conversations'])} conversations."
        )
    except Exception as e:
        print(f"[warn] IMAP email fetch failed ({host}): {e}")

    return result
