from datetime import datetime, timezone
from sqlalchemy.orm import Session
from .config import settings
from .models import Workflow, Approval
from . import intent as intent_mod, planner, risk, executor, verifier, audit

LEVEL_LABELS = {0: "read_only", 1: "low_risk", 2: "money_movement", 3: "blocked"}


def create_workflow(db: Session, user_id: str, raw_request: str, idempotency_key: str = "") -> Workflow:
    wf = Workflow(user_id=user_id, raw_request=raw_request, status="received", idempotency_key=idempotency_key)
    db.add(wf)
    db.commit()
    audit.append(db, wf.id, "workflow.received", {"request": raw_request, "user_id": user_id})

    parsed = intent_mod.parse(raw_request)
    wf.intent = parsed["intent"]
    wf.params = parsed["params"]
    db.commit()
    audit.append(db, wf.id, "intent.detected", parsed)

    plan = planner.build_plan(wf.intent, wf.params, user_id)
    wf.plan = plan
    wf.status = "planned"
    db.commit()
    audit.append(db, wf.id, "plan.generated", {"steps": [{"id": s["id"], "tool": s["tool"]} for s in plan["steps"]], "verification": plan["verification"]})

    assessment = risk.assess(db, user_id, wf.intent, wf.params, plan)
    wf.risk_score = assessment["score"]
    wf.risk_level = assessment["level"]
    wf.risk_factors = assessment["factors"]
    db.commit()
    audit.append(db, wf.id, "risk.assessed", {**assessment, "label": LEVEL_LABELS[assessment["level"]]})

    if wf.risk_level == 3:
        wf.status = "blocked"
        db.commit()
        audit.append(db, wf.id, "workflow.blocked", {"reason": "risk level 3 requires manual review", "factors": assessment["factors"]})
        return wf

    if wf.risk_level >= 1:
        summary = _approval_summary(wf)
        ap = Approval(workflow_id=wf.id, required_level=wf.risk_level, summary=summary)
        db.add(ap)
        wf.status = "awaiting_approval"
        db.commit()
        audit.append(db, wf.id, "approval.requested", {"approval_id": ap.id, "level": wf.risk_level, "summary": summary})
        return wf

    return run_execution(db, wf)


def decide_approval(db: Session, approval_id: str, approve: bool, decided_by: str, reason: str = "") -> Workflow:
    ap = db.get(Approval, approval_id)
    if not ap or ap.status != "pending":
        raise ValueError("Approval not found or already decided")
    ap.status = "approved" if approve else "rejected"
    ap.decided_by = decided_by
    ap.reason = reason
    ap.decided_at = datetime.now(timezone.utc)
    wf = db.get(Workflow, ap.workflow_id)
    db.commit()
    audit.append(db, wf.id, "approval.decided", {"approval_id": ap.id, "decision": ap.status, "by": decided_by, "reason": reason})
    if not approve:
        wf.status = "rejected"
        db.commit()
        audit.append(db, wf.id, "workflow.rejected", {"reason": reason or "declined by approver"})
        return wf
    return run_execution(db, wf)


def run_execution(db: Session, wf: Workflow, chaos=None) -> Workflow:
    wf.status = "executing"
    db.commit()
    audit.append(db, wf.id, "execution.started", {"mode": settings.execution_mode})

    res = executor.execute_plan(db, wf.id, wf.plan, chaos=chaos)
    if not res.success:
        wf.status = "compensated" if res.compensated else "failed"
        wf.error = res.error
        db.commit()
        audit.append(db, wf.id, "workflow.failed", {"failed_step": res.failed_step, "error": res.error, "compensated_steps": res.compensated})
        return wf

    wf.status = "verifying"
    wf.result = res.outputs
    db.commit()
    verification = verifier.verify(db, wf.plan, res.outputs)
    wf.verification = verification
    db.commit()
    audit.append(db, wf.id, "verification.completed", verification)

    if verification["verified"]:
        wf.status = "completed"
        audit.append(db, wf.id, "workflow.completed", {"outputs": _terminal_output(wf)})
    else:
        wf.status = "verification_failed"
        wf.error = "Post-execution verification failed"
        audit.append(db, wf.id, "workflow.verification_failed", verification)
    db.commit()
    return wf


def _terminal_output(wf: Workflow) -> dict:
    last_step = wf.plan["steps"][-1]["id"] if wf.plan.get("steps") else None
    return wf.result.get(last_step, {}) if last_step else {}


def _approval_summary(wf: Workflow) -> str:
    p = wf.params
    if wf.intent == "pay_bill":
        return f"Pay {p.get('category', 'utility')} bill" + (f" (~${p['amount']:.2f})" if p.get("amount") else "")
    if wf.intent == "transfer_money":
        return f"Transfer ${p.get('amount', 0):.2f} to {p.get('beneficiary', 'unspecified payee')}"
    if wf.intent == "schedule_transfer":
        return f"Schedule ${p.get('amount', 0):.2f} transfer to {p.get('beneficiary', 'unspecified payee')}"
    if wf.intent == "cancel_subscription":
        return f"Cancel {p.get('merchant') or 'largest active'} subscription"
    if wf.intent == "investigate_transaction":
        return "Flag suspicious transactions and open dispute case"
    return wf.raw_request[:120]
