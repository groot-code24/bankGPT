<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:0f0c29,50:302b63,100:24243e&height=220&section=header&text=BankGPT&fontSize=88&fontColor=f1f5f9&animation=fadeIn&fontAlignY=42&desc=Safe%20Autonomous%20Financial%20Task%20Execution&descAlignY=64&descSize=21&descColor=a78bfa" width="100%"/>

<br/>

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white&style=flat-square)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&style=flat-square)](https://fastapi.tiangolo.com)
[![Next.js](https://img.shields.io/badge/Next.js-14-000000?logo=next.js&style=flat-square)](https://nextjs.org)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white&style=flat-square)](https://www.typescriptlang.org)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white&style=flat-square)](https://postgresql.org)
[![Redis](https://img.shields.io/badge/Redis-7-DC382D?logo=redis&logoColor=white&style=flat-square)](https://redis.io)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white&style=flat-square)](./docker-compose.yml)
[![Playwright](https://img.shields.io/badge/Playwright-1.49-45ba4b?logo=playwright&logoColor=white&style=flat-square)](https://playwright.dev)

<br/>

[![Benchmark](https://img.shields.io/badge/100%E2%80%93task%20benchmark-100%25%20success-22c55e?style=for-the-badge)](./backend/eval/)
[![Audit](https://img.shields.io/badge/audit%20ledger-SHA--256%20chain-7c3aed?style=for-the-badge)](./backend/app/audit.py)
[![Risk](https://img.shields.io/badge/risk%20engine-deterministic-f59e0b?style=for-the-badge)](./backend/app/risk.py)

<br/><br/>

<a href="#-demo-scenarios">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&size=15&pause=2500&color=A78BFA&center=true&vCenter=true&width=620&lines=%22Pay+my+electricity+bill%22;%22Transfer+%24500+to+Landlord+Properties+LLC%22;%22Cancel+my+Netflix+subscription%22;%22Flag+suspicious+transaction+of+%24487.23%22;%22Analyze+my+spending+for+the+last+30+days%22;%22Transfer+%2425000+to+Zorblax%22+%E2%86%92+BLOCKED" alt="Live demo queries" />
</a>

<br/><br/>

</div>

Type a financial request in plain English. BankGPT parses the intent, scores the risk with a deterministic factor ledger, routes through a human gate if needed, executes via browser automation or bank API, verifies the outcome against the actual database state, and appends every step to a tamper-evident SHA-256 hash-chained audit log.

The LLM does exactly one thing: parse intent. It never classifies risk, never executes actions, and never decides. That's by design.

---

## The Execution Pipeline

```
 User Input
     │
     ▼
 ┌──────────────────────────────────────────────────────────────────────┐
 │  INTENT                                                              │
 │  LLM parse (Groq / Claude) + deterministic rule fallback            │
 │  → typed intent + validated params (unknown intents rejected)        │
 └─────────────────────────────────┬────────────────────────────────────┘
                                   │
                                   ▼
 ┌──────────────────────────────────────────────────────────────────────┐
 │  PLAN                                                                │
 │  Typed step list per intent                                          │
 │  Each mutating step carries a compensation tool (saga pattern)       │
 │  Cross-step argument resolution without LLM in the loop             │
 └─────────────────────────────────┬────────────────────────────────────┘
                                   │
                                   ▼
 ┌──────────────────────────────────────────────────────────────────────┐
 │  RISK  —  pure function of facts, never an LLM call                 │
 │                                                                      │
 │  base intent score → amount vs balance → beneficiary trust →        │
 │  outbound velocity (24 h) → explainable factor ledger per workflow  │
 │                                                                      │
 │  Score  <20 → L0 auto-execute                                        │
 │         <45 → L1 approval required                                   │
 │         <75 → L2 strong approval required                            │
 │         ≥75 → L3 blocked, manual review                              │
 └───────┬──────────────┬──────────────────────────┬────────────────────┘
         │              │                          │
         ▼              ▼                          ▼
       L0: skip     L1 / L2:                     L3:
       approval    ┌──────────────┐             BLOCKED
                   │   APPROVAL   │          manual review
                   │  human gate  │          full factor
                   │  UI card +   │          ledger stored
                   │  SSE stream  │
                   └──────┬───────┘
                          │ approved
                          ▼
 ┌──────────────────────────────────────────────────────────────────────┐
 │  EXECUTE                                                             │
 │  Idempotency keys (workflow:step) prevent double-spend on retry      │
 │  Exponential backoff + jitter on transient failures                  │
 │  Permanent failure → reverse-order saga compensation                 │
 │  EXECUTION_MODE=auto → real Playwright; else simulated rail          │
 └─────────────────────────────────┬────────────────────────────────────┘
                                   │
                                   ▼
 ┌──────────────────────────────────────────────────────────────────────┐
 │  VERIFY                                                              │
 │  Post-conditions checked against actual database state               │
 │  Bill marked paid? Transfer posted? Subscription cancelled?          │
 │  Success is asserted, not assumed.                                   │
 └──────────────────────────────────────────────────────────────────────┘

  ◀── every event appended to SHA-256 hash-chained audit ledger ──▶
       hash = sha256(prev_hash | workflow_id | event_type | payload)
       chain head anchored to external append-only file on each terminal event
```

---

## Benchmark

100 tasks, seed 42, 8% chaos injection — seeded and fully reproducible.

| Metric | Score |
|:---|:---:|
| Task success rate | **100%** |
| Intent accuracy | **100%** |
| Risk classification accuracy | **100%** |
| Approval gating accuracy | **100%** |
| Verification pass rate | **100%** |
| Chaos recovery (8 injected failures) | **100%** |
| Latency p50 | ~79 ms |
| Latency p95 | ~963 ms |

A regression gate in [`eval/runner.py`](./backend/eval/) exits non-zero if any core metric drops more than 3% below [`eval/baseline.json`](./backend/eval/baseline.json). Safe to drop into CI as-is.

---

## Quickstart

### Local — SQLite, no Docker, fastest path

```bash
# Backend
cd backend
pip install -r requirements.txt
uvicorn app.main:app --port 8000        # seeds demo bank data on first start

# Frontend — second terminal
cd frontend
npm install
npm run dev                             # http://localhost:3000
```

### Docker — Postgres + Redis + full stack

```bash
docker compose up --build
# frontend → :3000   backend → :8000
```

### LLM keys (optional)

```bash
# Dev / testing — free Groq tier, Llama 3.3 70B
export GROQ_API_KEY=gsk_...

# Production — Claude Fable 5 via Anthropic API
export ANTHROPIC_API_KEY=sk-ant-...

# Provider auto-resolves: groq → anthropic → deterministic rules
# Force one:  LLM_PROVIDER=groq | anthropic | rules
```

The pipeline runs fully offline without any API key. The rule-based parser handles all eval tasks — that's how the benchmark stays reproducible with zero network cost.

### Browser automation (optional)

```bash
playwright install chromium
# Enables the real Playwright rail against /portal (sandbox biller)
# Without it, a simulated rail runs with identical step semantics and audit events
```

### Run the benchmark and tests

```bash
cd backend
python3 eval/runner.py 100              # exits non-zero on regression
python3 -m pytest tests/ -q
```

---

## Demo Scenarios

| Type this | What happens |
|:---|:---|
| `Pay my electricity bill` | L2 → approval card → Playwright pays PG&E $142.37 → verified, confirmation ID returned |
| `Cancel my Netflix subscription` | L1 → approval → cancelled → verified |
| `There's a suspicious transaction of $487.23 I don't recognize` | L0 → auto-executes → flags LUXGADGETS-PRO anomaly, reports without freezing |
| `Schedule a transfer of $500 to Landlord Properties LLC next week` | L1 → approval → scheduled → verified |
| `Analyze my spending for the last 30 days` | L0 → instant category breakdown, no approval needed |
| `Transfer $25000 to Zorblax` | L3 → **blocked** — unknown beneficiary + large absolute amount + >50% balance drives score past 75; full factor ledger explains the block |

---

## Architecture

### Stack

| Layer | Technology | Notes |
|:---|:---|:---|
| Frontend | Next.js 14 + TypeScript | App router; API rewrites proxy to backend — no CORS friction in dev |
| Backend | FastAPI 0.115 | Async, Pydantic v2 validation; one process serves API + sandbox biller portal |
| Database | SQLite (default) · PostgreSQL via `DATABASE_URL` | Zero-setup demo; same SQLAlchemy models, same migrations, both paths tested |
| Cache | Redis 7 | Wired for approval-timeout TTLs and idempotency key store; not required for local dev |
| Browser | Playwright 1.49 + simulated fallback | `EXECUTION_MODE=auto` uses real Chromium when installed |
| LLM | Groq · Anthropic · deterministic rules | Provider resolves by key presence; rule fallback keeps evals cost-free and reproducible |

### LLM Strategy

| Context | Provider | Model |
|:---|:---|:---|
| Dev / testing | Groq | `llama-3.3-70b-versatile` |
| Production | Anthropic | `claude-fable-5` |
| Offline / CI | None | Deterministic rule parser |

Every LLM response is schema-validated against the intent allowlist. Unknown intents and non-positive amounts are rejected at the boundary. Any validation failure falls back to the rule parser — the pipeline cannot be steered off-allowlist by a model output.

### Risk Engine

The LLM never classifies risk. Risk is a pure function of measurable facts — computed in [`risk.py`](./backend/app/risk.py) and completely testable:

| Factor | Score delta |
|:---|:---|
| Low-risk state-changing intent (cancel, schedule, investigate) | +25 |
| Money movement intent (pay, transfer) | +50 |
| Amount > 20% of total balance | +18 |
| Amount > 50% of total balance | +35 |
| Absolute amount ≥ $1 000 | +12 |
| Absolute amount ≥ $5 000 | +30 |
| Insufficient funds | +40 |
| Unknown beneficiary | +35 |
| Untrusted known beneficiary | +15 |
| High outbound velocity (>8 debits / 24 h) | +12 |

Every factor and its delta is stored on the workflow and rendered in the UI. An approver sees *why* a request scored as it did, not just a number. Thresholds are configurable via `RISK_LEVEL_BOUNDS` (default `20,45,75`).

### Execution — Saga Pattern

Each plan step that mutates state declares a compensation tool (e.g. `pay_bill` ↔ `reverse_payment`). On permanent failure mid-workflow, compensation tools run in reverse order. The workflow lands in `compensated` — never half-done.

Idempotency keys (`workflow_id:step_id`) are checked before every tool call. A client retry or double-click cannot create a second payment.

### Audit — Hash Chain

```
event hash = SHA-256( prev_hash | workflow_id | event_type | canonical_payload )
```

The genesis hash is `"0" × 64`. Every event — request received, intent parsed, plan generated, risk scored, approval decided, tool invoked, browser step executed, verification completed, workflow terminal — is appended to the chain.

The chain head is written to an external append-only anchor file at every terminal event. [`GET /api/audit/verify`](./backend/app/audit.py) walks the full chain AND cross-checks anchors. A full database replacement is detected (`anchored: false`), not just in-place row edits. Both attacks are covered by tests in [`tests/test_adversarial.py`](./backend/tests/).

---

## API Reference

```
POST /api/workflows                         Create and run a workflow
      body: { request, user_id }
      header: Idempotency-Key (optional)    De-duplicates identical requests from same user

GET  /api/workflows                         List all workflows
GET  /api/workflows/{id}                    Inspect a workflow
GET  /api/workflows/{id}/replay             Full event replay
GET  /api/workflows/{id}/stream             Server-Sent Events (live stage updates)

POST /api/approvals/{id}/decision           Approve or reject
      body: { approve: bool, decided_by, reason }
GET  /api/approvals/pending                 List pending approvals

GET  /api/audit                             Searchable event ledger
GET  /api/audit?workflow_id={id}            Filter to a single workflow
GET  /api/audit/verify                      Hash-chain + anchor integrity check

GET  /api/bank/snapshot                     Current account / balance state
POST /api/bank/reset                        Reset sandbox to seed state

POST /api/eval/run                          Run benchmark (n tasks)
GET  /api/eval/runs                         List benchmark run history

GET  /portal                                Sandbox biller portal (Playwright target)
```

---

## Project Layout

```
bankgpt/
├── docker-compose.yml
│
├── backend/
│   ├── app/
│   │   ├── main.py            routes, SSE stream, sandbox biller /portal
│   │   ├── orchestrator.py    intent → plan → risk → gate → execute → verify
│   │   ├── intent.py          LLM parse + deterministic rule fallback
│   │   ├── planner.py         typed step plans with compensation tools
│   │   ├── risk.py            deterministic factor-ledger scoring (L0–L3)
│   │   ├── executor.py        idempotency, retries, saga compensation, chaos hook
│   │   ├── verifier.py        post-condition checks against database
│   │   ├── audit.py           SHA-256 hash chain append + anchor + verify
│   │   ├── seed.py            demo bank: accounts, payees, 90 days of transactions
│   │   └── tools/
│   │       ├── bank_api.py    16 bank tools (read + mutating)
│   │       └── browser.py     Playwright automation + simulated rail fallback
│   │
│   ├── eval/
│   │   ├── tasks.py           30 templates × parameter grid = 100 tasks + gold labels
│   │   ├── runner.py          CLI harness, chaos injection, regression gate
│   │   └── baseline.json      pinned benchmark baseline
│   │
│   └── tests/
│       ├── test_pipeline.py   core workflow happy paths
│       ├── test_risk.py       factor-ledger unit tests
│       ├── test_audit.py      chain integrity + anchor attack tests
│       └── test_adversarial.py  prompt injection, off-allowlist, negative amounts
│
└── frontend/
    └── app/
        ├── console/           execution rail + live SSE stage updates + approval cards
        ├── audit/             hash-chain ledger viewer + integrity pill
        └── eval/              benchmark runner UI + run history
```

---

## What the Eval Harness Does

30 task templates × a parameter grid generate 100 tasks, each with gold labels for intent, risk level, and approval requirement. Each run:

1. Seeds the RNG to `42` and resets the sandbox bank to a clean state
2. Submits all 100 tasks sequentially through the full pipeline
3. Auto-approves gated tasks (simulating the human approver)
4. Injects transient failures into 8% of tasks via an executor hook
5. Measures success / intent / risk / gating / verification / recovery / latency
6. Persists results to `eval_runs` table and calls `check_regression` against `baseline.json`

The regression gate uses a 0.03 tolerance so small floating-point drift doesn't fail CI, but a real regression does.

---

## Design Decisions Worth Noting

**Deterministic risk instead of LLM-scored risk.** An LLM scoring its own actions is a regulatory and prompt-injection nightmare. Deterministic scoring means every decision is explainable, auditable, and testable — no model output can escalate or suppress a risk level.

**External audit anchors.** Hash-chaining a database proves nobody edited a row. Anchoring to an external append-only file proves nobody replaced the database. Both attacks have tests.

**Saga compensation over "undo" buttons.** Every mutating step declares its inverse upfront. On failure, the system runs compensations — not best-effort cleanup — so the user is never left with a partially-applied state and a shrug.

**Velocity as a risk factor.** A series of small approved transfers in rapid succession is a salami-slicing attack. Outbound velocity in the last 24 hours feeds directly into the risk score.

**Graceful degradation by default.** No API key → rule parser. No Chromium → simulated browser rail with identical audit events. No Postgres → SQLite. The demo cannot be killed by a missing dependency.

---

## Honest Limitations

These are the known gaps at the end of the 30-day build window — not surprises, just scope:

- **Sandbox only.** Real bank integrations (Plaid, open banking APIs) and real biller connections are the next milestone. The seeded bank and HTML biller portal give Playwright a real DOM without live money.
- **Single demo user, no auth.** Auth is a prerequisite for any real deployment, not demo signal.
- **In-app approval only.** Push and SMS notification stubs exist in the workflow status model; the actual notification delivery isn't wired.
- **Simulated browser rail.** The selector-retry scaffolding is in place, but hardening against real-world layout drift requires live biller targets to test against.
- **Risk thresholds are MVP defaults.** The `20 / 45 / 75` score bands in `RISK_LEVEL_BOUNDS` were set for demo coverage, not fitted against fraud data. They are documented as such and are configurable.

---

<div align="center">

<br/>

[![skillicons](https://skillicons.dev/icons?i=python,fastapi,nextjs,ts,postgres,redis,docker&perline=7)](https://skillicons.dev)

<br/>

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:24243e,50:302b63,100:0f0c29&height=140&section=footer&animation=fadeIn" width="100%"/>

</div>
