from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import Bill, Transaction, Subscription, ScheduledTransfer


def verify(db: Session, plan: dict, outputs: dict) -> dict:
    spec = plan.get("verification", {})
    vtype = spec.get("type")
    checks = []

    def check(name, ok, detail=""):
        checks.append({"check": name, "passed": bool(ok), "detail": detail})

    if vtype == "bill_paid":
        bill_out = outputs.get(spec.get("bill_step", ""), {})
        pay_out = outputs.get(spec.get("payment_step", ""), {})
        bill = db.get(Bill, bill_out.get("id", ""))
        check("bill_status_paid", bill is not None and bill.status == "paid", f"status={getattr(bill, 'status', 'missing')}")
        check("confirmation_issued", bool(pay_out.get("confirmation")), pay_out.get("confirmation", ""))
        txn = db.get(Transaction, pay_out.get("transaction_id", "")) if pay_out.get("transaction_id") else None
        check("ledger_entry_exists", txn is not None and abs(txn.amount - bill_out.get("amount", -1)) < 0.01)

    elif vtype == "transfer_posted":
        out = outputs.get(spec.get("transfer_step", ""), {})
        txn = db.get(Transaction, out.get("transaction_id", "")) if out.get("transaction_id") else None
        check("ledger_entry_exists", txn is not None)
        if txn and spec.get("amount"):
            check("amount_matches", abs(txn.amount - spec["amount"]) < 0.01, f"ledger={getattr(txn, 'amount', None)} requested={spec['amount']}")
        check("confirmation_issued", bool(out.get("confirmation")))

    elif vtype == "transfer_scheduled":
        out = outputs.get(spec.get("schedule_step", ""), {})
        st = db.get(ScheduledTransfer, out.get("schedule_id", "")) if out.get("schedule_id") else None
        check("schedule_persisted", st is not None and st.status == "scheduled")
        check("execute_at_set", bool(out.get("execute_at")))

    elif vtype == "subscription_cancelled":
        out = outputs.get(spec.get("sub_step", ""), {})
        sub = db.get(Subscription, out.get("id", "")) if out.get("id") else None
        check("subscription_status_cancelled", sub is not None and sub.status == "cancelled", f"status={getattr(sub, 'status', 'missing')}")

    elif vtype == "transactions_flagged":
        out = outputs.get(spec.get("flag_step", ""), {})
        flagged_ids = out.get("flagged", [])
        all_flagged = bool(flagged_ids) and all((db.get(Transaction, tid) or Transaction(flagged=False)).flagged for tid in flagged_ids)
        check("transactions_flagged", all_flagged, f"count={len(flagged_ids)}")
        check("dispute_case_opened", bool(out.get("dispute_case")), out.get("dispute_case", ""))

    elif vtype == "report_generated":
        out = outputs.get(spec.get("report_step", ""), {})
        check("report_nonempty", bool(out))

    else:
        check("unknown_verification_type", False, str(vtype))

    return {"verified": all(c["passed"] for c in checks), "checks": checks}
