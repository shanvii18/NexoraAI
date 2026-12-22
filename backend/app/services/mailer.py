"""
Outgoing email over SMTP (standard library only, so no new dependency).

Built for Gmail's free SMTP: SMTP_USERNAME is the Gmail address and
SMTP_PASSWORD is a 16-character Google *app password* (Google account →
Security → 2-Step Verification → App passwords), never the account password.
Any other SMTP server works too through SMTP_HOST / SMTP_PORT.
"""

from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger("nexora.mail")


def mail_configured() -> bool:
    return bool(settings.smtp_username and settings.smtp_password)


def _send_blocking(to: str, subject: str, text: str, html: str) -> None:
    message = EmailMessage()
    message["From"] = settings.smtp_from or f"NEXORA <{settings.smtp_username}>"
    message["To"] = to
    message["Subject"] = subject
    message.set_content(text)
    message.add_alternative(html, subtype="html")
    context = ssl.create_default_context()
    if settings.smtp_port == 465:
        with smtplib.SMTP_SSL(settings.smtp_host, 465, context=context, timeout=20) as smtp:
            smtp.login(settings.smtp_username or "", settings.smtp_password or "")
            smtp.send_message(message)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
            smtp.starttls(context=context)
            smtp.login(settings.smtp_username or "", settings.smtp_password or "")
            smtp.send_message(message)


async def send_email(to: str, subject: str, text: str, html: str) -> bool:
    """Send one email off the event loop. False (and a log line) if it fails."""
    try:
        await asyncio.to_thread(_send_blocking, to, subject, text, html)
        return True
    except Exception as exc:  # SMTP errors, timeouts, bad credentials
        logger.warning("Email to %s failed: %s: %s", to, type(exc).__name__, exc)
        return False
