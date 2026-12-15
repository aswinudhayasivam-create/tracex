import React, { useEffect, useState } from "react";

const TIER_BADGE = {
  monitor: "border-[#22c55e]/40 bg-[#22c55e]/15 text-[#86efac]",
  verify: "border-[#f59e0b]/40 bg-[#f59e0b]/15 text-[#fcd34d]",
  escalate: "border-[#f97316]/40 bg-[#f97316]/15 text-[#fdba74]",
  hold: "border-[#ef4444]/40 bg-[#ef4444]/15 text-[#fca5a5]",
};

const ACTIONS = [
  { key: "monitor", label: "Monitor" },
  { key: "verify", label: "Verify holder" },
  { key: "escalate", label: "Escalate to fraud cell" },
  { key: "hold", label: "Hold request" },
];

function formatINR(value) {
  const num = Math.round(Number(value) || 0);
  if (!Number.isFinite(num)) return "₹—";
  if (Math.abs(num) >= 1e11) return `₹${(num / 1e7).toLocaleString("en-IN")} crore`;
  return `₹${num.toLocaleString("en-IN")}`;
}

export default function NodePanel({
  node,
  onDecide,
  busy = false,
  readOnly = false,
  canApproveHint = false,
}) {
  const [holdOpen, setHoldOpen] = useState(false);
  const [legalBasis, setLegalBasis] = useState("");
  const [note, setNote] = useState("");
  const [localError, setLocalError] = useState("");

  useEffect(() => {
    setHoldOpen(false);
    setLegalBasis("");
    setNote("");
    setLocalError("");
  }, [node?.account_id]);

  if (!node) {
    return (
      <div className="card text-sm text-[#8ba0bd]">
        Select an account from the trail graph or ranked worklist to review risk drivers and record
        an action.
      </div>
    );
  }

  const hasDecision = Boolean(node.decision);
  const tierClass = TIER_BADGE[node.tier] || "border-[#1e2a3f] bg-[#0b1220] text-[#e6edf7]";

  function handleActionClick(actionKey) {
    setLocalError("");
    if (actionKey === "hold") {
      setHoldOpen(true);
      return;
    }
    setHoldOpen(false);
    onDecide({
      account_id: node.account_id,
      chosen_action: actionKey,
      legal_basis: "",
      note: "",
    });
  }

  function handleHoldSubmit(e) {
    e.preventDefault();
    if (!legalBasis.trim()) {
      setLocalError("Legal basis is required before requesting a hold.");
      return;
    }
    setLocalError("");
    onDecide({
      account_id: node.account_id,
      chosen_action: "hold",
      legal_basis: legalBasis.trim(),
      note: note.trim(),
    });
  }

  return (
    <div className="card space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-[#1e2a3f] pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-lg font-semibold text-[#e6edf7]">{node.holder_name}</h3>
            <span className="font-mono text-xs text-[#38bdf8]">{node.account_id}</span>
          </div>
          <p className="mt-1 text-xs text-[#8ba0bd]">
            {node.bank} · {node.account_type}
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            <span className="chip">Hop {node.hop}</span>
            <span className="chip capitalize">{node.role_on_trail}</span>
            {node.requires_approval && (
              <span className="chip border-[#ef4444]/40 text-[#fca5a5]">
                needs supervisor approval
              </span>
            )}
          </div>
        </div>

        <div className="text-right">
          <div className="text-3xl font-bold tabular-nums text-[#e6edf7]">
            {Math.round(Number(node.risk_score) || 0)}
            <span className="text-sm font-normal text-[#8ba0bd]">/100</span>
          </div>
          <div className="mt-1.5 flex items-center justify-end gap-2">
            <span className={`chip border ${tierClass}`}>{node.tier_label || node.tier}</span>
            <span className="text-xs font-semibold text-[#e6edf7]">{node.action_label}</span>
          </div>
        </div>
      </div>

      {node.false_positive_note && (
        <div className="rounded-lg border border-[#38bdf8]/40 bg-[#38bdf8]/10 p-3.5 text-xs">
          <div className="flex items-center justify-between gap-2 font-semibold text-[#7dd3fc]">
            <span className="uppercase tracking-wider">likely false positive</span>
            <span>rules {node.rule_tier_label || node.rule_tier}</span>
          </div>
          <p className="mt-1.5 leading-relaxed text-[#bae6fd]">{node.false_positive_note}</p>
        </div>
      )}

      {node.fairness_tag && (
        <div className="rounded-lg border border-[#f59e0b]/40 bg-[#f59e0b]/10 p-3.5 text-xs">
          <div className="flex items-center justify-between gap-2 font-semibold text-[#fcd34d]">
            <span className="uppercase tracking-wider">{node.fairness_tag}</span>
            <span>verify before any hold</span>
          </div>
          {node.fairness_note && (
            <p className="mt-1.5 leading-relaxed text-[#fde68a]">{node.fairness_note}</p>
          )}
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-2">
        <div>
          <div className="flex items-center justify-between gap-2">
            <h4 className="label">Why this score</h4>
            <span className="text-xs uppercase tracking-wider text-[#8ba0bd]">
              {node.reason_source === "rules" ? "explained from the rules" : "explained from the model"}
            </span>
          </div>
          {node.reasons && node.reasons.length > 0 ? (
            <ul className="space-y-2">
              {node.reasons.map((r, idx) => {
                const up = r.direction === "up";
                return (
                  <li
                    key={`${r.feature}-${idx}`}
                    className="flex items-start gap-2.5 rounded-lg border border-[#1e2a3f] bg-[#0b1220] px-3 py-2 text-xs"
                  >
                    <span
                      className={`mt-0.5 font-bold ${
                        up ? "text-[#ef4444]" : "text-[#22c55e]"
                      }`}
                      aria-hidden="true"
                    >
                      {up ? "↑" : "↓"}
                    </span>
                    <div className="min-w-0 flex-1">
                      <p className="text-[#e6edf7]">{r.text}</p>
                      <p className="mt-0.5 text-xs text-[#8ba0bd]">{r.feature}</p>
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : (
            <p className="text-xs text-[#8ba0bd]">No feature drivers recorded.</p>
          )}
        </div>

        <div>
          <h4 className="label">Key numbers</h4>
          <p className="mt-2 text-xs leading-relaxed text-[#8ba0bd]">
            On trail counts only movement inside the traced path. The reasons describe the whole account
            over the same window: {node.window_txn_count ?? 0} transfers, {node.window_unique_senders ?? 0} senders,
            {node.window_unique_receivers ?? 0} receivers.
          </p>
          <div className="grid grid-cols-2 gap-2.5 text-xs">
            <div className="rounded-lg border border-[#1e2a3f] bg-[#0b1220] p-2.5">
              <div className="text-[#8ba0bd]">Tainted amount</div>
              <div className="mt-0.5 font-semibold text-[#e6edf7]">
                {formatINR(node.tainted_amount)}
              </div>
            </div>
            <div className="rounded-lg border border-[#1e2a3f] bg-[#0b1220] p-2.5">
              <div className="text-[#8ba0bd]">Txns on trail</div>
              <div className="mt-0.5 font-semibold text-[#e6edf7]">{node.txn_count ?? 0}</div>
            </div>
            <div className="rounded-lg border border-[#1e2a3f] bg-[#0b1220] p-2.5">
              <div className="text-[#8ba0bd]">In on trail</div>
              <div className="mt-0.5 font-semibold text-[#e6edf7]">{formatINR(node.in_amount)}</div>
            </div>
            <div className="rounded-lg border border-[#1e2a3f] bg-[#0b1220] p-2.5">
              <div className="text-[#8ba0bd]">Out on trail</div>
              <div className="mt-0.5 font-semibold text-[#e6edf7]">{formatINR(node.out_amount)}</div>
            </div>
            <div className="rounded-lg border border-[#1e2a3f] bg-[#0b1220] p-2.5">
              <div className="text-[#8ba0bd]">Unique senders</div>
              <div className="mt-0.5 font-semibold text-[#e6edf7]">
                {node.unique_senders ?? 0}
              </div>
            </div>
            <div className="rounded-lg border border-[#1e2a3f] bg-[#0b1220] p-2.5">
              <div className="text-[#8ba0bd]">Unique receivers</div>
              <div className="mt-0.5 font-semibold text-[#e6edf7]">
                {node.unique_receivers ?? 0}
              </div>
            </div>
            <div className="rounded-lg border border-[#1e2a3f] bg-[#0b1220] p-2.5">
              <div className="text-[#8ba0bd]">Account in, 48h</div>
              <div className="mt-0.5 font-semibold text-[#e6edf7]">{formatINR(node.window_in_amount)}</div>
            </div>
            <div className="rounded-lg border border-[#1e2a3f] bg-[#0b1220] p-2.5">
              <div className="text-[#8ba0bd]">Account out, 48h</div>
              <div className="mt-0.5 font-semibold text-[#e6edf7]">{formatINR(node.window_out_amount)}</div>
            </div>
            <div className="rounded-lg border border-[#1e2a3f] bg-[#0b1220] p-2.5">
              <div className="text-[#8ba0bd]">Rule score</div>
              <div className="mt-0.5 font-semibold text-[#e6edf7]">
                {node.rule_score !== undefined ? Math.round(Number(node.rule_score)) : "—"}
              </div>
            </div>
            <div className="rounded-lg border border-[#1e2a3f] bg-[#0b1220] p-2.5">
              <div className="text-[#8ba0bd]">Model score</div>
              <div className="mt-0.5 font-semibold text-[#e6edf7]">
                {Math.round(Number(node.risk_score) || 0)}
              </div>
            </div>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-[#8ba0bd]">
            Tier set by the model score,{" "}
            <span className="text-[#e6edf7]">{Math.round(Number(node.risk_score) || 0)}</span> against
            the rules&apos;{" "}
            <span className="text-[#e6edf7]">
              {node.rule_score !== undefined ? Math.round(Number(node.rule_score)) : "—"}
            </span>
            . The two are shown side by side, not averaged: when the rules would act harder than the
            model, the account is flagged above as a possible false positive for the analyst to review.
          </p>
        </div>
      </div>

      <div className="border-t border-[#1e2a3f] pt-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-[#8ba0bd]">
              Proportional Action
            </h4>
            {node.action_detail && (
              <p className="mt-0.5 text-xs text-[#8ba0bd]">{node.action_detail}</p>
            )}
          </div>
          {hasDecision && (
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="chip border-[#38bdf8]/40 text-[#38bdf8]">
                {node.decision.status} ·{" "}
                {{
                  monitor: "Monitor",
                  verify: "Verify holder",
                  escalate: "Escalate to fraud cell",
                  hold: "Hold request",
                }[node.decision.chosen_action] || node.decision.chosen_action}
              </span>
              <span className="text-[#8ba0bd]">
                Requested by {node.decision.requested_by}
                {node.decision.decided_by ? ` · decided by ${node.decision.decided_by}` : ""}
              </span>
            </div>
          )}
        </div>

        {readOnly && (
          <p className="mb-3 rounded-lg border border-[#1e2a3f] bg-[#0b1220] px-3 py-2 text-xs text-[#8ba0bd]">
            Signed in as a viewer. You can read the whole case, but only an analyst or supervisor
            can record an action.
          </p>
        )}

        <div className="flex flex-wrap gap-2">
          {ACTIONS.map((act) => {
            const isRecommended = node.recommended_action === act.key;
            return (
              <button
                key={act.key}
                type="button"
                disabled={busy || hasDecision}
                onClick={() => handleActionClick(act.key)}
                className={isRecommended ? "btn-primary" : "btn"}
              >
                {act.label}
              </button>
            );
          })}
        </div>

        {holdOpen && !hasDecision && (
          <form
            onSubmit={handleHoldSubmit}
            className="mt-4 space-y-3 rounded-lg border border-[#ef4444]/40 bg-[#0b1220] p-3.5"
          >
            <div>
              <label className="label" htmlFor="hold-legal-basis">
                Legal basis (required)
              </label>
              <textarea
                id="hold-legal-basis"
                rows={2}
                className="input"
                placeholder="e.g. CrPC Sec 102 / NCRP complaint reference & RBI cyber fraud freeze guideline"
                value={legalBasis}
                onChange={(e) => setLegalBasis(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="label" htmlFor="hold-note">
                Analyst note
              </label>
              <textarea
                id="hold-note"
                rows={2}
                className="input"
                placeholder="Optional context for the approving supervisor"
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </div>
            {localError && <p className="text-xs text-[#fca5a5]">{localError}</p>}
            <div className="flex items-center gap-2">
              <button type="submit" className="btn-primary" disabled={busy}>
                {busy ? "Sending…" : "Send for supervisor approval"}
              </button>
              <button
                type="button"
                className="btn-ghost text-xs"
                onClick={() => setHoldOpen(false)}
              >
                Cancel
              </button>
              {canApproveHint && (
                <span className="text-xs text-[#8ba0bd]">
                  Supervisors can approve in the Approvals tab.
                </span>
              )}
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
