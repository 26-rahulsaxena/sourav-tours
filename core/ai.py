"""Small AI wrapper. Swap the provider here; the rest of the app does not change.

The AI is used ONLY to:
  1. classify the intent of a message the rules did not catch, and pick out trip fields;
  2. write a one-line summary of the conversation for staff;
  3. answer a general question from the business facts it is given (vehicles, FAQs), or say UNKNOWN.
It never calculates fares and never confirms availability, price, booking or refund.

Settings come from environment variables (app.py copies them from Streamlit secrets):
  AI_PROVIDER  = "offline" (default, keyword fallback) or "openai_compatible"
  AI_API_KEY, AI_BASE_URL, AI_MODEL  (needed for "openai_compatible")
"openai_compatible" works with any provider that offers the /chat/completions format.
"""

import json
import os
import re

INTENTS = ("booking", "fare", "faq", "greeting", "other")
FIELDS = ("customer_name", "destination", "travel_date", "service_type", "preferred_vehicle",
          "passengers", "agreed_km", "pickup_location")

SYSTEM_PROMPT = f"""You classify customer messages for Sourav Tours & Travels, a chauffeur-driven
vehicle rental business in Delhi. Messages may be in English or Hinglish.
Reply with JSON only, no other text, in this shape:
{{"intent": one of {list(INTENTS)}, "fields": {{...}}}}
- "booking": the customer wants to book or plan a trip.
- "fare": the customer asks about price or fare.
- "faq": a general question about services, vehicles, payment or cancellation.
- "greeting": hello, thanks, bye.
- "other": anything else, or unclear.
"fields" may contain only these keys, and only if the customer clearly stated them: {list(FIELDS)}.
Use YYYY-MM-DD for travel_date. Never invent values. Never answer the customer."""


class AIError(Exception):
    """Raised when the AI provider fails (timeout, bad reply). The bot then hands over to staff."""


def _settings():
    return {
        "provider": os.environ.get("AI_PROVIDER", "offline").strip().lower(),
        "api_key": os.environ.get("AI_API_KEY", ""),
        "base_url": os.environ.get("AI_BASE_URL", "").rstrip("/"),
        "model": os.environ.get("AI_MODEL", ""),
    }


def provider_name():
    return _settings()["provider"]


def _chat(system, user, cfg):
    """One call to an OpenAI-compatible /chat/completions endpoint. Returns the reply text."""
    import requests

    try:
        resp = requests.post(
            f"{cfg['base_url']}/chat/completions",
            headers={"Authorization": f"Bearer {cfg['api_key']}"},
            json={"model": cfg["model"], "temperature": 0,
                  "messages": [{"role": "system", "content": system},
                               {"role": "user", "content": user}]},
            timeout=15,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]
    except Exception as exc:  # network error, bad key, unexpected reply shape
        raise AIError(str(exc)) from exc


def _offline_classify(text):
    t = text.lower()
    if re.search(r"\b(book|booking|trip|travel|journey|pickup|drop|chahiye)\b", t):
        return {"intent": "booking", "fields": {}}
    if re.search(r"\b(thanks|thank you|thank u|ok|okay|bye|shukriya|dhanyavaad)\b", t):
        return {"intent": "greeting", "fields": {}}
    return {"intent": "other", "fields": {}}


def classify(text):
    """Return {"intent": ..., "fields": {...}}. Raises AIError if the provider fails."""
    cfg = _settings()
    if cfg["provider"] != "openai_compatible" or not cfg["api_key"]:
        return _offline_classify(text)

    raw = _chat(SYSTEM_PROMPT, text, cfg)
    match = re.search(r"\{.*\}", raw, flags=re.DOTALL)  # tolerate ```json fences
    if not match:
        raise AIError("AI reply had no JSON")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise AIError("AI reply was not JSON") from exc

    intent = data.get("intent") if data.get("intent") in INTENTS else "other"
    fields = data.get("fields") if isinstance(data.get("fields"), dict) else {}
    return {"intent": intent, "fields": {k: v for k, v in fields.items() if k in FIELDS and v}}


ANSWER_PROMPT = """You answer customer questions for Sourav Tours & Travels, a chauffeur-driven
vehicle rental business in Delhi. Use ONLY the facts below. Reply in the customer's language
(English or Hinglish), in one to three short sentences.
Never confirm availability, a booking, a final price or a refund, and never calculate a fare total.
If the facts do not answer the question, reply with exactly: UNKNOWN

Facts:
{facts}"""


def answer(question, facts):
    """Answer a general question from the given facts. None when offline, unsure or failing,
    so the bot falls back to its normal "not understood" path."""
    cfg = _settings()
    if cfg["provider"] != "openai_compatible" or not cfg["api_key"]:
        return None
    try:
        reply = _chat(ANSWER_PROMPT.format(facts=facts), question, cfg).strip()
    except AIError:
        return None
    return None if not reply or "UNKNOWN" in reply else reply[:1000]


def summarise(customer_messages):
    """One-line summary for staff. Falls back to the customer's own words if the AI fails."""
    joined = " | ".join(customer_messages)
    fallback = joined[:300]
    cfg = _settings()
    if cfg["provider"] != "openai_compatible" or not cfg["api_key"] or not joined:
        return fallback
    try:
        prompt = ("Summarise this customer's request for a travel agency staff member in one short "
                  "English sentence. Do not add facts.")
        return _chat(prompt, joined, cfg).strip()[:300] or fallback
    except AIError:
        return fallback
