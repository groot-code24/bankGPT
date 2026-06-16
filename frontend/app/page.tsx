"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { bankSnapshot, createWorkflow, decide, streamWorkflow } from "../lib/api";

const SUGGESTIONS = [
  "Pay my electricity bill",
  "Cancel my Netflix subscription",
  "There's a suspicious transaction of $487.23 I don't recognize",
  "Schedule a transfer of $500 to Landlord Properties LLC next week",
  "Analyze my spending for the last 30 days",
  "Transfer $25000 to Zorblax",
];

const STAGES = [
  { key: "intent",   label: "INTENT"   },
  { key: "plan",     label: "PLAN"     },
  { key: "risk",     label: "RISK"     },
  { key: "approval", label: "APPROVAL" },
  { key: "execute",  label: "EXECUTE"  },
  { key: "verify",   label: "VERIFY"   },
];

const RISK_LABELS = ["L0 · READ-ONLY", "L1 · LOW RISK", "L2 · MONEY MOVEMENT", "L3 · BLOCKED"];

function stageState(wf: any, key: string): string {
  if (!wf) return "";
  const s = wf.status;
  const failed = ["failed", "compensated", "verification_failed"].includes(s);
  switch (key) {
    case "intent":   return wf.intent ? "done" : "active";
    case "plan":     return wf.plan?.steps ? "done" : wf.intent ? "active" : "";
    case "risk":     return wf.risk?.factors !== undefined && s !== "received" && s !== "planned" ? "done" : "";
    case "approval":
      if (wf.risk?.level === 0) return "done";
      if (s === "blocked") return "failed";
      if (s === "awaiting_approval") return "active";
      if (s === "rejected") return "failed";
      return wf.approval?.status === "approved" ? "done" : "";
    case "execute":
      if (s === "executing") return "active";
      if (failed && s !== "verification_failed") return "failed";
      return ["verifying", "completed", "verification_failed"].includes(s) ? "done" : "";
    case "verify":
      if (s === "verifying") return "active";
      if (s === "completed") return "done";
      if (s === "verification_failed") return "failed";
      return "";
  }
  return "";
}

function terminalSummary(wf: any): { ok: boolean; text: string } | null {
  if (!wf) return null;
  const out = wf.plan?.steps?.length ? wf.result?.[wf.plan.steps[wf.plan.steps.length - 1].id] : null;
  switch (wf.status) {
    case "completed": {
      let line = "Workflow completed and verified.";
      if (out?.confirmation)    line = `Payment confirmed · ${out.confirmation} · $${out.amount?.toFixed(2)}${out.rail ? ` · via ${out.rail}` : ""}`;
      if (out?.schedule_id)     line = `Transfer scheduled · $${out.amount?.toFixed(2)} to ${out.beneficiary} on ${new Date(out.execute_at).toLocaleDateString()}`;
      if (out?.annual_savings !== undefined) line = `${out.merchant} cancelled · saves $${out.annual_savings}/yr`;
      if (out?.dispute_case)    line = `${out.flagged?.length} transaction(s) flagged · dispute ${out.dispute_case}`;
      if (out?.total_spend !== undefined) line = `Spend last ${out.period_days}d: $${out.total_spend} across ${out.transaction_count} transactions · top: ${out.top_category}`;
      if (out?.matches)         line = `${out.count} matching transaction(s) found`;
      return { ok: true, text: line };
    }
    case "blocked":             return { ok: false, text: "Blocked by risk engine — requires manual review. No execution occurred." };
    case "rejected":            return { ok: false, text: "Rejected by approver. No execution occurred." };
    case "failed":              return { ok: false, text: `Execution failed: ${wf.error}` };
    case "compensated":         return { ok: false, text: `Execution failed and was rolled back: ${wf.error}` };
    case "verification_failed": return { ok: false, text: "Executed, but post-conditions failed verification. Flagged for review." };
  }
  return null;
}

function SidebarCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="card">
      <h3>{title}</h3>
      <div className="ledger">{children}</div>
    </div>
  );
}

export default function Console() {
  const [input, setInput]     = useState("");
  const [wf, setWf]           = useState<any>(null);
  const [busy, setBusy]       = useState(false);
  const [snapshot, setSnapshot] = useState<any>(null);
  const pollRef = useRef<any>(null);

  const refreshSnapshot = useCallback(() => bankSnapshot().then(setSnapshot).catch(() => {}), []);
  useEffect(() => { refreshSnapshot(); }, [refreshSnapshot]);
  useEffect(() => () => { if (pollRef.current) pollRef.current(); }, []);

  async function submit(text: string) {
    if (!text.trim() || busy) return;
    setBusy(true);
    setWf(null);
    if (pollRef.current) { pollRef.current(); pollRef.current = null; }
    const key = crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
    try {
      const created = await createWorkflow(text.trim(), key);
      setWf(created);
      refreshSnapshot();
      if (["executing", "verifying", "received", "planned"].includes(created.status)) {
        pollRef.current = streamWorkflow(
          created.id,
          (fresh) => setWf(fresh),
          () => { refreshSnapshot(); pollRef.current = null; },
        );
      }
    } catch (e: any) {
      setWf({ status: "failed", error: e.message, intent: "", plan: {}, risk: { factors: [] } });
    } finally { setBusy(false); }
  }

  async function onDecision(approve: boolean) {
    if (!wf?.approval) return;
    setBusy(true);
    try {
      const updated = await decide(wf.approval.id, approve, approve ? "" : "Declined in console");
      setWf(updated);
      refreshSnapshot();
      if (["executing", "verifying"].includes(updated.status)) {
        if (pollRef.current) pollRef.current();
        pollRef.current = streamWorkflow(updated.id, (fresh) => setWf(fresh), () => { refreshSnapshot(); pollRef.current = null; });
      }
    } finally { setBusy(false); }
  }

  const summary = terminalSummary(wf);

  return (
    <main className="grid">
      {/* ── Main column ── */}
      <section>
        {/* Prompt card */}
        <div className="card">
          <h3>Instruction</h3>
          <div className="prompt-row">
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && submit(input)}
              placeholder='e.g. "Pay my electricity bill" or "Analyze my spending"'
              aria-label="Financial instruction"
            />
            <button className="primary" disabled={busy} onClick={() => submit(input)}>
              {busy ? <><span className="spinner" />Working…</> : "Run"}
            </button>
          </div>
          <div className="chips">
            {SUGGESTIONS.map((s) => (
              <button key={s} onClick={() => { setInput(s); submit(s); }}>{s}</button>
            ))}
          </div>
        </div>

        {/* Pipeline card */}
        {wf ? (
          <div className="card">
            <h3>
              Execution pipeline
              <span className="mono" style={{ fontSize: 11, color: "var(--muted)", letterSpacing: "0.04em" }}>
                {wf.id?.slice(0, 8)}
              </span>
            </h3>

            <div className="rail">
              {STAGES.map((st) => {
                const state = stageState(wf, st.key);
                return (
                  <div key={st.key} className={`stage ${state}`}>
                    <div className="node" />
                    <div style={{ flex: 1 }}>
                      <div className="label">
                        {st.label}
                        {state === "active" && <span className="spinner" style={{ marginLeft: 4 }} />}
                      </div>
                      <div className="detail">
                        {st.key === "intent" && wf.intent && (
                          <>Detected <b className="mono">{wf.intent}</b>
                          {Object.keys(wf.params || {}).length > 0 && <> · {JSON.stringify(wf.params)}</>}</>
                        )}
                        {st.key === "plan" && wf.plan?.steps && wf.plan.steps.map((s: any) => (
                          <div key={s.id} className="mono">{s.id} → {s.tool}{s.compensation ? ` (rollback: ${s.compensation})` : ""}</div>
                        ))}
                        {st.key === "risk" && wf.risk?.factors?.length > 0 && (
                          <>
                            <span className={`badge lv${wf.risk.level}`}>{RISK_LABELS[wf.risk.level]} · score {wf.risk.score}</span>
                            <div className="ledger" style={{ marginTop: 8, maxWidth: 480 }}>
                              {wf.risk.factors.map((f: any, i: number) => (
                                <div className="row" key={i}>
                                  <span>{f.factor}{f.beneficiary ? ` (${f.beneficiary})` : ""}{f.amount ? ` ($${f.amount})` : ""}</span>
                                  <b className={f.delta > 0 ? "pos" : ""}>{f.delta > 0 ? `+${f.delta}` : "±0"}</b>
                                </div>
                              ))}
                            </div>
                          </>
                        )}
                        {st.key === "approval" && wf.status === "blocked" && "Hard-blocked at Level 3 — escalated to manual review."}
                        {st.key === "approval" && wf.approval && wf.status !== "blocked" && `${wf.approval.summary} — ${wf.approval.status}`}
                        {st.key === "approval" && wf.risk?.level === 0 && "Read-only action — no approval required."}
                        {st.key === "execute" && wf.plan?.steps &&
                          ["executing","verifying","completed","verification_failed","failed","compensated"].includes(wf.status) &&
                          wf.plan.steps.map((s: any) => {
                            const out = wf.result?.[s.id];
                            return (
                              <div key={s.id} className="mono">
                                {out ? "✓" : wf.status === "executing" ? "…" : "✗"} {s.tool}
                                {out?.confirmation ? ` → ${out.confirmation}` : ""}
                              </div>
                            );
                          })
                        }
                        {st.key === "verify" && wf.verification?.checks &&
                          wf.verification.checks.map((c: any, i: number) => (
                            <div key={i} className="mono">{c.passed ? "✓" : "✗"} {c.check}{c.detail ? ` · ${c.detail}` : ""}</div>
                          ))
                        }
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Approval gate */}
            {wf.status === "awaiting_approval" && wf.approval && (
              <div className="card approval-card" style={{ marginTop: 16 }}>
                <h3 style={{ color: "var(--amber)" }}>
                  Approval required
                  <span className={`badge lv${wf.approval.level}`} style={{ marginLeft: 2 }}>
                    Level {wf.approval.level}
                  </span>
                </h3>
                <div style={{ fontSize: 14, color: "var(--text-2)", lineHeight: 1.6 }}>{wf.approval.summary}</div>
                <div className="approval-actions">
                  <button className="approve" disabled={busy} onClick={() => onDecision(true)}>
                    {busy ? <><span className="spinner" />Processing…</> : "Approve & execute"}
                  </button>
                  <button className="reject" disabled={busy} onClick={() => onDecision(false)}>Reject</button>
                </div>
              </div>
            )}

            {summary && <div className={`result-banner ${summary.ok ? "ok" : "bad"}`}>{summary.text}</div>}

            {wf.id && (
              <a className="audit-link" href={`/audit?wf=${wf.id}`}>
                View immutable audit trail →
              </a>
            )}
          </div>
        ) : !busy && (
          <div className="card" style={{ marginTop: 16 }}>
            <div className="empty-state">
              <div className="empty-icon">⚡</div>
              <strong>Ready to run</strong>
              Type an instruction above or choose a suggestion to start an autonomous workflow.
              The pipeline will appear here with live status updates.
            </div>
          </div>
        )}
      </section>

      {/* ── Sidebar ── */}
      <aside>
        <SidebarCard title="Accounts">
          {snapshot?.accounts?.map((a: any) => (
            <div className="row" key={a.id}>
              <span>{a.name}</span>
              <b>${a.balance.toLocaleString(undefined, { minimumFractionDigits: 2 })}</b>
            </div>
          ))}
          {!snapshot?.accounts?.length && <div className="row" style={{ justifyContent: "center" }}><span>Loading…</span></div>}
        </SidebarCard>

        <SidebarCard title="Bills">
          {snapshot?.bills?.map((b: any, i: number) => (
            <div className="row" key={i}>
              <span>{b.biller}</span>
              <b style={{ color: b.status === "paid" ? "var(--teal)" : undefined }}>
                {b.status === "paid" ? "PAID" : `$${b.amount}`}
              </b>
            </div>
          ))}
        </SidebarCard>

        <SidebarCard title="Subscriptions">
          {snapshot?.subscriptions?.map((s: any, i: number) => (
            <div className="row" key={i}>
              <span>{s.merchant}</span>
              <b style={{ color: s.status === "cancelled" ? "var(--red)" : undefined }}>
                {s.status === "cancelled" ? "CANCELLED" : `$${s.amount}/mo`}
              </b>
            </div>
          ))}
        </SidebarCard>

        <SidebarCard title="Saved payees">
          {snapshot?.beneficiaries?.map((b: any, i: number) => (
            <div className="row" key={i}>
              <span>{b.name}</span>
              <b className="mono" style={{ fontSize: 10.5, color: b.trusted ? "var(--teal)" : "var(--amber)" }}>
                {b.trusted ? "TRUSTED" : "UNVERIFIED"}
              </b>
            </div>
          ))}
        </SidebarCard>
      </aside>
    </main>
  );
}
