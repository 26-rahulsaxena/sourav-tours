"""Step 4: email only on Send, only when the customer gave an email."""

import smtplib

import pytest

from core import bot, mailer
from core import staff as S
from tests.test_staff import NOW, new_case


class FakeSMTP:
    sent = []
    fail = False

    def __init__(self, host, port, timeout):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def starttls(self, context):
        pass

    def login(self, user, password):
        if FakeSMTP.fail:
            raise smtplib.SMTPAuthenticationError(535, b"bad password")

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


@pytest.fixture(autouse=True)
def smtp(monkeypatch):
    FakeSMTP.sent, FakeSMTP.fail = [], False
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setenv("AI_PROVIDER", "offline")
    for k, v in {"EMAIL_SMTP_HOST": "smtp.gmail.com", "EMAIL_USERNAME": "team@example.com",
                 "EMAIL_PASSWORD": "app-password"}.items():
        monkeypatch.setenv(k, v)


def email_case(conn):
    state = bot.new_state()
    bot.handle_message(conn, state, "please call me", NOW)
    bot.submit_form(conn, state, {"name": "Asha", "email": "asha@example.com", "consent": True}, NOW)
    return conn.execute("SELECT case_id FROM cases WHERE reference = ?", (state["reference"],)).fetchone()[0]


def test_email_sent_on_send_when_customer_gave_email(conn):
    case_id = email_case(conn)
    assert FakeSMTP.sent == []  # creating the case sends nothing
    msg = S.send_reply(conn, case_id, "We will call you at 4 PM.", 1, "Staff A", NOW)
    assert msg == "Reply sent. Email sent to asha@example.com."
    [mail] = FakeSMTP.sent
    assert mail["To"] == "asha@example.com" and "STS-0001" in mail["Subject"]
    assert "We will call you at 4 PM." in mail.get_content() and "Asha" in mail.get_content()
    log = conn.execute("SELECT new_value FROM activity_log WHERE action='email'").fetchone()[0]
    assert log == "sent"


def test_no_email_without_customer_email(conn):
    case_id = new_case(conn)  # mobile only
    assert S.send_reply(conn, case_id, "Hello", 1, "Staff A", NOW) is None
    assert FakeSMTP.sent == []


def test_note_is_never_emailed(conn):
    S.add_note(conn, email_case(conn), "internal only", 1, "Staff A", NOW)
    assert FakeSMTP.sent == []


def test_email_failure_keeps_ticket_reply(conn):
    FakeSMTP.fail = True
    case_id = email_case(conn)
    msg = S.send_reply(conn, case_id, "Quote follows.", 1, "Staff A", NOW)
    assert "could not be sent" in msg
    assert S.public_thread(conn, case_id)[-1]["text"] == "Quote follows."
    assert conn.execute("SELECT new_value FROM activity_log WHERE action='email'").fetchone()[0] == "failed"


def test_email_off_when_not_configured(conn, monkeypatch):
    monkeypatch.delenv("EMAIL_SMTP_HOST")
    assert mailer.send_email("a@b.com", "s", "b") == "off"
    assert "not set up" in S.send_reply(conn, email_case(conn), "Hi", 1, "Staff A", NOW)
