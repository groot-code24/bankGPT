from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from .models import Account, Beneficiary, Transaction
from .config import settings

READ_ONLY = {"spending_analysis", "search_transactions"}
LOW_RISK = {"schedule_transfer", "cancel_subscription", "investigate_transaction"}
MONEY_MOVEMENT = {"pay_bill", "transfer_money"}

def _level_bounds():
    vals = [float(x) for x in settings.risk_level_bounds.split(",")]
    return [(vals[0], 0), (vals[1], 1), (vals[2], 2), (10**9, 3)]


LEVEL_BOUNDS = _level_bounds()


def assess(db: Session, user_id: str, intent: str, params: dict, plan: dict) -> dict:
    factors = []
    score = 0.0

    if intent in READ_ONLY:
        factors.append({"factor": "read_only_action", "delta": 0})
        return _finalize(0.0, factors, force_level=0)

    if intent in LOW_RISK:
        score += 25
        factors.append({"factor": "state_changing_low_risk", "delta": 25})
    elif intent in MONEY_MOVEMENT:
        score += 50
        factors.append({"factor": "money_movement", "delta": 50})

    amount = params.get("amount") or 0
    balance = db.execute(
        select(func.sum(Account.balance)).where(Account.user_id == user_id)
    ).scalar() or 0.0

    if amount and intent in MONEY_MOVEMENT.union({"schedule_transfer"}):
        if balance > 0:
            pct = amount / balance
            if pct > 0.5:
                score += 35
                factors.append({"factor": "amount_over_50pct_balance", "delta": 35, "amount": amount, "balance": balance})
            elif pct > 0.2:
                score += 18
                factors.append({"factor": "amount_over_20pct_balance", "delta": 18, "amount": amount, "balance": balance})
        if amount >= 5000:
            score += 30
            factors.append({"factor": "large_absolute_amount", "delta": 30, "amount": amount})
        elif amount >= 1000:
            score += 12
            factors.append({"factor": "elevated_amount", "delta": 12, "amount": amount})
        if amount > balance:
            score += 40
            factors.append({"factor": "insufficient_funds", "delta": 40})

    if intent in {"transfer_money", "schedule_transfer"}:
        name = (params.get("beneficiary") or "").strip()
        ben = None
        if name:
            ben = db.execute(
                select(Beneficiary).where(Beneficiary.user_id == user_id, func.lower(Beneficiary.name) == name.lower())
            ).scalar_one_or_none()
        if ben is None:
            score += 35
            factors.append({"factor": "unknown_beneficiary", "delta": 35, "beneficiary": name or "unspecified"})
        elif not ben.trusted:
            score += 15
            factors.append({"factor": "untrusted_beneficiary", "delta": 15, "beneficiary": name})
        else:
            factors.append({"factor": "trusted_beneficiary", "delta": 0, "beneficiary": name})

    day_ago = datetime.now(timezone.utc) - timedelta(days=1)
    velocity = db.execute(
        select(func.count(Transaction.id)).where(
            Transaction.direction == "debit", Transaction.created_at >= day_ago
        )
    ).scalar() or 0
    if velocity > 8:
        score += 12
        factors.append({"factor": "high_outbound_velocity_24h", "delta": 12, "count": velocity})

    return _finalize(score, factors)


def _finalize(score: float, factors: list, force_level: int | None = None) -> dict:
    if force_level is not None:
        level = force_level
    else:
        level = 3
        for bound, lvl in LEVEL_BOUNDS:
            if score < bound:
                level = lvl
                break
    return {"score": round(score, 1), "level": level, "factors": factors}
