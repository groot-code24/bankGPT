const BASE = "";

export async function api<T = any>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${BASE}/api${path}`, {
    headers: { "Content-Type": "application/json" },
    cache: "no-store",
    ...init,
  });
  if (!r.ok) throw new Error((await r.json().catch(() => ({})))?.detail || r.statusText);
  return r.json();
}

export const createWorkflow = (request: string, idempotencyKey?: string) =>
  api("/workflows", {
    method: "POST",
    body: JSON.stringify({ request }),
    headers: { "Content-Type": "application/json", ...(idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {}) },
  });

export function streamWorkflow(id: string, onUpdate: (wf: any) => void, onSettled: () => void): () => void {
  const es = new EventSource(`/api/workflows/${id}/stream`);
  es.onmessage = (e) => {
    try { onUpdate(JSON.parse(e.data)); } catch {}
  };
  es.addEventListener("settled", () => { onSettled(); es.close(); });
  es.addEventListener("timeout", () => { es.close(); });
  es.addEventListener("error", () => { es.close(); });
  es.onerror = () => { es.close(); onSettled(); };
  return () => es.close();
}
export const getWorkflow = (id: string) => api(`/workflows/${id}`);
export const listWorkflows = () => api("/workflows");
export const decide = (approvalId: string, approve: boolean, reason = "") =>
  api(`/approvals/${approvalId}/decision`, { method: "POST", body: JSON.stringify({ approve, decided_by: "demo-user", reason }) });
export const getAudit = (workflowId = "") => api(`/audit${workflowId ? `?workflow_id=${workflowId}` : ""}`);
export const verifyAudit = () => api("/audit/verify");
export const bankSnapshot = () => api("/bank/snapshot");
export const runEval = (task_count = 100) => api("/eval/run", { method: "POST", body: JSON.stringify({ seed: 42, task_count, chaos_rate: 0.08 }) });
export const evalRuns = () => api("/eval/runs");
export const replay = (id: string) => api(`/workflows/${id}/replay`);
