import React, { useCallback, useEffect, useState } from "react";
import { describeDetail, isJsonDetail, rawDetail } from "./auditText";
import {
  auditLog,
  createCase,
  decide,
  decideApproval,
  getCase,
  listCases,
  modelCard,
  pendingApprovals,
  prePaymentCheck,
} from "./api";
import GraphView from "./components/GraphView";
import NodePanel from "./components/NodePanel";
import Worklist from "./components/Worklist";

function formatINR(value) {
  const num = Math.round(Number(value) || 0);
  if (!Number.isFinite(num)) return "₹—";
  if (Math.abs(num) >= 1e11) return `₹${(num / 1e7).toLocaleString("en-IN")} crore`;
  return `₹${num.toLocaleString("en-IN")}`;
}

function formatTime(ts) {
  if (!ts) return "—";
  return String(ts).replace("T", " ").slice(0, 16);
}

export function CasesPage({ onOpenCase, user }) {
  const [cases, setCases] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showForm, setShowForm] = useState(false);
  const [creating, setCreating] = useState(false);
  const [form, setForm] = useState({
    victim_account_id: "ACC-1001",
    victim_name: "Priya Raghavan",
    first_receiver_id: "ACC-2001",
    reported_amount: "185000",
    incident_at: "2026-12-08T10:12",
    narrative: "",
  });

  const load = useCallback(() => {
    setLoading(true);
    listCases()
      .then((rows) => {
        setCases(rows || []);
        setError("");
      })
      .catch((err) => setError(err.message || "Could not load cases"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function handleCreate(e) {
    e.preventDefault();
    setCreating(true);
    setError("");
    try {
      const created = await createCase({
        victim_account_id: form.victim_account_id.trim(),
        victim_name: form.victim_name.trim(),
        first_receiver_id: form.first_receiver_id.trim(),
        reported_amount: Number(form.reported_amount),
        incident_at: form.incident_at,
        narrative: form.narrative.trim(),
      });
      onOpenCase(created.id);
    } catch (err) {
      setError(err.message || "Could not create case");
    } finally {
      setCreating(false);
    }
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-[#e6edf7]">Reported Scam Cases</h1>
          <p className="text-xs text-[#8ba0bd]">
            Select an investigation to trace outbound hops and review proportional actions.
          </p>
        </div>
        {user?.role !== "viewer" && (
          <button
            type="button"
            className="btn-primary"
            onClick={() => setShowForm((v) => !v)}
          >
            {showForm ? "Close form" : "New case"}
          </button>
        )}
      </div>

      {error && (
        <div className="rounded-lg border border-[#ef4444]/40 bg-[#ef4444]/10 px-4 py-2.5 text-xs text-[#fca5a5]">
          {error}
        </div>
      )}

      {showForm && (
        <form onSubmit={handleCreate} className="card space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-[#e6edf7]">Open a New Scam Trace</h2>
            <span className="text-xs text-[#8ba0bd]">
              Seeded IDs: ACC-1001, ACC-2001, ACC-2002, ACC-3001, ACC-5001
            </span>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="label">Victim account ID</label>
              <input
                className="input"
                value={form.victim_account_id}
                onChange={(e) => setForm({ ...form, victim_account_id: e.target.value })}
                required
              />
            </div>
            <div>
              <label className="label">Victim name</label>
              <input
                className="input"
                value={form.victim_name}
                onChange={(e) => setForm({ ...form, victim_name: e.target.value })}
                required
              />
            </div>
            <div>
              <label className="label">First receiver account ID</label>
              <input
                className="input"
                value={form.first_receiver_id}
                onChange={(e) => setForm({ ...form, first_receiver_id: e.target.value })}
                required
              />
            </div>
            <div>
              <label className="label">Reported amount (₹)</label>
              <input
                type="number"
                min="1"
                step="any"
                className="input"
                value={form.reported_amount}
                onChange={(e) => setForm({ ...form, reported_amount: e.target.value })}
                required
              />
            </div>
            <div>
              <label className="label">Incident time (UTC)</label>
              <input
                type="datetime-local"
                className="input"
                value={form.incident_at}
                onChange={(e) => setForm({ ...form, incident_at: e.target.value })}
                required
              />
            </div>
            <div>
              <label className="label">Narrative</label>
              <input
                className="input"
                placeholder="Brief summary of customer report"
                value={form.narrative}
                onChange={(e) => setForm({ ...form, narrative: e.target.value })}
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" className="btn-ghost" onClick={() => setShowForm(false)}>
              Cancel
            </button>
            <button type="submit" className="btn-primary" disabled={creating}>
              {creating ? "Tracing…" : "Create & trace"}
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <div className="text-sm text-[#8ba0bd]">Loading cases…</div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {cases.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => onOpenCase(c.id)}
              className="card text-left transition-colors hover:border-[#38bdf8]/60"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-sm font-semibold text-[#38bdf8]">
                  {c.reference}
                </span>
                <span className="chip uppercase">{c.status}</span>
              </div>
              <div className="mt-2 flex items-baseline justify-between gap-2">
                <span className="min-w-0 break-words text-base font-semibold text-[#e6edf7]">
                  {c.victim_name}
                </span>
                <span className="min-w-0 break-words text-right text-base font-bold tabular-nums text-[#e6edf7]">
                  {formatINR(c.reported_amount)}
                </span>
              </div>
              <div className="mt-3 flex items-center justify-between text-xs text-[#8ba0bd]">
                <span>Incident: {formatTime(c.incident_at)}</span>
                <span className="text-[#e6edf7]">
                  {c.open_decisions} open {c.open_decisions === 1 ? "decision" : "decisions"}
                </span>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export function CasePage({ caseId, user, onBack }) {
  const [detail, setDetail] = useState(null);
  const [audit, setAudit] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const loadCase = useCallback(async () => {
    try {
      const [caseData, auditRows] = await Promise.all([
        getCase(caseId),
        auditLog({ case_id: caseId, limit: 50 }).catch(() => []),
      ]);
      setDetail(caseData);
      setAudit(auditRows || []);
      setSelectedId((prev) => {
        if (prev && caseData.nodes?.some((n) => n.account_id === prev)) return prev;
        const ranked = [...(caseData.nodes || [])].sort(
          (a, b) => (Number(a.priority) || 999) - (Number(b.priority) || 999)
        );
        return ranked[0]?.account_id || null;
      });
      setError("");
    } catch (err) {
      setError(err.message || "Could not load case");
    } finally {
      setLoading(false);
    }
  }, [caseId]);

  useEffect(() => {
    setLoading(true);
    loadCase();
  }, [loadCase]);

  async function handleDecide(payload) {
    setBusy(true);
    setError("");
    try {
      await decide(caseId, payload);
      await loadCase();
    } catch (err) {
      setError(err.message || "Could not record decision");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return <div className="text-sm text-[#8ba0bd]">Tracing money trail…</div>;
  }

  if (!detail) {
    return (
      <div className="space-y-3">
        <button type="button" className="btn-ghost" onClick={onBack}>
          ← Back to cases
        </button>
        <div className="card text-sm text-[#fca5a5]">{error || "Case not found."}</div>
      </div>
    );
  }

  const c = detail.case || detail;
  const totals = detail.totals || {};
  const nodes = detail.nodes || [];
  const edges = detail.edges || [];
  const selectedNode = nodes.find((n) => n.account_id === selectedId) || null;
  const holderFor = (accId) =>
    (nodes.find((n) => n.account_id === accId) || {}).holder_name || null;

  return (
    <div className="space-y-5">
      <div className="card flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <button type="button" onClick={onBack} className="btn-ghost px-2 py-1 text-xs">
              ← Cases
            </button>
            <span className="font-mono text-sm font-semibold text-[#38bdf8]">{c.reference}</span>
            <h1 className="break-words text-lg font-bold text-[#e6edf7]">{c.victim_name}</h1>
          </div>
          <p className="mt-1 break-words text-xs text-[#8ba0bd]">
            Reported {formatINR(c.reported_amount)} · Incident {formatTime(c.incident_at)} · Window{" "}
            {formatTime(totals.window_start)} to {formatTime(totals.window_end)}
          </p>
        </div>

        <div className="flex flex-wrap gap-3 text-xs">
          <div className="rounded-lg border border-[#1e2a3f] bg-[#0b1220] px-3 py-2">
            <div className="text-[#8ba0bd]">Traced accounts</div>
            <div className="mt-0.5 text-sm font-bold text-[#e6edf7]">
              {totals.traced_accounts ?? nodes.length}
            </div>
          </div>
          <div className="rounded-lg border border-[#1e2a3f] bg-[#0b1220] px-3 py-2">
            <div className="text-[#8ba0bd]">Hops</div>
            <div className="mt-0.5 text-sm font-bold text-[#e6edf7]">{totals.hops ?? 0}</div>
          </div>
          <div className="rounded-lg border border-[#1e2a3f] bg-[#0b1220] px-3 py-2">
            <div className="text-[#8ba0bd]">Total tainted</div>
            <div className="mt-0.5 text-sm font-bold text-[#e6edf7]">
              {formatINR(totals.total_tainted)}
            </div>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-[#ef4444]/40 bg-[#ef4444]/10 px-4 py-2.5 text-xs text-[#fca5a5]">
          {error}
        </div>
      )}

      <div className="grid min-w-0 gap-5 lg:grid-cols-12">
        <div className="min-w-0 lg:col-span-7">
          <GraphView
            nodes={nodes}
            edges={edges}
            selectedId={selectedId}
            onSelect={setSelectedId}
          />
        </div>
        <div className="min-w-0 lg:col-span-5">
          <Worklist nodes={nodes} selectedId={selectedId} onSelect={setSelectedId} />
        </div>
      </div>

      <NodePanel
        node={selectedNode}
        onDecide={handleDecide}
        busy={busy || user?.role === "viewer"}
        readOnly={user?.role === "viewer"}
        canApproveHint={user?.role === "supervisor" || user?.role === "admin"}
      />

      <div className="card">
        <h2 className="mb-3 text-sm font-semibold text-[#e6edf7]">Case Audit Trail</h2>
        {audit.length > 0 ? (
          <div className="space-y-1.5 text-xs">
            {audit.map((row) => (
              <div
                key={row.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#1e2a3f] bg-[#0b1220] px-3 py-2"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-[#8ba0bd]">{formatTime(row.ts)}</span>
                  <span className="font-medium text-[#e6edf7]">{row.actor}</span>
                  <span className="chip">{row.action}</span>
                  <span className="text-[#8ba0bd]">
                    {row.entity_type} #{row.entity_id}
                  </span>
                </div>
                <div className="w-full min-w-0 text-xs text-[#8ba0bd]">
                  <p className="break-words">{describeDetail(row.detail, holderFor)}</p>
                  {isJsonDetail(row.detail) && (
                    <details className="mt-1">
                      <summary className="cursor-pointer text-xs text-[#64748b]">
                        Machine payload
                      </summary>
                      <pre className="mt-1 max-w-full whitespace-pre-wrap break-words rounded border border-[#1e2a3f] bg-[#0b1220] p-2 text-xs text-[#8ba0bd]">
                        {rawDetail(row.detail)}
                      </pre>
                    </details>
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-[#8ba0bd]">No audit entries recorded for this case yet.</p>
        )}
      </div>
    </div>
  );
}

export function ApprovalsPage() {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [activeId, setActiveId] = useState(null);
  const [activeVerb, setActiveVerb] = useState("approve");
  const [note, setNote] = useState("");
  const [legalBasis, setLegalBasis] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    pendingApprovals()
      .then((data) => {
        setRows(data || []);
        setError("");
      })
      .catch((err) => setError(err.message || "Could not load approvals"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function openDecision(row, verb) {
    setActiveId(row.id);
    setActiveVerb(verb);
    setNote("");
    setLegalBasis(row.legal_basis || "");
  }

  async function submitDecision(e) {
    e.preventDefault();
    if (!activeId) return;
    setBusy(true);
    setError("");
    try {
      await decideApproval(activeId, activeVerb, note.trim(), legalBasis.trim());
      setActiveId(null);
      await load();
    } catch (err) {
      setError(err.message || "Approval update failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-[#e6edf7]">Supervisor Hold Approvals</h1>
        <p className="text-xs text-[#8ba0bd]">
          Account freeze requests require a documented legal basis and supervisor sign-off.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-[#ef4444]/40 bg-[#ef4444]/10 px-4 py-2.5 text-xs text-[#fca5a5]">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-sm text-[#8ba0bd]">Loading approvals…</div>
      ) : rows.length === 0 ? (
        <div className="card py-8 text-center text-sm text-[#8ba0bd]">
          Nothing waiting for approval.
        </div>
      ) : (
        <div className="card overflow-x-auto p-0">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="border-b border-[#1e2a3f] bg-[#0b1220] text-xs uppercase tracking-wider text-[#8ba0bd]">
              <tr>
                <th className="px-4 py-3">Case</th>
                <th className="px-4 py-3">Account Holder</th>
                <th className="px-4 py-3">Score</th>
                <th className="px-4 py-3">Requested By</th>
                <th className="px-4 py-3">Legal Basis</th>
                <th className="px-4 py-3 text-right">Decision</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <React.Fragment key={r.id}>
                  <tr className="table-row">
                    <td className="px-4 py-3 font-mono text-[#38bdf8]">{r.case_reference}</td>
                    <td className="px-4 py-3">
                      <div className="font-semibold text-[#e6edf7]">{r.holder_name}</div>
                      <div className="font-mono text-xs text-[#8ba0bd]">{r.account_id}</div>
                    </td>
                    <td className="px-4 py-3 font-semibold text-[#e6edf7]">
                      {r.risk_score !== undefined && r.risk_score !== null
                        ? Math.round(Number(r.risk_score))
                        : "—"}
                    </td>
                    <td className="px-4 py-3 text-[#8ba0bd]">{r.requested_by}</td>
                    <td className="max-w-xs px-4 py-3 text-[#e6edf7]">{r.legal_basis || "—"}</td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex gap-2">
                        <button
                          type="button"
                          className="btn-primary px-3 py-1.5 text-xs"
                          onClick={() => openDecision(r, "approve")}
                        >
                          Approve
                        </button>
                        <button
                          type="button"
                          className="btn px-3 py-1.5 text-xs text-[#fca5a5]"
                          onClick={() => openDecision(r, "reject")}
                        >
                          Reject
                        </button>
                      </div>
                    </td>
                  </tr>
                  {activeId === r.id && (
                    <tr className="border-b border-[#1e2a3f] bg-[#0b1220]">
                      <td colSpan={6} className="px-4 py-3">
                        <form onSubmit={submitDecision} className="flex flex-wrap items-end gap-3">
                          <div className="min-w-[220px] flex-1">
                            <label className="label">Legal basis</label>
                            <input
                              className="input"
                              value={legalBasis}
                              onChange={(e) => setLegalBasis(e.target.value)}
                            />
                          </div>
                          <div className="min-w-[220px] flex-1">
                            <label className="label">Supervisor note</label>
                            <input
                              className="input"
                              placeholder="Reason for approval or rejection"
                              value={note}
                              onChange={(e) => setNote(e.target.value)}
                            />
                          </div>
                          <button type="submit" className="btn-primary" disabled={busy}>
                            {busy
                              ? "Saving…"
                              : activeVerb === "approve"
                                ? "Confirm approval"
                                : "Confirm rejection"}
                          </button>
                          <button
                            type="button"
                            className="btn-ghost"
                            onClick={() => setActiveId(null)}
                          >
                            Cancel
                          </button>
                        </form>
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function PrePaymentPage() {
  const [payeeId, setPayeeId] = useState("ACC-2001");
  const [amount, setAmount] = useState("25000");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function handleCheck(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await prePaymentCheck({
        payee_account_id: payeeId.trim(),
        amount: Number(amount),
      });
      setResult(res);
    } catch (err) {
      setError(err.message || "Check failed");
    } finally {
      setBusy(false);
    }
  }

  const nudgeMeta = {
    unknown: {
      style: "border-[#64748b]/50 bg-[#64748b]/15 text-[#cbd5e1]",
      headline: "No history on this account yet",
    },
    green: {
      style: "border-[#22c55e]/40 bg-[#22c55e]/15 text-[#86efac]",
      headline: "This account looks normal for now",
    },
    amber: {
      style: "border-[#f59e0b]/40 bg-[#f59e0b]/15 text-[#fcd34d]",
      headline: "Be careful: this payee shows risky behaviour",
    },
    red: {
      style: "border-[#ef4444]/40 bg-[#ef4444]/15 text-[#fca5a5]",
      headline: "High risk: do not pay without checking",
    },
  };

  const banner = result
    ? result.known === false
      ? nudgeMeta.unknown
      : nudgeMeta[result.nudge] || nudgeMeta.green
    : null;

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <div>
        <h1 className="text-xl font-bold text-[#e6edf7]">Pre-Payment Mule Check</h1>
        <p className="text-xs text-[#8ba0bd]">
          Simulate the customer payment nudge before an outbound transfer leaves the bank.
        </p>
      </div>

      <form onSubmit={handleCheck} className="card space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label className="label">Payee account ID</label>
            <input
              className="input"
              value={payeeId}
              onChange={(e) => setPayeeId(e.target.value)}
              placeholder="e.g. ACC-2001 or ACC-6001"
              required
            />
          </div>
          <div>
            <label className="label">Transfer amount (₹)</label>
            <input
              type="number"
              min="1"
              step="any"
              className="input"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              required
            />
          </div>
        </div>
        <button type="submit" className="btn-primary" disabled={busy}>
          {busy ? "Checking…" : "Check payee"}
        </button>
        <p className="text-xs leading-relaxed text-[#64748b]">
          This scores the payee account against its own history, so the same account gives the same
          answer whatever amount is typed. A real bank would also weigh the amount and the payer.
        </p>
      </form>

      {error && (
        <div className="rounded-lg border border-[#ef4444]/40 bg-[#ef4444]/10 px-4 py-2.5 text-xs text-[#fca5a5]">
          {error}
        </div>
      )}

      {result && (
        <div className="card space-y-4">
          <div className={`rounded-lg border p-4 ${banner.style}`}>
            <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between sm:gap-3">
              <span className="text-base font-bold leading-snug">{banner.headline}</span>
              <span className="shrink-0 self-start whitespace-nowrap rounded-full border border-current/30 px-2 py-0.5 text-xs font-semibold opacity-90 sm:self-auto">
                Internal demo score {Math.round(Number(result.risk_score) || 0)}/100
              </span>
            </div>
            <p className="mt-1 text-xs opacity-90">
              {result.holder_name || result.payee_account_id} ({result.payee_account_id})
            </p>
          </div>

          {result.reasons && result.reasons.length > 0 && (
            <ul className="space-y-2 text-xs">
              {result.reasons.map((r, i) => (
                <li
                  key={i}
                  className="flex items-center gap-2 rounded-lg border border-[#1e2a3f] bg-[#0b1220] px-3 py-2"
                >
                  <span className={r.direction === "up" ? "text-[#ef4444]" : "text-[#22c55e]"}>
                    {r.direction === "up" ? "↑" : "↓"}
                  </span>
                  <span className="text-[#e6edf7]">{r.text}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

export function AuditPage() {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    auditLog({ limit: 200 })
      .then((data) => {
        setRows(data || []);
        setError("");
      })
      .catch((err) => setError(err.message || "Could not load audit log"))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-[#e6edf7]">Audit Log</h1>
        <p className="text-xs text-[#8ba0bd]">
          Immutable record of sign-ins, case traces, decisions, approvals, and pre-payment checks.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-[#ef4444]/40 bg-[#ef4444]/10 px-4 py-2.5 text-xs text-[#fca5a5]">
          {error}
        </div>
      )}

      {loading ? (
        <div className="text-sm text-[#8ba0bd]">Loading audit entries…</div>
      ) : (
        <div className="card overflow-x-auto p-0">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="border-b border-[#1e2a3f] bg-[#0b1220] text-xs uppercase tracking-wider text-[#8ba0bd]">
              <tr>
                <th className="px-3 py-2.5">Time</th>
                <th className="px-3 py-2.5">Actor</th>
                <th className="px-3 py-2.5">Role</th>
                <th className="px-3 py-2.5">Action</th>
                <th className="px-3 py-2.5">Entity</th>
                <th className="px-3 py-2.5">Detail</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="table-row">
                  <td className="whitespace-nowrap px-3 py-2 font-mono text-[#8ba0bd]">
                    {formatTime(r.ts)}
                  </td>
                  <td className="px-3 py-2 text-[#e6edf7]">{r.actor}</td>
                  <td className="px-3 py-2">
                    <span className="chip">{r.actor_role}</span>
                  </td>
                  <td className="px-3 py-2 font-mono text-[#38bdf8]">{r.action}</td>
                  <td className="whitespace-nowrap px-3 py-2 text-[#8ba0bd]">
                    {r.entity_type} #{r.entity_id}
                  </td>
                  <td className="max-w-md px-3 py-2 text-xs text-[#8ba0bd]">
                    <p className="break-words">{describeDetail(r.detail)}</p>
                    {isJsonDetail(r.detail) && (
                      <details className="mt-1">
                        <summary className="cursor-pointer text-xs text-[#64748b]">
                          Machine payload
                        </summary>
                        <pre className="mt-1 whitespace-pre-wrap break-words rounded border border-[#1e2a3f] bg-[#0b1220] p-2 text-xs">
                          {rawDetail(r.detail)}
                        </pre>
                      </details>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function ModelCardPage() {
  const [card, setCard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    modelCard()
      .then((data) => {
        setCard(data);
        setError("");
      })
      .catch((err) => setError(err.message || "Could not load model card"))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <div className="text-sm text-[#8ba0bd]">Loading model card…</div>;
  if (error) {
    return (
      <div className="rounded-lg border border-[#ef4444]/40 bg-[#ef4444]/10 px-4 py-2.5 text-xs text-[#fca5a5]">
        {error}
      </div>
    );
  }
  if (!card) return null;

  const tiles = [
    { label: "ROC-AUC", value: card.auc ?? card.metrics?.roc_auc },
    { label: "PR-AUC", value: card.pr_auc ?? card.metrics?.pr_auc },
    { label: "Precision", value: card.precision ?? card.metrics?.precision },
    { label: "Recall", value: card.recall ?? card.metrics?.recall },
    { label: "F1 Score", value: card.f1 ?? card.metrics?.f1 },
    { label: "Threshold", value: card.threshold },
    { label: "Train Rows", value: card.train_rows },
    { label: "Test Rows (Positives)", value: `${card.test_rows ?? "—"} (${card.positives ?? 0})` },
  ];

  return (
    <div className="max-w-4xl space-y-5">
      <div>
        <h1 className="text-xl font-bold text-[#e6edf7]">Risk Model Card</h1>
        <p className="text-xs text-[#8ba0bd]">
          Trained {formatTime(card.trained_at)} · The rules baseline is shown beside the model
          because the labels come from the bank&apos;s own flags.
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {tiles.map((t) => (
          <div key={t.label} className="card">
            <div className="text-xs text-[#8ba0bd]">{t.label}</div>
            <div className="mt-1 text-2xl font-bold tabular-nums text-[#e6edf7]">
              {t.value ?? "—"}
            </div>
          </div>
        ))}
      </div>

      <div className="card space-y-2 text-xs leading-relaxed text-[#e6edf7]">
        <div className="font-semibold text-[#38bdf8]">Evaluation &amp; Governance Note</div>
        <p className="text-[#8ba0bd]">{card.notes || card.note}</p>
      </div>
    </div>
  );
}
