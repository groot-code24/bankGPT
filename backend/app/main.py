import asyncio
import json as jsonlib
from datetime import datetime, timedelta, timezone
from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks, Header, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from .db import Base, engine, get_db, SessionLocal
from .config import settings
from .models import Workflow, Approval, AuditEvent, ToolInvocation, EvalRun, Account, Bill, Subscription, Beneficiary
from .schemas import WorkflowCreate, ApprovalDecision, EvalRequest
from . import orchestrator, audit
from .seed import seed
from .portal import PORTAL_HTML

app = FastAPI(title="BankGPT MVP", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
def startup():
    Base.metadata.create_all(engine)
    db = SessionLocal()
    seed(db)
    db.close()


def wf_dict(wf: Workflow, db: Session) -> dict:
    approval = db.execute(select(Approval).where(Approval.workflow_id == wf.id).order_by(Approval.created_at.desc())).scalars().first()
    return {
        "id": wf.id, "user_id": wf.user_id, "raw_request": wf.raw_request,
        "intent": wf.intent, "params": wf.params, "plan": wf.plan,
        "risk": {"score": wf.risk_score, "level": wf.risk_level, "factors": wf.risk_factors},
        "status": wf.status, "result": wf.result, "verification": wf.verification,
        "error": wf.error, "created_at": wf.created_at.isoformat(),
        "approval": {"id": approval.id, "status": approval.status, "summary": approval.summary, "level": approval.required_level} if approval else None,
    }


@app.post("/api/workflows")
def create_workflow(body: WorkflowCreate, response: Response, db: Session = Depends(get_db), idempotency_key: str = Header(default="", alias="Idempotency-Key")):
    user = settings.demo_user_id
    if idempotency_key:
        existing = db.execute(
            select(Workflow).where(Workflow.user_id == user, Workflow.idempotency_key == idempotency_key)
        ).scalars().first()
        if existing:
            response.headers["Idempotency-Replayed"] = "true"
            return wf_dict(existing, db)
    else:
        window = datetime.now(timezone.utc) - timedelta(seconds=settings.idempotency_window_seconds)
        dup = db.execute(
            select(Workflow).where(
                Workflow.user_id == user,
                Workflow.raw_request == body.request,
                Workflow.created_at >= window,
            ).order_by(Workflow.created_at.desc())
        ).scalars().first()
        if dup:
            response.headers["Idempotency-Replayed"] = "true"
            return wf_dict(dup, db)
    wf = orchestrator.create_workflow(db, user, body.request, idempotency_key=idempotency_key)
    return wf_dict(wf, db)


@app.get("/api/workflows")
def list_workflows(limit: int = 25, db: Session = Depends(get_db)):
    rows = db.execute(select(Workflow).order_by(Workflow.created_at.desc()).limit(limit)).scalars().all()
    return [wf_dict(w, db) for w in rows]


@app.get("/api/workflows/{wf_id}")
def get_workflow(wf_id: str, db: Session = Depends(get_db)):
    wf = db.get(Workflow, wf_id)
    if not wf:
        raise HTTPException(404, "Workflow not found")
    return wf_dict(wf, db)


TERMINAL_STATUSES = {"completed", "blocked", "rejected", "failed", "compensated", "verification_failed"}


@app.get("/api/workflows/{wf_id}/stream")
async def stream_workflow(wf_id: str):
    async def gen():
        last = None
        for _ in range(900):
            db = SessionLocal()
            wf = db.get(Workflow, wf_id)
            if wf is None:
                db.close()
                yield 'event: error\ndata: {"detail": "not found"}\n\n'
                return
            payload = jsonlib.dumps(wf_dict(wf, db), default=str)
            status = wf.status
            db.close()
            if payload != last:
                yield f"data: {payload}\n\n"
                last = payload
            if status in TERMINAL_STATUSES or status == "awaiting_approval":
                yield "event: settled\ndata: {}\n\n"
                return
            await asyncio.sleep(0.25)
        yield "event: timeout\ndata: {}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/workflows/{wf_id}/replay")
def replay_workflow(wf_id: str, db: Session = Depends(get_db)):
    events = db.execute(select(AuditEvent).where(AuditEvent.workflow_id == wf_id).order_by(AuditEvent.seq.asc())).scalars().all()
    if not events:
        raise HTTPException(404, "No audit trail for workflow")
    return {"workflow_id": wf_id, "frames": [
        {"seq": e.seq, "at": e.created_at.isoformat(), "event": e.event_type, "payload": e.payload, "hash": e.hash[:12]} for e in events
    ]}


@app.post("/api/approvals/{approval_id}/decision")
def decide(approval_id: str, body: ApprovalDecision, db: Session = Depends(get_db)):
    try:
        wf = orchestrator.decide_approval(db, approval_id, body.approve, body.decided_by, body.reason)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return wf_dict(wf, db)


@app.get("/api/approvals/pending")
def pending_approvals(db: Session = Depends(get_db)):
    rows = db.execute(select(Approval).where(Approval.status == "pending").order_by(Approval.created_at.asc())).scalars().all()
    return [{"id": a.id, "workflow_id": a.workflow_id, "level": a.required_level, "summary": a.summary, "created_at": a.created_at.isoformat()} for a in rows]


@app.get("/api/audit")
def audit_events(workflow_id: str = "", event_type: str = "", limit: int = 200, db: Session = Depends(get_db)):
    q = select(AuditEvent).order_by(AuditEvent.seq.desc()).limit(limit)
    if workflow_id:
        q = q.where(AuditEvent.workflow_id == workflow_id)
    if event_type:
        q = q.where(AuditEvent.event_type.contains(event_type))
    rows = db.execute(q).scalars().all()
    return [{"seq": e.seq, "workflow_id": e.workflow_id, "event_type": e.event_type, "payload": e.payload,
             "hash": e.hash, "prev_hash": e.prev_hash, "created_at": e.created_at.isoformat()} for e in rows]


@app.get("/api/audit/verify")
def audit_verify(db: Session = Depends(get_db)):
    return audit.verify_chain(db)


@app.get("/api/bank/snapshot")
def bank_snapshot(db: Session = Depends(get_db)):
    user = settings.demo_user_id
    accounts = db.execute(select(Account).where(Account.user_id == user)).scalars().all()
    bills = db.execute(select(Bill).where(Bill.user_id == user)).scalars().all()
    subs = db.execute(select(Subscription).where(Subscription.user_id == user)).scalars().all()
    bens = db.execute(select(Beneficiary).where(Beneficiary.user_id == user)).scalars().all()
    return {
        "accounts": [{"id": a.id, "name": a.name, "balance": round(a.balance, 2)} for a in accounts],
        "bills": [{"biller": b.biller, "category": b.category, "amount": b.amount, "status": b.status, "due": b.due_date.isoformat()} for b in bills],
        "subscriptions": [{"merchant": s.merchant, "amount": s.amount, "status": s.status} for s in subs],
        "beneficiaries": [{"name": b.name, "trusted": b.trusted} for b in bens],
    }


@app.post("/api/bank/reset")
def bank_reset(db: Session = Depends(get_db)):
    seed(db, reset=True)
    return {"reset": True}


def _run_eval_job(run_id: str, seed: int, count: int, chaos_rate: float):
    from eval.runner import run_suite
    try:
        run_suite(seed_val=seed, count=count, chaos_rate=chaos_rate, run_id=run_id)
    except Exception as exc:
        db = SessionLocal()
        run = db.get(EvalRun, run_id)
        if run:
            run.status = "failed"
            run.error = str(exc)[:500]
            db.commit()
        db.close()


@app.post("/api/eval/run")
def run_eval(body: EvalRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    run = EvalRun(seed=body.seed, task_count=body.task_count, status="running")
    db.add(run)
    db.commit()
    run_id = run.id
    background.add_task(_run_eval_job, run_id, body.seed, body.task_count, body.chaos_rate)
    return {"run_id": run_id, "status": "running"}


@app.get("/api/eval/runs")
def eval_runs(db: Session = Depends(get_db)):
    rows = db.execute(select(EvalRun).order_by(EvalRun.created_at.desc()).limit(20)).scalars().all()
    return [{"id": r.id, "created_at": r.created_at.isoformat(), "task_count": r.task_count, "status": r.status, "error": r.error, "metrics": r.metrics, "regression": r.regression} for r in rows]


@app.get("/portal", response_class=HTMLResponse)
def portal():
    return PORTAL_HTML


@app.get("/api/health")
def health():
    return {"ok": True, "execution_mode": settings.execution_mode, "llm_provider": settings.resolve_provider(), "llm_model": {"groq": settings.groq_model, "anthropic": settings.llm_model or settings.anthropic_model, "rules": "deterministic"}[settings.resolve_provider()]}
