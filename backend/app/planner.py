from datetime import datetime, timezone


def build_plan(intent: str, params: dict, user_id: str) -> dict:
    steps = []
    verification = {}

    if intent == "pay_bill":
        steps = [
            {"id": "s1", "tool": "bank.find_bill", "args": {"user_id": user_id, "category": params.get("category", "electricity")}, "compensation": None},
            {"id": "s2", "tool": "bank.check_funds", "args": {"user_id": user_id, "amount_from": "s1.amount"}, "compensation": None},
            {"id": "s3", "tool": "browser.pay_bill", "args": {"user_id": user_id, "bill_id_from": "s1.id"}, "compensation": "bank.reverse_payment"},
        ]
        verification = {"type": "bill_paid", "bill_step": "s1", "payment_step": "s3"}

    elif intent == "transfer_money":
        steps = [
            {"id": "s1", "tool": "bank.resolve_beneficiary", "args": {"user_id": user_id, "name": params.get("beneficiary")}, "compensation": None},
            {"id": "s2", "tool": "bank.check_funds", "args": {"user_id": user_id, "amount": params.get("amount")}, "compensation": None},
            {"id": "s3", "tool": "bank.create_transfer", "args": {"user_id": user_id, "amount": params.get("amount"), "beneficiary_id_from": "s1.id"}, "compensation": "bank.reverse_payment"},
        ]
        verification = {"type": "transfer_posted", "transfer_step": "s3", "amount": params.get("amount")}

    elif intent == "schedule_transfer":
        steps = [
            {"id": "s1", "tool": "bank.resolve_beneficiary", "args": {"user_id": user_id, "name": params.get("beneficiary")}, "compensation": None},
            {"id": "s2", "tool": "bank.schedule_transfer", "args": {"user_id": user_id, "amount": params.get("amount"), "beneficiary_id_from": "s1.id", "execute_at": params.get("execute_at")}, "compensation": "bank.cancel_scheduled"},
        ]
        verification = {"type": "transfer_scheduled", "schedule_step": "s2"}

    elif intent == "cancel_subscription":
        steps = [
            {"id": "s1", "tool": "bank.find_subscription", "args": {"user_id": user_id, "merchant": params.get("merchant")}, "compensation": None},
            {"id": "s2", "tool": "bank.cancel_subscription", "args": {"subscription_id_from": "s1.id"}, "compensation": "bank.reactivate_subscription"},
        ]
        verification = {"type": "subscription_cancelled", "sub_step": "s1"}

    elif intent == "spending_analysis":
        steps = [
            {"id": "s1", "tool": "bank.spending_summary", "args": {"user_id": user_id, "days": params.get("days", 30)}, "compensation": None},
        ]
        verification = {"type": "report_generated", "report_step": "s1"}

    elif intent == "investigate_transaction":
        steps = [
            {"id": "s1", "tool": "bank.find_anomalies", "args": {"user_id": user_id, "amount": params.get("amount")}, "compensation": None},
            {"id": "s2", "tool": "bank.flag_transactions", "args": {"txn_ids_from": "s1.ids"}, "compensation": "bank.unflag_transactions"},
        ]
        verification = {"type": "transactions_flagged", "flag_step": "s2"}

    elif intent == "search_transactions":
        steps = [
            {"id": "s1", "tool": "bank.search_transactions", "args": {"user_id": user_id, "query": params.get("query", "")}, "compensation": None},
        ]
        verification = {"type": "report_generated", "report_step": "s1"}

    return {
        "intent": intent,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "steps": steps,
        "verification": verification,
    }
