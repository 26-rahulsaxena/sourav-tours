"""AI wrapper with a fake provider, and a smoke test of the Streamlit chat page."""

from pathlib import Path

import pytest

from core import ai


class FakeResponse:
    def __init__(self, content):
        self.content = content

    def raise_for_status(self):
        pass

    def json(self):
        return {"choices": [{"message": {"content": self.content}}]}


@pytest.fixture
def online(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "openai_compatible")
    monkeypatch.setenv("AI_API_KEY", "test-key")
    monkeypatch.setenv("AI_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("AI_MODEL", "test-model")


def test_classify_reads_json_and_drops_unknown_fields(online, monkeypatch):
    import requests
    reply = '```json\n{"intent": "booking", "fields": {"destination": "Agra", "price": 999}}\n```'
    monkeypatch.setattr(requests, "post", lambda *a, **k: FakeResponse(reply))
    assert ai.classify("Agra jaana hai") == {"intent": "booking", "fields": {"destination": "Agra"}}


def test_classify_bad_reply_raises(online, monkeypatch):
    import requests
    monkeypatch.setattr(requests, "post", lambda *a, **k: FakeResponse("not json"))
    with pytest.raises(ai.AIError):
        ai.classify("hello")


def test_summary_falls_back_when_ai_fails(online, monkeypatch):
    import requests

    def boom(*a, **k):
        raise requests.Timeout("slow")
    monkeypatch.setattr(requests, "post", boom)
    assert ai.summarise(["Need Innova", "to Agra"]) == "Need Innova | to Agra"


def test_chat_page_runs(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    import core.db

    monkeypatch.setattr(core.db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setenv("AI_PROVIDER", "offline")
    app = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py")).run()
    assert not app.exception
    assert "Welcome to Sourav Tours" in app.chat_message[0].markdown[0].value

    app.chat_input[0].set_value("Do you have self-drive?").run()
    assert app.chat_message[-1].markdown[0].value == "No. All our vehicles come with a chauffeur."

    app.chat_input[0].set_value("Please call me").run()
    assert app.checkbox[0].label.startswith("Main chahta hoon")
    app.text_input[1].set_value("9876543210")
    app.checkbox[0].check()
    send = next(b for b in app.button if b.label == "Send to our team")
    send.click().run()
    assert not app.exception
    assert "STS-0001" in app.chat_message[-1].markdown[0].value
