"""Sends one email over SMTP. Optional: without MAIL_SERVER nothing is sent, and the caller says so.

Never call it while a change is open. Everybody else would have to wait for the mail server.
"""
import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import get_settings

log = logging.getLogger(__name__)
LONGEST_WAIT = 15  # seconds


def mail_ready() -> bool:
    chosen = get_settings()
    return bool(chosen.mail_server and chosen.mail_from)


def send_mail(to: str, subject: str, text: str) -> bool:
    """False when it was not sent. The reason goes to the log, without the address and without the text."""
    chosen = get_settings()
    if not mail_ready():
        return False
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = chosen.mail_from, to, subject
    message.set_content(text)
    try:
        with smtplib.SMTP(chosen.mail_server, chosen.mail_port, timeout=LONGEST_WAIT) as server:
            if chosen.mail_use_tls:
                server.starttls(context=ssl.create_default_context())
            if chosen.mail_username:
                server.login(chosen.mail_username, chosen.mail_password)
            server.send_message(message)
    except (OSError, smtplib.SMTPException) as error:
        log.warning("An email could not be sent: %s", type(error).__name__)
        return False
    return True
