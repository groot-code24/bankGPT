"use client";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { getAudit, verifyAudit, listWorkflows } from "../../lib/api";

function short(h: string) {
  return h ? `${h.slice(0, 10)}…${h.slice(-6)}` : "—";
}

function EventRow({ e }: { e: any }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <tr onClick={() => setOpen(!open)} style={{ cursor: "pointer" }}>
        <td className="mono muted">{e.seq}</td>
        <td className="mono">{new Date(e.created_at).toLocaleTimeString()}</td>
        <td>
          <span
            className="badge"
            style={{ background: "var(--panel-3)", border: "1px solid var(--line-2)", color: "var(--text-2)" }}
          >
            {e.event_type}
          </span>
        </td>
        <td className="mono muted">{e.workflow_id ? e.workflow_id.slice(0, 8) : "—"}</td>
        <td className="hash">{short(e.hash)}</td>
        <td className="hash">{short(e.prev_hash)}</td>
      </tr>
      {open && (
        <tr>
          <td colSpan={6} style={{ background: "var(--ink-2)", padding: 0 }}>
            <pre className="payload" style={{ margin: "10px 14px", borderRadius: 8 }}>
              {JSON.stringify(e.payload, null, 2)}
            </pre>
          </td>
        </tr>
      )}
    </>
  );
}

function AuditInner() {
  const params = useSearchParams();
  const [wf, setWf]           = useState(params.get("wf") || "");
  const [type, setType]       = useState("");
  const [events, setEvents]   = useState<any[]>([]);
  const [chain, setChain]     = useState<any>(null);
  const [workflows, setWorkflows] = useState<any[]>([]);

  useEffect(() => {
    listWorkflows().then(setWorkflows).catch(() => {});
    verifyAudit().then(setChain).catch(() => {});
  }, []);

  useEffect(() => {
    getAudit(wf)
      .then((rows: any[]) => setEvents(type ? rows.filter((r) => r.event_type.includes(type)) : rows))
      .catch(() => {});
  }, [wf, type]);

  const types = Array.from(new Set(events.map((e) => e.event_type)));

  return (
    <div>
      {/* Page header */}
      <div className="page-header">
        <h1>Audit ledger</h1>
        {chain && (
          <span className={`chain-pill ${chain.valid ? "ok" : "bad"}`}>
            {chain.valid
              ? `✓ hash chain intact · ${chain.checked} events`
              : `✗ chain broken at seq ${chain.broken_at}`}
          </span>
        )}
        <button className="ghost" style={{ marginLeft: "auto" }} onClick={() => verifyAudit().then(setChain)}>
          Re-verify chain
        </button>
      </div>

      {/* Filters */}
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="filter-bar">
          <label>Workflow</label>
          <select
            className="select-styled"
            value={wf}
            onChange={(e) => setWf(e.target.value)}
          >
            <option value="">All workflows</option>
            {workflows.map((w) => (
              <option key={w.id} value={w.id}>
                {w.id.slice(0, 8)} · {w.request?.slice(0, 48)}
              </option>
            ))}
          </select>

          <label>Event type</label>
          <select
            className="select-styled"
            value={type}
            onChange={(e) => setType(e.target.value)}
          >
            <option value="">All types</option>
            {types.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>

          <span className="filter-count">{events.length} events · click row for payload</span>
        </div>
      </div>

      {/* Events table */}
      <div className="card" style={{ padding: 0, overflow: "hidden" }}>
        <table className="data">
          <thead>
            <tr>
              <th>seq</th>
              <th>time</th>
              <th>event</th>
              <th>workflow</th>
              <th>hash</th>
              <th>prev hash</th>
            </tr>
          </thead>
          <tbody>
            {events.map((e) => <EventRow key={e.seq} e={e} />)}
            {events.length === 0 && (
              <tr>
                <td colSpan={6}>
                  <div className="empty-state">
                    <div className="empty-icon">📋</div>
                    <strong>No audit events yet</strong>
                    Run a workflow from the console to see events here.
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

export default function AuditPage() {
  return (
    <Suspense>
      <AuditInner />
    </Suspense>
  );
}
