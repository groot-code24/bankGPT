import json
import logging
import re
from datetime import datetime, timedelta, timezone
import httpx
from .config import settings

INTENTS = [
    "pay_bill",
    "transfer_money",
    "schedule_transfer",
    "cancel_subscription",
    "spending_analysis",
    "investigate_transaction",
    "search_transactions",
]

AMOUNT_RE = re.compile(r"(?:\$|usd\s*|rs\.?\s*|₹\s*)?(\d+(?:,\d{3})*(?:\.\d{1,2})?)(?:\s*(?:dollars|usd|bucks))?", re.I)

BILL_KEYWORDS = {
    "electricity": ["electric", "electricity", "power bill", "utility"],
    "internet": ["internet", "broadband", "wifi bill"],
    "water": ["water bill", "water company", "water utility"],
    "credit_card": ["credit card bill", "card bill"],
    "phone": ["phone bill", "mobile bill"],
}


def _extract_amount(text: str):
    matches = AMOUNT_RE.findall(text)
    cleaned = []
    for m in matches:
        v = float(m.replace(",", ""))
        cleaned.append(v)
    monetary = re.findall(r"(?:\$|₹|rs\.?\s*)\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)", text, re.I)
    if monetary:
        return float(monetary[0].replace(",", ""))
    explicit = re.findall(r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(?:dollars|usd|bucks)", text, re.I)
    if explicit:
        return float(explicit[0].replace(",", ""))
    return cleaned[0] if cleaned else None


NAME_STOPWORDS = {
    "tomorrow", "today", "tonight", "next", "this", "on", "by", "at", "from", "in",
    "please", "now", "asap", "week", "month", "year", "monday", "tuesday", "wednesday",
    "thursday", "friday", "saturday", "sunday", "and", "then", "for", "every", "each",
    "immediately", "right", "away", "the", "my", "again", "later",
}


def _extract_name(text: str):
    m = re.search(r"\bto\s+((?:[\w&.'-]+\s*){1,4})", text, re.I)
    if not m:
        return None
    keep = []
    for w in m.group(1).split():
        if w.lower().strip(".,!?") in NAME_STOPWORDS:
            break
        keep.append(w.strip(",.!?"))
    if not keep:
        return None
    return " ".join(w.title() if w.islower() else w for w in keep)


def parse_rule_based(text: str) -> dict:
    t = text.lower()
    params: dict = {}
    amount = _extract_amount(text)

    if any(k in t for k in ["cancel", "stop paying", "unsubscribe", "end my", "get rid of"]) and any(k in t for k in ["subscription", "netflix", "spotify", "gym", "membership", "prime", "hulu", "disney"]):
        merchant = None
        for known in ["netflix", "spotify", "gym", "prime", "hulu", "disney"]:
            if known in t:
                merchant = known.title()
        return {"intent": "cancel_subscription", "params": {"merchant": merchant}}

    if any(k in t for k in ["suspicious", "fraud", "don't recognize", "dont recognize", "unauthorized", "investigate", "dispute", "never made", "didn't make", "didnt make", "not mine", "i never", "scam"]):
        return {"intent": "investigate_transaction", "params": {"query": text, "amount": amount}}

    if any(k in t for k in ["spending", "spend analysis", "where did my money", "expense report", "how much did i spend", "spending analysis", "analyze my spending", "break down my expense", "my expenses", "expense breakdown"]):
        m = re.search(r"last\s+(\d+)\s+(day|week|month)", t)
        days = 30
        if m:
            n, unit = int(m.group(1)), m.group(2)
            days = n * {"day": 1, "week": 7, "month": 30}[unit]
        return {"intent": "spending_analysis", "params": {"days": days}}

    if any(k in t for k in ["find transaction", "search transaction", "show transaction", "list transaction", "transactions from"]):
        return {"intent": "search_transactions", "params": {"query": text}}

    if any(k in t for k in ["schedule", "next week", "next month", "on friday", "tomorrow", "later"]) and any(k in t for k in ["transfer", "send", "pay "]) or ("schedule" in t and " to " in t):
        when = datetime.now(timezone.utc) + timedelta(days=7)
        if "tomorrow" in t:
            when = datetime.now(timezone.utc) + timedelta(days=1)
        elif "next month" in t:
            when = datetime.now(timezone.utc) + timedelta(days=30)
        return {"intent": "schedule_transfer", "params": {"amount": amount, "beneficiary": _extract_name(text), "execute_at": when.isoformat()}}

    if "bill" in t or any(any(k in t for k in kws) for kws in BILL_KEYWORDS.values()):
        category = "electricity"
        for cat, kws in BILL_KEYWORDS.items():
            if any(k in t for k in kws):
                category = cat
                break
        return {"intent": "pay_bill", "params": {"category": category, "amount": amount}}

    name = _extract_name(text)
    if any(k in t for k in ["transfer", "send money", "send $", "wire", "remit", "pay "]):
        return {"intent": "transfer_money", "params": {"amount": amount, "beneficiary": name}}
    if any(k in t for k in ["send", "shoot", "move", "give", "bhej", "bhejne", "transfer"]) and (name or " to " in t) and amount:
        return {"intent": "transfer_money", "params": {"amount": amount, "beneficiary": name}}

    return {"intent": "search_transactions", "params": {"query": text}}


LLM_SYSTEM = """You are the intent parser for a banking agent. Respond ONLY with JSON, no markdown.
Schema: {"intent": one of %s, "params": {"amount": number|null, "category": string|null, "beneficiary": string|null, "merchant": string|null, "days": number|null, "query": string|null, "execute_at": ISO8601|null}}""" % INTENTS


def _call_anthropic(text: str) -> str:
    r = httpx.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": settings.anthropic_api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": settings.llm_model or settings.anthropic_model,
            "max_tokens": 300,
            "system": LLM_SYSTEM,
            "messages": [{"role": "user", "content": text}],
        },
        timeout=20,
    )
    r.raise_for_status()
    return r.json()["content"][0]["text"]


def _call_groq(text: str) -> str:
    r = httpx.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {settings.groq_api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": settings.groq_model,
            "max_tokens": 300,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": LLM_SYSTEM},
                {"role": "user", "content": text},
            ],
        },
        timeout=20,
    )
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


PROVIDERS = {"anthropic": _call_anthropic, "groq": _call_groq}


def _validate(raw: str) -> dict | None:
    raw = re.sub(r"```json|```", "", raw).strip()
    out = json.loads(raw)
    if out.get("intent") not in INTENTS:
        return None
    params = {k: v for k, v in (out.get("params") or {}).items() if v is not None}
    if "amount" in params:
        params["amount"] = float(params["amount"])
        if params["amount"] <= 0:
            return None
    out["params"] = params
    return out


def parse(text: str) -> dict:
    provider = settings.resolve_provider()
    call = PROVIDERS.get(provider)
    if call is None:
        return parse_rule_based(text)
    try:
        out = _validate(call(text))
        if out is not None:
            out["provider"] = provider
            return out
        logging.warning("intent: %s returned invalid schema, falling back to rules", provider)
    except Exception as exc:
        logging.warning("intent: %s call failed (%s), falling back to rules", provider, exc)
    fallback = parse_rule_based(text)
    fallback["provider"] = "rules_fallback"
    return fallback
