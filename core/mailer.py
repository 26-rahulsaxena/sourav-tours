"""Email to the customer over SMTP (step 4). Works with Gmail or Hotmail/Outlook, see secrets.toml.example.

Only core/staff.send_reply() calls this, so an email goes out only after staff clicks Send,
and only when the customer gave an email. Settings come from env vars (EMAIL_*),
which common.load_settings() fills from the [email] section of .streamlit/secrets.toml.
"""

import os
import smtplib
import ssl
from email.message import EmailMessage

SIGNATURE = ("Sourav Tours & Travels\n"
             "Phone/WhatsApp: +91 9958155377 / +91 9958777249\n"
             "Email: souravtours@hotmail.com")


def is_configured():
    return all(os.environ.get(k) for k in ("EMAIL_SMTP_HOST", "EMAIL_USERNAME", "EMAIL_PASSWORD"))


def reply_body(customer_name, reference, reply):
    url = os.environ.get("EMAIL_TICKET_URL", "")
    where = f"our ticket page ({url})" if url else "the ticket page on our website"
    return (f"Dear {customer_name or 'Customer'},\n\n{reply}\n\n"
            f"Your reference number: {reference}\n"
            f"To see all replies or to write back, open {where} and enter your reference number "
            f"with the mobile number or email you gave us.\n\n{SIGNATURE}\n")


def send_email(to, subject, body):
    """Send one plain-text email. Returns 'sent', 'off' (not configured) or 'failed'. Never raises:
    the reply is already saved on the ticket page, so a mail problem must not lose it."""
    if not is_configured():
        return "off"
    msg = EmailMessage()
    msg["From"] = f"{os.environ.get('EMAIL_FROM_NAME', 'Sourav Tours & Travels')} <{os.environ['EMAIL_USERNAME']}>"
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        # Gmail and Hotmail/Outlook both use port 587 with STARTTLS.
        with smtplib.SMTP(os.environ["EMAIL_SMTP_HOST"], int(os.environ.get("EMAIL_SMTP_PORT", 587)),
                          timeout=20) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            smtp.login(os.environ["EMAIL_USERNAME"], os.environ["EMAIL_PASSWORD"])
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException, ValueError):
        return "failed"
    return "sent"
