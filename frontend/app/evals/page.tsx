"use client";
import { useEffect, useRef, useState } from "react";
import { evalRuns, runEval } from "../../lib/api";

const METRIC_DEFS: [string, string][] = [
  ["task_success_rate",          "Task success"],
  ["intent_accuracy",            "Intent accuracy"],
  ["risk_classification_accuracy","Risk classification"],
  ["approval_gating_accuracy",   "Approval gating"],
  ["verification_pass_rate",     "Verification pass"],
  ["failure_recovery_rate",      "Failure recovery"],
];

function pct(v: number | undefined) {
  return v === undefined || v === null ? "—" : `${(v * 100).toFixed(1)}%`;
}

function GateStatus({ reg, m }: { reg: any; m: any }) {
  if (!reg) return null;
  const isRegressed = reg.status === "regressed";
  const ok = !isRegressed;
  return (
    <div className={`result-banner ${ok ? "ok" : "bad"}`} style={{ marginBottom: 20 }}>
      {reg.status === "baseline_created" && "BASELINE CREATED — this run is now the regression reference"}
      {reg.status === "passed"     && "REGRESSION GATE PASSED — all metrics within 0.03 of baseline"}
      {reg.status === "regressed"  &&
        `REGRESSION GATE FAILED — ${(reg.regressions || []).map((v: any) => `${v.metric}: ${pct(v.current)} vs baseline ${pct(v.baseline)}`).join(" · ")}`}
      {m.chaos_injected_count !== undefined
        && ` · ${m.chaos_injected_count} chaos failures injected, recovery ${pct(m.failure_recovery_rate)}`}
    </div>
  );
}

export default function EvalsPage() {
  const [runs, setRuns]       = useState<any[]>([]);
  const [running, setRunning] = useState(false);
  const [latest, setLatest]   = useState<any>(null);
  const [error, setError]     = useState("");
  const pollRef = useRef<any>(null);

  const refresh = () =>
    evalRuns()
      .then((rs) => { setRuns(rs); if (rs[0]) setLatest(rs[0]); return rs; })
      .catch(() => []);

  useEffect(() => {
    refresh();
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, []);

  const launch = async () => {
    setRunning(true);
    setError("");
    try {
      const out   = await runEval(100);
      const runId = out.run_id;
      await refresh();
      if (pollRef.current) clearInterval(pollRef.current);
      pollRef.current = setInterval(async () => {
        const rs   = await refresh();
        const mine = rs.find((r: any) => r.id === runId) || rs[0];
        if (mine && mine.status !== "running") {
          clearInterval(pollRef.current);
          pollRef.current = null;
          setRunning(false);
          if (mine.status === "failed") setError(mine.error || "Eval run failed");
        }
      }, 1500);
    } catch (e: any) {
      setError(e.message || "Eval run failed");
      setRunning(false);
    }
  };

  const m   = latest?.metrics || {};
  const reg = latest?.regression;

  return (
    <div>
      {/* Page header */}
      <div className="page-header">
        <h1>Evaluations</h1>
        <span className="meta">100 tasks · seed 42 · 8% chaos · regression-gated</span>
        <button
          className="primary"
          style={{ marginLeft: "auto", padding: "0 26px", minHeight: 40, fontSize: 13.5 }}
          onClick={launch}
          disabled={running}
        >
          {running ? <><span className="spinner" />Running 100 tasks…</> : "Run benchmark"}
        </button>
      </div>

      {error && (
        <div className="result-banner bad" style={{ marginBottom: 20 }}>{error}</div>
      )}

      {latest && (
        <>
          {/* Metric cards */}
          <div className="metric-grid" style={{ marginBottom: 16 }}>
            {METRIC_DEFS.map(([key, label]) => {
              const v   = m[key];
              const cls = v >= 0.95 ? "good" : v >= 0.8 ? "warn" : "";
              return (
                <div className={`metric ${cls}`} key={key}>
                  <div className="v">{pct(v)}</div>
                  <div className="k">{label}</div>
                </div>
              );
            })}
            <div className="metric">
              <div className="v">{m.p50_latency_ms ? `${m.p50_latency_ms.toFixed(0)}ms` : "—"}</div>
              <div className="k">Latency p50</div>
            </div>
            <div className="metric">
              <div className="v">{m.p95_latency_ms ? `${m.p95_latency_ms.toFixed(0)}ms` : "—"}</div>
              <div className="k">Latency p95</div>
            </div>
          </div>

          <GateStatus reg={reg} m={m} />
        </>
      )}

      {/* Run history table */}
      <div className="card" style={{ padding: 0, overflow: "hidden" }}>
        <table className="data">
          <thead>
            <tr>
              <th>run</th>
              <th>time</th>
              <th>tasks</th>
              <th>success</th>
              <th>risk acc</th>
              <th>recovery</th>
              <th>p95</th>
              <th>gate</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.id} onClick={() => setLatest(r)} style={{ cursor: "pointer" }}>
                <td className="mono muted">{r.id.slice(0, 8)}</td>
                <td className="mono">{new Date(r.created_at).toLocaleString()}</td>
                <td className="mono">{r.task_count}</td>
                <td className="mono">{pct(r.metrics?.task_success_rate)}</td>
                <td className="mono">{pct(r.metrics?.risk_classification_accuracy)}</td>
                <td className="mono">{pct(r.metrics?.failure_recovery_rate)}</td>
                <td className="mono">{r.metrics?.p95_latency_ms ? `${r.metrics.p95_latency_ms.toFixed(0)}ms` : "—"}</td>
                <td>
                  {r.status === "running"
                    ? <span style={{ color: "var(--amber)", fontFamily: "var(--mono)", fontSize: 12 }}>running…</span>
                    : r.status === "failed"
                    ? <span style={{ color: "var(--red)",   fontFamily: "var(--mono)", fontSize: 12 }}>error</span>
                    : r.regression?.status === "regressed"
                    ? <span style={{ color: "var(--red)",   fontFamily: "var(--mono)", fontSize: 12 }}>✗ fail</span>
                    : <span style={{ color: "var(--teal)",  fontFamily: "var(--mono)", fontSize: 12 }}>✓ pass</span>
                  }
                </td>
              </tr>
            ))}
            {runs.length === 0 && (
              <tr>
                <td colSpan={8}>
                  <div className="empty-state">
                    <div className="empty-icon">📊</div>
                    <strong>No benchmark runs yet</strong>
                    Click "Run benchmark" to execute 100 tasks and measure performance.
                  </div>
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
