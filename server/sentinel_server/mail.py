"""Sending email: invites and password resets for now, alerts later.

With SENTINEL_SMTP_HOST set, messages go out through that server (STARTTLS on 587, TLS on 465). Without
it nothing leaves the Pi: the page that asked shows the link instead, for a person to pass on. Either way a
copy is written to data_dir/outbox/, which is also how the tests read them.
"""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage

from .models import utcnow
from .settings import get_settings

log = logging.getLogger(__name__)


def configured() -> bool:
    return bool(get_settings().smtp_host)


def send(to: str, subject: str, body: str) -> bool:
    """Send a plain-text email; True if it went to the mail server."""
    s = get_settings()
    msg = EmailMessage()
    msg["From"] = s.mail_from or s.smtp_user or "apple-pi@localhost"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    outbox = s.data_dir / "outbox"
    outbox.mkdir(parents=True, exist_ok=True)
    (outbox / f"{utcnow():%Y%m%dT%H%M%S%f}.eml").write_bytes(bytes(msg))
    if not s.smtp_host:
        return False
    try:
        if s.smtp_port == 465:
            server: smtplib.SMTP = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, context=ssl.create_default_context(), timeout=20)
        else:
            server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20)
            server.starttls(context=ssl.create_default_context())
        with server:
            if s.smtp_user:
                server.login(s.smtp_user, s.smtp_password)
            server.send_message(msg)
    except (OSError, smtplib.SMTPException) as e:
        log.warning("couldn't send %r to %s: %s", subject, to, e)
        return False
    return True
