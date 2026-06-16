# BankGPT — Setup & Run Guide

A step-by-step walkthrough to install every dependency and run the project. Two paths are given: **Path A (Local)** is fastest and needs no Docker; **Path B (Docker)** runs the full stack (Postgres + Redis + backend + frontend) with one command. Pick one.

---

## 0. Prerequisites

Install these once. Versions listed are minimums that are known to work.

| Tool | Version | Check | Install |
|---|---|---|---|
| Python | 3.11+ (3.12 ideal) | `python3 --version` | https://www.python.org/downloads |
| Node.js | 18+ (20 ideal) | `node --version` | https://nodejs.org |
| npm | 9+ | `npm --version` | ships with Node |
| Docker + Compose | (Path B only) | `docker --version` && `docker compose version` | https://docs.docker.com/get-docker |

Unzip the project first, then `cd` into it:

```bash
unzip bankgpt.zip
cd bankgpt
```

You should see `backend/`, `frontend/`, `docker-compose.yml`, and `README.md`.

---

## Path A — Local (recommended, no Docker)

Uses SQLite (zero database setup). The backend seeds a demo bank automatically on first start.

### A1. Start the backend

Open a terminal in the project root.

```bash
cd backend

# create an isolated environment (recommended)
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# install Python dependencies
pip install -r requirements.txt

# start the API (this seeds the demo bank on startup)
uvicorn app.main:app --port 8000
```

Leave this running. You should see `Application startup complete` and `Uvicorn running on http://127.0.0.1:8000`.

**Verify it's up** (in a second terminal):

```bash
curl http://localhost:8000/api/health
# -> {"ok":true,"execution_mode":"auto"}
```

### A2. Start the frontend

Open a **second** terminal in the project root.

```bash
cd frontend

# install Node dependencies
npm install

# start the dev server
npm run dev
```

Open **http://localhost:3000** in your browser.

That's it. The console is live — type a prompt or click a suggestion chip.

---

## Path B — Docker (full stack: Postgres + Redis)

One command brings up everything. Requires Docker Desktop (or Docker Engine + Compose) running.

From the project root:

```bash
docker compose up --build
```

Wait for all four services to report healthy/started, then open:

- Frontend → **http://localhost:3000**
- Backend API → **http://localhost:8000**

To stop: `Ctrl+C`, then `docker compose down` (add `-v` to also wipe the Postgres volume).

---

## 3. Optional enhancements

Both are optional — the project runs fully without them.

### LLM intent parsing (Groq for testing, Claude Fable 5 for production)

Without any key, a deterministic rule-based parser handles intents (and keeps evals reproducible). Two providers are supported:

| Use | Env var | Model |
|---|---|---|
| Dev / testing (free) | `GROQ_API_KEY` (https://console.groq.com) | `llama-3.3-70b-versatile` |
| Production | `ANTHROPIC_API_KEY` (https://console.anthropic.com) | `claude-fable-5` |

`LLM_PROVIDER=auto` (the default) picks Groq if its key is set, else Anthropic, else rules. Force a provider with `LLM_PROVIDER=groq`, `anthropic`, or `rules`. Any LLM failure or invalid output falls back to the rule parser automatically.

**Local (Path A):**
```bash
# in the backend terminal, before starting uvicorn
export GROQ_API_KEY=gsk_...              # Windows: set GROQ_API_KEY=gsk_...
# production box instead:
export ANTHROPIC_API_KEY=sk-ant-...
```
Or copy `backend/.env.example` to `backend/.env` and fill in the key(s):
```bash
cd backend
cp .env.example .env
```

**Docker (Path B):**
```bash
export GROQ_API_KEY=gsk_...              # or ANTHROPIC_API_KEY for production
docker compose up --build               # compose passes both through automatically
```

**Verify which provider is active:**
```bash
curl http://localhost:8000/api/health
# -> {"ok":true, ..., "llm_provider":"groq", "llm_model":"llama-3.3-70b-versatile"}
```

### Real browser automation (Playwright + Chromium)

Without Chromium, a simulated browser rail runs with identical audit semantics. To enable the **real** rail against the sandbox biller portal:

```bash
cd backend
source .venv/bin/activate                # if using a venv
playwright install chromium
```

Restart the backend. It auto-detects Chromium (`EXECUTION_MODE=auto`) and switches to the real rail. (In Docker this is already attempted during image build.)

---

## 4. Run the evaluation benchmark

With the backend dependencies installed (Path A's `.venv` active, or inside the backend container):

```bash
cd backend
python3 eval/runner.py 100
```

Runs 100 seeded tasks with 8% chaos injection and prints metrics. It exits non-zero if any core metric regresses >0.03 below `eval/baseline.json` — drop this straight into CI.

You can also trigger a run from the UI: open **http://localhost:3000/evals** and click **Run benchmark**.

---

## 5. Run the tests

```bash
cd backend
pip install pytest                       # if not already installed
python3 -m pytest tests/ -q
# -> 11 passed
```

---

## 6. Try the demo

Open **http://localhost:3000** and type any of these (or click the suggestion chips):

| Prompt | Expected |
|---|---|
| `Pay my electricity bill` | Risk L2 → approval card → approve → paid + verified, confirmation ID |
| `Cancel my Netflix subscription` | Risk L1 → approve → cancelled + verified |
| `There's a suspicious transaction of $487.23 I don't recognize` | Risk L0 → auto-runs → flags the anomaly |
| `Schedule a transfer of $500 to Landlord Properties LLC next week` | Risk L1 → approve → scheduled |
| `Analyze my spending for the last 30 days` | Risk L0 → instant breakdown |
| `Transfer $25000 to Zorblax` | Risk L3 → **blocked**, with the factor ledger explaining why |

Other pages:
- **/audit** — the hash-chained audit ledger with a live chain-integrity pill
- **/evals** — run and review benchmark results

To reset the demo bank to its seeded state at any time:
```bash
curl -X POST http://localhost:8000/api/bank/reset
```

---

## 7. Troubleshooting

| Symptom | Fix |
|---|---|
| `uvicorn: command not found` | Activate the venv (`source .venv/bin/activate`) or `pip install -r requirements.txt` again |
| Frontend loads but API calls fail | Make sure the backend is running on port 8000; the frontend proxies `/api/*` to it |
| Port 8000 or 3000 already in use | Stop the other process, or change the port (`uvicorn ... --port 8001`; for the frontend set `BACKEND_URL` and run `npm run dev -- -p 3001`) |
| `npm install` is slow/stuck | Use the included `package-lock.json` and a stable network; retry |
| Playwright errors on startup | It falls back to the simulated rail automatically; to use the real rail run `playwright install chromium` |
| Docker: backend can't reach Postgres | Wait for the `postgres` healthcheck; `docker compose up` already orders this, just give it a few seconds |
| `Run benchmark` shows ECONNRESET / socket hang up | Fixed in v2 — the benchmark now runs in the background and the page polls for the result, so the request returns instantly. If you still see it, your backend isn't running on port 8000: start it first (`uvicorn app.main:app --port 8000`). |
| Want a clean slate | Local: delete `backend/bankgpt.db` and restart. Docker: `docker compose down -v` |

---

## Quick reference

```bash
# Local
cd backend && pip install -r requirements.txt && uvicorn app.main:app --port 8000
cd frontend && npm install && npm run dev
# open http://localhost:3000

# Docker
docker compose up --build

# Benchmark / tests
cd backend && python3 eval/runner.py 100
cd backend && python3 -m pytest tests/ -q
```
