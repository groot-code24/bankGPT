import random
import time
from sqlalchemy import select
from sqlalchemy.orm import Session
from .config import settings
from .models import ToolInvocation
from .tools import bank_api
from .tools.bank_api import ToolError
from .tools.browser import browser_pay_bill
from . import audit


def _registry():
    return {
        "bank.find_bill": bank_api.find_bill,
        "bank.check_funds": bank_api.check_funds,
        "bank.pay_bill": bank_api.pay_bill,
        "bank.reverse_payment": bank_api.reverse_payment,
        "bank.resolve_beneficiary": bank_api.resolve_beneficiary,
        "bank.create_transfer": bank_api.create_transfer,
        "bank.schedule_transfer": bank_api.schedule_transfer,
        "bank.cancel_scheduled": bank_api.cancel_scheduled,
        "bank.find_subscription": bank_api.find_subscription,
        "bank.cancel_subscription": bank_api.cancel_subscription,
        "bank.reactivate_subscription": bank_api.reactivate_subscription,
        "bank.spending_summary": bank_api.spending_summary,
        "bank.search_transactions": bank_api.search_transactions,
        "bank.find_anomalies": bank_api.find_anomalies,
        "bank.flag_transactions": bank_api.flag_transactions,
        "bank.unflag_transactions": bank_api.unflag_transactions,
        "browser.pay_bill": browser_pay_bill,
    }


REGISTRY = _registry()

CHAOS_HOOK = None

ARG_REWRITES = {
    "amount_from": "amount",
    "bill_id_from": "bill_id",
    "beneficiary_id_from": "beneficiary_id",
    "subscription_id_from": "subscription_id",
    "txn_ids_from": "txn_ids",
}


def _resolve_args(raw_args: dict, outputs: dict) -> dict:
    args = {}
    for k, v in raw_args.items():
        if k in ARG_REWRITES and isinstance(v, str) and "." in v:
            step_id, field = v.split(".", 1)
            args[ARG_REWRITES[k]] = outputs.get(step_id, {}).get(field)
        else:
            args[k] = v
    return args


class ExecutionResult:
    def __init__(self):
        self.outputs: dict = {}
        self.completed: list = []
        self.failed_step: str | None = None
        self.error: str = ""
        self.compensated: list = []

    @property
    def success(self) -> bool:
        return self.failed_step is None


def execute_plan(db: Session, workflow_id: str, plan: dict, chaos=None) -> ExecutionResult:
    chaos = chaos or CHAOS_HOOK
    res = ExecutionResult()
    for step in plan.get("steps", []):
        args = _resolve_args(step.get("args", {}), res.outputs)
        ok, output, error = _run_step(db, workflow_id, step, args, chaos)
        if ok:
            res.outputs[step["id"]] = output
            res.completed.append(step)
        else:
            res.failed_step = step["id"]
            res.error = error
            audit.append(db, workflow_id, "execution.step_failed", {"step": step["id"], "tool": step["tool"], "error": error})
            _compensate(db, workflow_id, res)
            break
    return res


def _run_step(db: Session, workflow_id: str, step: dict, args: dict, chaos):
    tool = step["tool"]
    fn = REGISTRY.get(tool)
    if fn is None:
        return False, None, f"Unknown tool {tool}"
    idem_key = f"{workflow_id}:{step['id']}"
    existing = db.execute(select(ToolInvocation).where(ToolInvocation.idempotency_key == idem_key, ToolInvocation.status == "success")).scalar_one_or_none()
    if existing:
        return True, existing.result, ""

    inv = ToolInvocation(workflow_id=workflow_id, step_id=step["id"], tool=tool, args={k: v for k, v in args.items() if k != "db"}, idempotency_key=idem_key)
    db.add(inv)
    db.commit()

    last_err = ""
    for attempt in range(1, settings.max_retries + 1):
        inv.attempts = attempt
        t0 = time.time()
        try:
            if chaos and chaos(tool, attempt):
                raise ToolError("Injected transient failure", retryable=True)
            def audit_step(ev, payload):
                audit.append(db, workflow_id, ev, {**payload, "step": step["id"]})
            kwargs = dict(args)
            if tool.startswith("browser."):
                kwargs["audit_step"] = audit_step
            output = fn(db, **kwargs)
            inv.latency_ms = round((time.time() - t0) * 1000, 1)
            inv.status = "success"
            inv.result = output
            db.commit()
            audit.append(db, workflow_id, "execution.step_succeeded", {"step": step["id"], "tool": tool, "attempt": attempt, "latency_ms": inv.latency_ms, "output": output})
            return True, output, ""
        except ToolError as e:
            last_err = str(e)
            inv.latency_ms = round((time.time() - t0) * 1000, 1)
            db.commit()
            if not e.retryable or attempt == settings.max_retries:
                break
            delay = settings.retry_base_delay * (2 ** (attempt - 1)) * (1 + random.random() * 0.3)
            audit.append(db, workflow_id, "execution.retry", {"step": step["id"], "tool": tool, "attempt": attempt, "delay_s": round(delay, 2), "error": last_err})
            time.sleep(delay)
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
            db.commit()
            break
    inv.status = "failed"
    inv.result = {"error": last_err}
    db.commit()
    return False, None, last_err


def _compensate(db: Session, workflow_id: str, res: ExecutionResult):
    for step in reversed(res.completed):
        comp_tool = step.get("compensation")
        if not comp_tool:
            continue
        fn = REGISTRY.get(comp_tool)
        if not fn:
            continue
        output = res.outputs.get(step["id"], {})
        try:
            comp_args = {k: v for k, v in output.items() if k in {"transaction_id", "bill_id", "schedule_id", "subscription_id", "flagged", "txn_ids"}}
            fn(db, **comp_args)
            res.compensated.append(step["id"])
            audit.append(db, workflow_id, "execution.compensated", {"step": step["id"], "compensation": comp_tool, "args": comp_args})
        except Exception as e:
            audit.append(db, workflow_id, "execution.compensation_failed", {"step": step["id"], "error": str(e)})
