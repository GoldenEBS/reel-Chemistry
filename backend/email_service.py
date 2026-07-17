"""Transactional email sender (Resend).

Uses Resend's HTTPS API (https://resend.com/docs) rather than SMTP so we
don't depend on any workspace-level SMTP relay settings. Callers use
`send_email(...)` and don't need to know we're on Resend — if we ever
switch providers again, only this module changes.
"""
from __future__ import annotations

import logging
import os
import re
from typing import Optional

import httpx

logger = logging.getLogger("reel_connection")

RESEND_URL = "https://api.resend.com/emails"


def _config():
    return {
        "api_key": (os.environ.get("RESEND_API_KEY") or "").strip(),
        "from_name": os.environ.get("EMAIL_FROM_NAME", "Reel Chemistry"),
        # Default to Resend's shared sandbox address so signups work
        # immediately after the API key is set. Later, once the customer
        # verifies a domain in Resend, switch to hello@theirdomain.
        "from_address": (
            os.environ.get("EMAIL_FROM_ADDRESS", "onboarding@resend.dev")
        ).strip(),
        # If set, ALL outbound emails go to this address instead of the
        # real recipient. Handy while a Resend domain is unverified —
        # every waitlist signup lands in this inbox so the operator can
        # see who's joining. Remove/blank once the domain is verified.
        "sandbox_redirect": (
            os.environ.get("EMAIL_SANDBOX_REDIRECT") or ""
        ).strip(),
    }


def is_configured() -> bool:
    return bool(_config()["api_key"])


def _strip_html(html: str) -> str:
    return re.sub(r"<[^>]+>", "", html).strip()


async def send_email(
    to: str,
    subject: str,
    html: str,
    text: Optional[str] = None,
) -> bool:
    """Send a single email via Resend. Returns True on success, False on
    failure — never raises so callers can degrade gracefully."""
    c = _config()
    if not c["api_key"]:
        logger.warning("Resend not configured — skipping email to %s", to)
        return False

    # If a sandbox redirect is set, deliver to that address instead of the
    # real recipient. Also prepend a note to the subject and inject a
    # header at the top of the HTML so the operator knows who it was
    # meant for.
    actual_recipient = to
    subject_final = subject
    html_final = html
    text_final = text or _strip_html(html)
    if c["sandbox_redirect"]:
        actual_recipient = c["sandbox_redirect"]
        subject_final = f"[to {to}] {subject}"
        html_final = (
            f'<div style="padding:10px 14px;margin-bottom:12px;'
            f'background:#FFF3B0;border-left:4px solid #C1272D;'
            f'font-family:sans-serif;font-size:12px;color:#333;">'
            f'This email was intended for <strong>{to}</strong>. '
            f'It was redirected to {c["sandbox_redirect"]} because the '
            f'Resend sending domain isn\'t verified yet.'
            f'</div>'
        ) + html
        text_final = f"[intended recipient: {to}]\n\n{text_final}"

    payload = {
        "from": f'{c["from_name"]} <{c["from_address"]}>',
        "to": [actual_recipient],
        "subject": subject_final,
        "html": html_final,
        "text": text_final,
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                RESEND_URL,
                headers={
                    "Authorization": f'Bearer {c["api_key"]}',
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        if resp.status_code >= 200 and resp.status_code < 300:
            eid = ""
            try:
                eid = resp.json().get("id", "")
            except Exception:
                pass
            logger.info("Email sent via Resend to=%s subject=%r id=%s", to, subject, eid)
            return True
        logger.error(
            "Resend send failed status=%s to=%s subject=%r body=%s",
            resp.status_code,
            to,
            subject,
            resp.text[:500],
        )
        return False
    except Exception as e:
        logger.error("Resend send raised: to=%s subject=%r err=%s", to, subject, e)
        return False


# ---- Templates ---------------------------------------------------------
# Same brand-red-on-cream template as before, inline-styled so email
# clients that strip <style> blocks still render it correctly.


def waitlist_confirmation_html(name: Optional[str], position: int, cap: int) -> str:
    display = (name or "there").split(" ")[0]
    return f"""\
<!doctype html>
<html>
  <body style="margin:0;padding:0;background:#F5EFE1;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#111;">
    <div style="max-width:560px;margin:0 auto;padding:32px 24px;">
      <div style="text-align:center;padding:16px 0 24px 0;">
        <div style="font-size:12px;letter-spacing:2.6px;color:#C1272D;font-weight:700;">REEL &middot; CHEMISTRY</div>
      </div>

      <h1 style="font-size:28px;line-height:34px;font-weight:600;letter-spacing:-0.4px;color:#111;margin:0 0 12px 0;">
        You're on the list, {display}.
      </h1>

      <p style="font-size:15px;line-height:22px;color:#333;margin:0 0 24px 0;">
        Thanks for joining Reel Chemistry — a private dating community built for filmmakers,
        editors, photographers, actors and the crews behind the lens.
      </p>

      <table role="presentation" align="center" style="margin:24px auto;border-collapse:collapse;">
        <tr><td style="
          padding:24px 36px;
          border:2px solid #C1272D;
          border-radius:100px;
          background:rgba(193,39,45,0.05);
          text-align:center;">
          <div style="font-size:10px;letter-spacing:2.6px;color:#666;font-weight:700;">YOU ARE</div>
          <div style="font-size:56px;line-height:60px;font-weight:900;color:#C1272D;letter-spacing:-1px;margin-top:4px;">#{position}</div>
          <div style="font-size:13px;color:#555;letter-spacing:0.5px;margin-top:2px;">of {cap}</div>
        </td></tr>
      </table>

      <p style="font-size:15px;line-height:22px;color:#333;margin:24px 0 12px 0;">
        We'll email you the moment we open the doors — and you'll skip the line.
      </p>

      <p style="font-size:15px;line-height:22px;color:#333;margin:0 0 32px 0;">
        In the meantime, if you know another creative who'd love this, forward them this email.
        The list closes at {cap} founding members.
      </p>

      <hr style="border:none;border-top:1px solid #ddd;margin:32px 0;" />

      <p style="font-size:12px;line-height:18px;color:#666;margin:0;">
        You received this because you signed up for the Reel Chemistry early-access waitlist.
        If this wasn't you, just ignore this email — we won't contact you again.
      </p>
    </div>
  </body>
</html>
"""


def waitlist_confirmation_text(name: Optional[str], position: int, cap: int) -> str:
    display = (name or "there").split(" ")[0]
    return (
        f"You're on the list, {display}.\n\n"
        f"Thanks for joining Reel Chemistry — a private dating community built for filmmakers, "
        f"editors, photographers, actors and the crews behind the lens.\n\n"
        f"YOU ARE #{position} of {cap}\n\n"
        f"We'll email you the moment we open the doors — and you'll skip the line.\n\n"
        f"— The Reel Chemistry team\n"
    )
