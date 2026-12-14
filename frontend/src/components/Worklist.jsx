import React from "react";

const TIER_CHIP = {
  monitor: "border-[#22c55e]/40 bg-[#22c55e]/15 text-[#86efac]",
  verify: "border-[#f59e0b]/40 bg-[#f59e0b]/15 text-[#fcd34d]",
  escalate: "border-[#f97316]/40 bg-[#f97316]/15 text-[#fdba74]",
  hold: "border-[#ef4444]/40 bg-[#ef4444]/15 text-[#fca5a5]",
};

function formatINR(value) {
  const num = Math.round(Number(value) || 0);
  if (!Number.isFinite(num)) return "\u20b9\u2014";
  if (Math.abs(num) >= 1e11) return `\u20b9${(num / 1e7).toLocaleString("en-IN")} crore`;
  return `\u20b9${num.toLocaleString("en-IN")}`;
}

export default function Worklist({ nodes = [], selectedId, onSelect }) {
  const sorted = [...nodes].sort((a, b) => (Number(a.priority) || 999) - (Number(b.priority) || 999));

  return (
    <div className="card flex min-w-0 flex-col">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-sm font-semibold text-[#e6edf7]">Ranked Worklist</h2>
        <span className="text-xs text-[#8ba0bd]">{sorted.length} accounts</span>
      </div>

      {/* Phones: one stacked card per account, nothing to scroll sideways. */}
      <div className="max-h-[420px] space-y-2 overflow-y-auto sm:hidden">
        {sorted.map((n) => {
          const selected = n.account_id === selectedId;
          const chipClass = TIER_CHIP[n.tier] || "border-[#1e2a3f] text-[#e6edf7]";
          return (
            <button
              key={n.account_id}
              type="button"
              onClick={() => onSelect && onSelect(n.account_id)}
              className={`w-full rounded-lg border px-3 py-2.5 text-left transition-colors ${
                selected
                  ? "border-[#38bdf8]/50 bg-[#38bdf8]/15"
                  : "border-[#1e2a3f] bg-[#0b1220]"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-baseline gap-1.5">
                    <span className="font-mono text-xs text-[#8ba0bd]">{n.priority}.</span>
                    <span className="truncate text-sm font-semibold text-[#e6edf7]">
                      {n.holder_name}
                    </span>
                  </div>
                  <div className="font-mono text-xs text-[#8ba0bd]">{n.account_id}</div>
                </div>
                <div className="shrink-0 text-right">
                  <div className="text-base font-bold tabular-nums text-[#e6edf7]">
                    {Math.round(Number(n.risk_score) || 0)}
                  </div>
                  <div className="text-xs text-[#8ba0bd]">score</div>
                </div>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <span className={`chip border whitespace-nowrap ${chipClass}`}>
                  {n.tier_label || n.tier}
                </span>
                <span className="chip whitespace-nowrap text-[#e6edf7]">
                  {formatINR(n.tainted_amount)} tainted
                </span>
                {n.fairness_tag && (
                  <span className="chip whitespace-nowrap border-[#f59e0b]/40 bg-[#f59e0b]/15 text-[#fcd34d]">
                    {n.fairness_tag}
                  </span>
                )}
                {n.decision && (
                  <span className="chip whitespace-nowrap text-[#38bdf8]">{n.decision.status}</span>
                )}
              </div>
              {n.action_label !== (n.tier_label || n.tier) && (
                <div className="mt-1.5 text-xs text-[#8ba0bd]">
                  Action: <span className="text-[#e6edf7]">{n.action_label}</span>
                </div>
              )}
            </button>
          );
        })}
        {sorted.length === 0 && (
          <p className="px-1 py-6 text-center text-xs text-[#8ba0bd]">
            No traced accounts in this window.
          </p>
        )}
      </div>

      {/* Tablet and up: the full table. */}
      <div className="hidden max-h-[370px] w-full min-w-0 overflow-auto rounded-lg border border-[#1e2a3f] bg-[#0b1220] sm:block">
        <table className="w-full min-w-[520px] border-collapse text-left text-xs">
          <thead className="sticky top-0 z-10 bg-[#111a2b] text-xs uppercase tracking-wider text-[#8ba0bd]">
            <tr className="border-b border-[#1e2a3f]">
              <th className="px-2.5 py-2">#</th>
              <th className="px-2.5 py-2">Holder</th>
              <th className="px-2.5 py-2">Score</th>
              <th className="px-2.5 py-2">Tier</th>
              <th className="px-2.5 py-2">Tainted</th>
              <th className="px-2.5 py-2">Action</th>
              <th className="px-2.5 py-2">Fairness</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((n) => {
              const selected = n.account_id === selectedId;
              const chipClass = TIER_CHIP[n.tier] || "border-[#1e2a3f] text-[#e6edf7]";
              return (
                <tr
                  key={n.account_id}
                  onClick={() => onSelect && onSelect(n.account_id)}
                  className={`table-row cursor-pointer ${
                    selected ? "bg-[#38bdf8]/15" : ""
                  }`}
                >
                  <td className="px-2.5 py-2 font-mono text-[#8ba0bd]">{n.priority}</td>
                  <td className="px-2.5 py-2">
                    <div className="font-medium text-[#e6edf7]">{n.holder_name}</div>
                    <div className="font-mono text-xs text-[#8ba0bd]">{n.account_id}</div>
                  </td>
                  <td className="px-2.5 py-2 font-semibold tabular-nums text-[#e6edf7]">
                    {Math.round(Number(n.risk_score) || 0)}
                  </td>
                  <td className="px-2.5 py-2">
                    <span className={`chip border ${chipClass}`}>{n.tier_label || n.tier}</span>
                  </td>
                  <td className="px-2.5 py-2 tabular-nums text-[#e6edf7]">
                    {formatINR(n.tainted_amount)}
                  </td>
                  <td className="px-2.5 py-2 text-[#e6edf7]">
                    <div>{n.action_label}</div>
                    {n.decision && (
                      <div className="text-xs text-[#38bdf8]">{n.decision.status}</div>
                    )}
                  </td>
                  <td className="px-2.5 py-2">
                    {n.fairness_tag ? (
                      <span className="chip border-[#f59e0b]/40 bg-[#f59e0b]/15 text-[#fcd34d]">
                        {n.fairness_tag}
                      </span>
                    ) : (
                      <span className="text-[#8ba0bd]">\u2014</span>
                    )}
                  </td>
                </tr>
              );
            })}
            {sorted.length === 0 && (
              <tr>
                <td colSpan={7} className="px-3 py-6 text-center text-[#8ba0bd]">
                  No traced accounts in this window.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
