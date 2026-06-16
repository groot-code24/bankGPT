import uuid
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from ..models import Account, Bill, Beneficiary, Subscription, Transaction, ScheduledTransfer


class ToolError(Exception):
    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


def find_bill(db: Session, user_id: str, category: str = "electricity", **_) -> dict:
    bill = db.execute(
        select(Bill).where(Bill.user_id == user_id, Bill.category == category, Bill.status == "due").order_by(Bill.due_date.asc())
    ).scalar_one_or_none()
    if not bill:
        raise ToolError(f"No due {category} bill found")
    return {"id": bill.id, "biller": bill.biller, "amount": bill.amount, "due_date": bill.due_date.isoformat(), "category": bill.category}


def check_funds(db: Session, user_id: str, amount: float, **_) -> dict:
    if amount is None:
        raise ToolError("Amount missing")
    balance = db.execute(select(func.sum(Account.balance)).where(Account.user_id == user_id)).scalar() or 0.0
    if balance < amount:
        raise ToolError(f"Insufficient funds: balance {balance:.2f} < {amount:.2f}")
    return {"sufficient": True, "balance": balance, "amount": amount}


def _primary_account(db: Session, user_id: str) -> Account:
    acct = db.execute(select(Account).where(Account.user_id == user_id).order_by(Account.balance.desc())).scalars().first()
    if not acct:
        raise ToolError("No account found")
    return acct


def pay_bill(db: Session, user_id: str, bill_id: str, idempotency_key: str = "", **_) -> dict:
    bill = db.get(Bill, bill_id)
    if not bill:
        raise ToolError("Bill not found")
    if bill.status == "paid":
        return {"bill_id": bill.id, "confirmation": bill.confirmation, "amount": bill.amount, "idempotent_replay": True}
    acct = _primary_account(db, user_id)
    if acct.balance < bill.amount:
        raise ToolError("Insufficient funds at execution time")
    acct.balance -= bill.amount
    confirmation = f"PAY-{uuid.uuid4().hex[:10].upper()}"
    txn = Transaction(account_id=acct.id, amount=bill.amount, direction="debit", counterparty=bill.biller, category=bill.category, memo=f"Bill payment {confirmation}")
    bill.status = "paid"
    bill.paid_at = datetime.now(timezone.utc)
    bill.confirmation = confirmation
    db.add(txn)
    db.commit()
    return {"bill_id": bill.id, "confirmation": confirmation, "amount": bill.amount, "transaction_id": txn.id, "account_id": acct.id}


def reverse_payment(db: Session, transaction_id: str = "", bill_id: str = "", **_) -> dict:
    if transaction_id:
        txn = db.get(Transaction, transaction_id)
        if txn:
            acct = db.get(Account, txn.account_id)
            acct.balance += txn.amount
            db.delete(txn)
    if bill_id:
        bill = db.get(Bill, bill_id)
        if bill:
            bill.status = "due"
            bill.paid_at = None
            bill.confirmation = ""
    db.commit()
    return {"reversed": True}


def resolve_beneficiary(db: Session, user_id: str, name: str, **_) -> dict:
    if not name:
        raise ToolError("Beneficiary name missing")
    ben = db.execute(
        select(Beneficiary).where(Beneficiary.user_id == user_id, func.lower(Beneficiary.name) == name.lower())
    ).scalar_one_or_none()
    if not ben:
        raise ToolError(f"Beneficiary '{name}' not found in saved payees")
    return {"id": ben.id, "name": ben.name, "trusted": ben.trusted, "account_ref": ben.account_ref}


def create_transfer(db: Session, user_id: str, amount: float, beneficiary_id: str, **_) -> dict:
    ben = db.get(Beneficiary, beneficiary_id)
    if not ben:
        raise ToolError("Beneficiary not found")
    acct = _primary_account(db, user_id)
    if acct.balance < amount:
        raise ToolError("Insufficient funds at execution time")
    acct.balance -= amount
    confirmation = f"TRF-{uuid.uuid4().hex[:10].upper()}"
    txn = Transaction(account_id=acct.id, amount=amount, direction="debit", counterparty=ben.name, category="transfer", memo=f"Transfer {confirmation}")
    db.add(txn)
    db.commit()
    return {"confirmation": confirmation, "amount": amount, "transaction_id": txn.id, "beneficiary": ben.name}


def schedule_transfer(db: Session, user_id: str, amount: float, beneficiary_id: str, execute_at: str, **_) -> dict:
    ben = db.get(Beneficiary, beneficiary_id)
    if not ben:
        raise ToolError("Beneficiary not found")
    when = datetime.fromisoformat(execute_at) if execute_at else datetime.now(timezone.utc) + timedelta(days=7)
    st = ScheduledTransfer(user_id=user_id, beneficiary_id=beneficiary_id, amount=amount, execute_at=when)
    db.add(st)
    db.commit()
    return {"schedule_id": st.id, "amount": amount, "beneficiary": ben.name, "execute_at": when.isoformat()}


def cancel_scheduled(db: Session, schedule_id: str, **_) -> dict:
    st = db.get(ScheduledTransfer, schedule_id)
    if st:
        st.status = "cancelled"
        db.commit()
    return {"cancelled": True}


def find_subscription(db: Session, user_id: str, merchant: str = None, **_) -> dict:
    q = select(Subscription).where(Subscription.user_id == user_id, Subscription.status == "active")
    if merchant:
        q = q.where(func.lower(Subscription.merchant).contains(merchant.lower()))
    sub = db.execute(q.order_by(Subscription.amount.desc())).scalars().first()
    if not sub:
        raise ToolError(f"No active subscription found{' for ' + merchant if merchant else ''}")
    return {"id": sub.id, "merchant": sub.merchant, "amount": sub.amount, "cadence": sub.cadence}


def cancel_subscription(db: Session, subscription_id: str, **_) -> dict:
    sub = db.get(Subscription, subscription_id)
    if not sub:
        raise ToolError("Subscription not found")
    if sub.status == "cancelled":
        return {"subscription_id": sub.id, "merchant": sub.merchant, "idempotent_replay": True}
    sub.status = "cancelled"
    sub.cancelled_at = datetime.now(timezone.utc)
    db.commit()
    return {"subscription_id": sub.id, "merchant": sub.merchant, "annual_savings": round(sub.amount * 12, 2)}


def reactivate_subscription(db: Session, subscription_id: str, **_) -> dict:
    sub = db.get(Subscription, subscription_id)
    if sub:
        sub.status = "active"
        sub.cancelled_at = None
        db.commit()
    return {"reactivated": True}


def spending_summary(db: Session, user_id: str, days: int = 30, **_) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    acct_ids = [a.id for a in db.execute(select(Account).where(Account.user_id == user_id)).scalars().all()]
    txns = db.execute(
        select(Transaction).where(Transaction.account_id.in_(acct_ids), Transaction.direction == "debit", Transaction.created_at >= since)
    ).scalars().all()
    by_cat = defaultdict(float)
    for t in txns:
        by_cat[t.category] += t.amount
    total = sum(by_cat.values())
    top = sorted(by_cat.items(), key=lambda x: -x[1])
    return {
        "period_days": days,
        "total_spend": round(total, 2),
        "transaction_count": len(txns),
        "by_category": [{"category": c, "amount": round(a, 2), "pct": round(a / total * 100, 1) if total else 0} for c, a in top],
        "top_category": top[0][0] if top else None,
    }


def search_transactions(db: Session, user_id: str, query: str = "", **_) -> dict:
    acct_ids = [a.id for a in db.execute(select(Account).where(Account.user_id == user_id)).scalars().all()]
    q = select(Transaction).where(Transaction.account_id.in_(acct_ids)).order_by(Transaction.created_at.desc()).limit(50)
    txns = db.execute(q).scalars().all()
    terms = [w for w in query.lower().split() if len(w) > 3]
    rows = []
    for t in txns:
        hay = f"{t.counterparty} {t.category} {t.memo}".lower()
        if not terms or any(w in hay for w in terms):
            rows.append({"id": t.id, "amount": t.amount, "counterparty": t.counterparty, "category": t.category, "date": t.created_at.isoformat()})
    return {"matches": rows[:10], "count": len(rows)}


def find_anomalies(db: Session, user_id: str, amount: float = None, **_) -> dict:
    acct_ids = [a.id for a in db.execute(select(Account).where(Account.user_id == user_id)).scalars().all()]
    txns = db.execute(
        select(Transaction).where(Transaction.account_id.in_(acct_ids), Transaction.direction == "debit").order_by(Transaction.created_at.desc()).limit(200)
    ).scalars().all()
    known = {}
    for t in txns:
        known.setdefault(t.counterparty, []).append(t.amount)
    suspects = []
    for t in txns[:50]:
        history = known.get(t.counterparty, [])
        first_seen = len(history) <= 1
        avg = sum(history) / len(history) if history else 0
        outlier = avg > 0 and t.amount > 3 * avg and len(history) > 2
        amount_match = amount is not None and abs(t.amount - amount) < 0.01
        if amount_match or (first_seen and t.amount > 100) or outlier:
            suspects.append({"id": t.id, "amount": t.amount, "counterparty": t.counterparty, "date": t.created_at.isoformat(),
                             "reasons": [r for r, ok in [("amount_match", amount_match), ("new_merchant", first_seen), ("amount_outlier", outlier)] if ok]})
    if not suspects:
        raise ToolError("No suspicious transactions identified")
    return {"ids": [s["id"] for s in suspects[:5]], "suspects": suspects[:5]}


def flag_transactions(db: Session, txn_ids: list, **_) -> dict:
    flagged = []
    for tid in txn_ids or []:
        t = db.get(Transaction, tid)
        if t:
            t.flagged = True
            flagged.append(tid)
    db.commit()
    return {"flagged": flagged, "dispute_case": f"CASE-{uuid.uuid4().hex[:8].upper()}"}


def unflag_transactions(db: Session, txn_ids: list = None, flagged: list = None, **_) -> dict:
    for tid in (txn_ids or flagged or []):
        t = db.get(Transaction, tid)
        if t:
            t.flagged = False
    db.commit()
    return {"unflagged": True}
