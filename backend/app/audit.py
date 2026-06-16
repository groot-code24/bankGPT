import hashlib
import json
import os
import time
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .models import AuditEvent
from .config import settings

GENESIS = "0" * 64


def _write_anchor(seq: int, h: str):
    line = json.dumps({"seq": seq, "hash": h, "ts": time.time()})
    with open(settings.audit_anchor_path, "a") as f:
        f.write(line + "\n")


def _load_anchors() -> list[dict]:
    if not os.path.exists(settings.audit_anchor_path):
        return []
    anchors = []
    with open(settings.audit_anchor_path) as f:
        for line in f:
            line = line.strip()
            if line:
                anchors.append(json.loads(line))
    return anchors


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def append(db: Session, workflow_id: str, event_type: str, payload: dict) -> AuditEvent:
    last = db.execute(select(AuditEvent).order_by(AuditEvent.seq.desc()).limit(1)).scalar_one_or_none()
    prev_hash = last.hash if last else GENESIS
    body = f"{prev_hash}|{workflow_id}|{event_type}|{_canonical(payload)}"
    ev = AuditEvent(
        workflow_id=workflow_id,
        event_type=event_type,
        payload=payload,
        prev_hash=prev_hash,
        hash=hashlib.sha256(body.encode()).hexdigest(),
    )
    db.add(ev)
    db.commit()
    if ev.seq % settings.audit_anchor_interval == 0 or event_type.startswith("workflow.completed") or event_type.startswith("workflow.blocked"):
        _write_anchor(ev.seq, ev.hash)
    return ev


def verify_chain(db: Session) -> dict:
    events = db.execute(select(AuditEvent).order_by(AuditEvent.seq.asc())).scalars().all()
    by_seq = {}
    prev = GENESIS
    for ev in events:
        body = f"{prev}|{ev.workflow_id}|{ev.event_type}|{_canonical(ev.payload)}"
        if ev.prev_hash != prev or hashlib.sha256(body.encode()).hexdigest() != ev.hash:
            return {"valid": False, "broken_at_seq": ev.seq, "events": len(events)}
        prev = ev.hash
        by_seq[ev.seq] = ev.hash
    anchors = _load_anchors()
    mismatches = []
    for a in anchors:
        if by_seq.get(a["seq"]) != a["hash"]:
            mismatches.append({"seq": a["seq"], "expected": a["hash"], "found": by_seq.get(a["seq"])})
    return {
        "valid": True and not mismatches,
        "chain_internally_consistent": True,
        "events": len(events),
        "anchors_checked": len(anchors),
        "anchor_mismatches": mismatches,
        "anchored": bool(anchors) and not mismatches,
    }
