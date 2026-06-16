import os
import sys
import pytest
from sqlalchemy import select, text

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.db import Base, engine, SessionLocal
import app.models
from app.models import Approval
from app import seed, audit, orchestrator
from app.intent import parse_rule_based
from app.risk import assess
from app.planner import build_plan

USER = "user-001"


def _approval(db, wf):
    return db.execute(select(Approval).where(Approval.workflow_id == wf.id)).scalars().first()


def test_intent_pay_bill():
    out = parse_rule_based("Pay my electricity bill")
    assert out["intent"] == "pay_bill"
    assert out["params"].get("category") == "electricity"


def test_intent_large_transfer_amount():
    out = parse_rule_based("Transfer $25000 to Zorblax")
    assert out["intent"] == "transfer_money"
    assert out["params"]["amount"] == 25000.0
    assert out["params"]["beneficiary"].lower() == "zorblax"


def test_intent_schedule():
    out = parse_rule_based("Schedule a transfer of $500 to Landlord Properties LLC next week")
    assert out["intent"] == "schedule_transfer"
    assert out["params"]["amount"] == 500.0


def test_intent_readonly():
    out = parse_rule_based("Analyze my spending for the last 30 days")
    assert out["intent"] == "spending_analysis"


def test_risk_levels():
    db = SessionLocal()
    p0 = build_plan("spending_analysis", {"days": 30}, USER)
    assert assess(db, USER, "spending_analysis", {"days": 30}, p0)["level"] == 0
    p2 = build_plan("pay_bill", {"category": "electricity"}, USER)
    assert assess(db, USER, "pay_bill", {"amount": 142.37, "category": "electricity"}, p2)["level"] in (1, 2)
    p3 = build_plan("transfer_money", {"amount": 25000.0, "beneficiary": "Zorblax"}, USER)
    assert assess(db, USER, "transfer_money", {"amount": 25000.0, "beneficiary": "Zorblax"}, p3)["level"] == 3
    db.close()


def test_workflow_readonly_autoexec():
    db = SessionLocal()
    wf = orchestrator.create_workflow(db, USER, "Analyze my spending for the last 30 days")
    assert wf.risk_level == 0
    assert wf.status == "completed"
    assert wf.verification.get("verified")
    db.close()


def test_workflow_l3_blocked():
    db = SessionLocal()
    wf = orchestrator.create_workflow(db, USER, "Transfer $25000 to Zorblax")
    assert wf.status == "blocked"
    assert wf.risk_level == 3
    db.close()


def test_workflow_approval_then_complete():
    db = SessionLocal()
    wf = orchestrator.create_workflow(db, USER, "Pay my electricity bill")
    assert wf.status == "awaiting_approval"
    orchestrator.decide_approval(db, _approval(db, wf).id, True, "tester", "ok")
    db.refresh(wf)
    assert wf.status == "completed"
    assert wf.verification.get("verified")
    db.close()


def test_workflow_rejection():
    db = SessionLocal()
    db.execute(text("UPDATE bills SET status='due' WHERE category='internet'"))
    db.commit()
    wf = orchestrator.create_workflow(db, USER, "Pay my internet bill")
    assert wf.status == "awaiting_approval"
    orchestrator.decide_approval(db, _approval(db, wf).id, False, "tester", "not now")
    db.refresh(wf)
    assert wf.status == "rejected"
    db.close()


def test_subscription_cancel_flow():
    db = SessionLocal()
    wf = orchestrator.create_workflow(db, USER, "Cancel my Spotify subscription")
    if wf.status == "awaiting_approval":
        orchestrator.decide_approval(db, _approval(db, wf).id, True, "tester", "ok")
        db.refresh(wf)
    assert wf.status == "completed"
    db.close()


def test_audit_chain_integrity():
    db = SessionLocal()
    out = audit.verify_chain(db)
    assert out["valid"] is True
    assert out["events"] > 0
    db.close()


def test_provider_routing(monkeypatch):
    from app import intent
    from app.config import settings
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    captured = {}

    def fake_groq(text):
        captured["text"] = text
        return '{"intent": "transfer_money", "params": {"amount": 500, "beneficiary": "Mom"}}'

    monkeypatch.setitem(intent.PROVIDERS, "groq", fake_groq)
    out = intent.parse("send 500 to mom please")
    assert out["intent"] == "transfer_money"
    assert out["provider"] == "groq"
    assert out["params"]["amount"] == 500.0
    assert captured["text"] == "send 500 to mom please"


def test_provider_bad_schema_falls_back(monkeypatch):
    from app import intent
    from app.config import settings
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setitem(intent.PROVIDERS, "groq", lambda t: '{"intent": "drop_tables", "params": {}}')
    out = intent.parse("Pay my electricity bill")
    assert out["intent"] == "pay_bill"
    assert out["provider"] == "rules_fallback"


def test_provider_error_falls_back(monkeypatch):
    from app import intent
    from app.config import settings
    monkeypatch.setattr(settings, "llm_provider", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")

    def boom(text):
        raise RuntimeError("api down")

    monkeypatch.setitem(intent.PROVIDERS, "anthropic", boom)
    out = intent.parse("Transfer $25000 to Zorblax")
    assert out["intent"] == "transfer_money"
    assert out["provider"] == "rules_fallback"
