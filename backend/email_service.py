"""Transactional email sender (Gmail SMTP).

Keeps the SMTP wire-up in one place so route modules can just call
`send_email(...)` without knowing whether we're using Gmail, SendGrid,
Resend, etc. Right now we authenticate against Gmail with an App
Password sourced from `.env`.

We run the blocking `smtplib` call in a thread so FastAPI's event loop
stays responsive. At <100 emails/day this is more than sufficient; if we
outgrow it we can drop in `aiosmtplib` (async) without changing callers.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

logger = logging.getLogger("reel_connection")


def _config():
    return {
        "host": os.environ.get("SMTP_HOST", "smtp.gmail.com"),
        "port": int(os.environ.get("SMTP_PORT", "587")),
        "user": os.environ.get("SMTP_USER", "").strip(),
        # App Passwords are commonly copied with spaces (e.g. "beku xmfa unvu
        # hrbh") — Gmail accepts either form but be defensive and strip them.
        "password": (os.environ.get("SMTP_PASSWORD") or "").replace(" ", ""),
        "from_name": os.environ.get("EMAIL_FROM_NAME", "Reel Chemistry"),
        "from_address": (
            os.environ.get("EMAIL_FROM_ADDRESS")
            or os.environ.get("SMTP_USER")
            or ""
        ).strip(),
    }


def is_configured() -> bool:
    c = _config()
    return bool(c["user"] and c["password"] and c["from_address"])


def _strip_html(html: str) -> str:
    return re.sub(r"<[^>]+>", "", html).strip()


def _send_sync(to: str, subject: str, html: str, text: str) -> None:
    c = _config()
    if not is_configured():
        raise RuntimeError("SMTP is not configured — missing SMTP_USER or SMTP_PASSWORD")

    msg = MIMEMultipart("alternative")
    msg["From"] = f'{c["from_name"]} <{c["from_address"]}>'
    msg["To"] = to
    msg["Subject"] = subject
    msg["Reply-To"] = c["from_address"]

    # Order matters: plain text FIRST, HTML SECOND. Clients prefer the last
    # matching type so HTML wins where available.
    msg.attach(MIMEText(text, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))

    with smtplib.SMTP(c["host"], c["port"], timeout=15) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
        smtp.login(c["user"], c["password"])
        smtp.send_message(msg)


async def send_email(
    to: str,
    subject: str,
    html: str,
    text: Optional[str] = None,
) -> bool:
    """Send a single email. Returns True on success, False on failure — never
    raises so callers can degrade gracefully (the record is already saved to
    the DB by the time we send)."""
    plain = text if text is not None else _strip_html(html)
    try:
        await asyncio.to_thread(_send_sync, to, subject, html, plain)
        logger.info("Email sent to=%s subject=%s", to, subject)
        return True
    except Exception as e:
        logger.error("Email send failed to=%s subject=%s err=%s", to, subject, e)
        return False


# ---- Templates ---------------------------------------------------------
# HTML is deliberately inline-styled — most email clients strip <style>
# blocks. Palette matches the Reel Chemistry brand (crimson red on cream).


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
