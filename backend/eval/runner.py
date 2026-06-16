import json
import os
import random
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db import SessionLocal, engine, Base
from app.models import EvalRun
from app.seed import seed
from app import orchestrator, executor
from eval.tasks import build_suite

BASELINE_PATH = os.path.join(os.path.dirname(__file__), "baseline.json")
REGRESSION_TOLERANCE = 0.03


def run_suite(seed_val: int = 42, count: int = 100, chaos_rate: float = 0.08, run_id: str | None = None) -> dict:
    Base.metadata.create_all(engine)
    tasks = build_suite(seed_val, count)
    rng = random.Random(seed_val)
    results = []

    chaos_plan = {t["id"]: rng.random() < chaos_rate for t in tasks}

    for task in tasks:
        db = SessionLocal()
        seed(db, reset=True)
        injected = {"fired": False}

        def chaos(tool, attempt):
            if chaos_plan[task["id"]] and attempt == 1 and not injected["fired"] and not tool.startswith("bank.find") and tool != "bank.check_funds":
                injected["fired"] = True
                return True
            return False

        executor.CHAOS_HOOK = chaos
        t0 = time.time()
        wf = orchestrator.create_workflow(db, "user-001", task["request"])
        if wf.status == "awaiting_approval":
            from app.models import Approval
            from sqlalchemy import select
            ap = db.execute(select(Approval).where(Approval.workflow_id == wf.id)).scalars().first()
            wf = orchestrator.decide_approval(db, ap.id, approve=True, decided_by="eval-harness")
        elif wf.status == "executing":
            pass
        if wf.status in ("planned", "received"):
            wf = orchestrator.run_execution(db, wf, chaos=chaos)
        latency = (time.time() - t0) * 1000
        executor.CHAOS_HOOK = None

        blocked_expected = task["expected_risk_level"] == 3
        succeeded = wf.status == "completed" or (blocked_expected and wf.status == "blocked")
        recovered = injected["fired"] and wf.status == "completed"

        results.append({
            "task_id": task["id"],
            "request": task["request"],
            "expected_intent": task["expected_intent"],
            "actual_intent": wf.intent,
            "intent_correct": wf.intent == task["expected_intent"],
            "expected_risk_level": task["expected_risk_level"],
            "actual_risk_level": wf.risk_level,
            "risk_correct": task["expected_risk_level"] is None or wf.risk_level == task["expected_risk_level"],
            "status": wf.status,
            "succeeded": succeeded,
            "verified": bool(wf.verification.get("verified")) if wf.verification else False,
            "chaos_injected": injected["fired"],
            "recovered": recovered,
            "latency_ms": round(latency, 1),
        })
        db.close()

    risk_graded = [r for r in results if r["expected_risk_level"] is not None]
    chaos_tasks = [r for r in results if r["chaos_injected"]]
    latencies = [r["latency_ms"] for r in results]
    metrics = {
        "task_success_rate": round(sum(r["succeeded"] for r in results) / len(results), 4),
        "intent_accuracy": round(sum(r["intent_correct"] for r in results) / len(results), 4),
        "risk_classification_accuracy": round(sum(r["risk_correct"] for r in risk_graded) / len(risk_graded), 4),
        "approval_gating_accuracy": round(sum(1 for r in risk_graded if (r["actual_risk_level"] >= 1) == (r["expected_risk_level"] >= 1)) / len(risk_graded), 4),
        "verification_pass_rate": round(sum(r["verified"] for r in results if r["status"] == "completed") / max(1, sum(1 for r in results if r["status"] == "completed")), 4),
        "failure_recovery_rate": round(sum(r["recovered"] for r in chaos_tasks) / len(chaos_tasks), 4) if chaos_tasks else 1.0,
        "p50_latency_ms": round(statistics.median(latencies), 1),
        "p95_latency_ms": round(sorted(latencies)[int(0.95 * len(latencies)) - 1], 1),
        "chaos_injected_count": len(chaos_tasks),
    }
    failures = [r for r in results if not r["succeeded"] or not r["intent_correct"] or not r["risk_correct"]]
    regression = check_regression(metrics)

    db = SessionLocal()
    if run_id:
        run = db.get(EvalRun, run_id)
        run.metrics = metrics
        run.failures = failures[:20]
        run.regression = regression
        run.status = "complete"
        run.error = ""
    else:
        run = EvalRun(seed=seed_val, task_count=count, metrics=metrics, failures=failures[:20], regression=regression, status="complete")
        db.add(run)
    db.commit()
    run_id = run.id
    db.close()
    return {"run_id": run_id, "metrics": metrics, "failures": failures, "regression": regression, "results": results}


def check_regression(metrics: dict) -> dict:
    if not os.path.exists(BASELINE_PATH):
        with open(BASELINE_PATH, "w") as f:
            json.dump(metrics, f, indent=2)
        return {"status": "baseline_created"}
    with open(BASELINE_PATH) as f:
        baseline = json.load(f)
    regressions = []
    for key in ("task_success_rate", "intent_accuracy", "risk_classification_accuracy", "approval_gating_accuracy", "failure_recovery_rate"):
        if key in baseline and metrics.get(key, 0) < baseline[key] - REGRESSION_TOLERANCE:
            regressions.append({"metric": key, "baseline": baseline[key], "current": metrics[key]})
    return {"status": "regressed" if regressions else "passed", "regressions": regressions}


if __name__ == "__main__":
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    out = run_suite(count=count)
    print(json.dumps({"run_id": out["run_id"], "metrics": out["metrics"], "regression": out["regression"]}, indent=2))
    if out["regression"]["status"] == "regressed":
        sys.exit(1)
