"""Sends email through a provider's SMTP server (see the SMTP_* settings)."""
import html
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Encrypted from the first byte. The other ports switch to encryption with STARTTLS.
TLS_PORT = 465
TIMEOUT_S = 15


def send_email(to: str, subject: str, text: str, body: str, headers: dict[str, str] | None = None) -> None:
    """Send one email as plain text and as HTML (``body``). Raises when it can't be sent."""
    settings = get_settings()
    message = EmailMessage()
    message["From"] = settings.SMTP_FROM or settings.SMTP_USER
    message["To"] = to
    message["Subject"] = subject
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid(domain=message["From"].addresses[0].domain or "localhost")
    for name, value in (headers or {}).items():
        message[name] = value
    message.set_content(text)
    message.add_alternative(_page(subject, body), subtype="html")

    tls = ssl.create_default_context()  # checks the server's certificate
    if settings.SMTP_PORT == TLS_PORT:
        server = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=TIMEOUT_S, context=tls)
    else:
        server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=TIMEOUT_S)
    with server:
        if settings.SMTP_USE_TLS and settings.SMTP_PORT != TLS_PORT:
            server.starttls(context=tls)
        if settings.SMTP_USER:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(message)
    logger.info("Email sent: %s", subject)


def _page(title: str, body: str) -> str:
    # Mail programs ignore style sheets, so every style sits on its element.
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}</title></head>'
        '<body style="margin:0;padding:24px;background:#f6f6f7;">'
        '<div style="max-width:560px;margin:0 auto;padding:24px;background:#fff;border-radius:12px;'
        'font-family:system-ui,-apple-system,Segoe UI,sans-serif;font-size:15px;line-height:1.5;color:#111;">'
        f"{body}</div></body></html>"
    )


def button(label: str, url: str) -> str:
    return (
        f'<p style="margin:24px 0;"><a href="{html.escape(url, quote=True)}" '
        'style="display:inline-block;padding:12px 20px;border-radius:10px;background:#111;color:#fff;'
        f'font-weight:600;text-decoration:none;">{html.escape(label)}</a></p>'
    )
