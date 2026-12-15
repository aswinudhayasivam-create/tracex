/* Trace X console. No framework, no build step: the whole console is this file. */

const state = {
  role: "analyst",
  rings: [],
  selected: null,
  detail: null,
  audit: [],
};

const money = (n) =>
  "₹" + Math.round(Number(n) || 0).toLocaleString("en-IN");

const shortMoney = (n) => {
  const v = Math.round(Number(n) || 0);
  if (v >= 10000000) return `₹${(v / 10000000).toFixed(2)} cr`;
  if (v >= 100000) return `₹${(v / 100000).toFixed(1)} lakh`;
  return money(v);
};

const when = (iso) => {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
};

const el = (tag, cls, text) => {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
};

async function api(path, options) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    throw new Error((data && data.detail) || `Request failed (${res.status})`);
  }
  return data;
}

/* ------------------------------------------------------------------ radar */
function renderList() {
  const list = document.getElementById("ring-list");
  const count = document.getElementById("ring-count");
  list.innerHTML = "";
  count.textContent = `${state.rings.length} rings · ${when(state.asOf)}`;

  if (state.rings.length === 0) {
    list.append(el("p", "muted small", "No loops found in this window."));
    return;
  }

  state.rings.forEach((ring) => {
    const btn = el("button", "ring" + (ring.ring_id === state.selected ? " sel" : ""));
    btn.type = "button";
    btn.addEventListener("click", () => select(ring.ring_id));

    const row1 = el("div", "row1");
    row1.append(el("span", "id", ring.ring_id));
    const score = el("span", "score", String(Math.round(ring.score)));
    row1.append(score);
    btn.append(row1);

    const tier = el("div", `tier tier-${ring.tier}`, ring.tier_label);
    btn.append(tier);

    const facts = el("div", "facts");
    facts.append(el("span", null, `${ring.member_count} accounts`));
    facts.append(el("span", null, `${shortMoney(ring.moved_per_pass)} a pass`));
    facts.append(el("span", null, `${ring.repeats}× seen`));
    btn.append(facts);

    list.append(btn);
  });
}

/* ------------------------------------------------------------------- loop */
function loopSvg(detail) {
  const hops = detail.hops;
  const n = hops.length;
  // A phone gets its own geometry: a taller, narrower ring keeps the names
  // readable instead of shrinking the desktop drawing to nothing.
  const narrow = window.innerWidth < 720;
  const W = narrow ? 420 : 720;
  const H = narrow ? 480 : 400;
  const cx = W / 2;
  const cy = H / 2;
  const R = narrow ? 132 : 122;
  const fs = narrow ? { amount: 13, id: 11.5, name: 13, role: 11.5 } : { amount: 11.5, id: 10, name: 12, role: 10 };
  const NS = "http://www.w3.org/2000/svg";

  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("class", "loop");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `Loop of ${n} accounts`);

  const defs = document.createElementNS(NS, "defs");
  defs.innerHTML =
    '<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">' +
    '<path d="M 0 0 L 10 5 L 0 10 z" fill="#8d7f6d"/></marker>';
  svg.append(defs);

  const pos = hops.map((_, i) => {
    const a = (-90 + (360 / n) * i) * (Math.PI / 180);
    return { x: cx + R * Math.cos(a), y: cy + R * Math.sin(a) };
  });

  // arcs, drawn under the nodes
  hops.forEach((hop, i) => {
    const from = pos[i];
    const to = pos[(i + 1) % n];
    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const len = Math.hypot(dx, dy) || 1;
    const pad = 26;
    const sx = from.x + (dx / len) * pad;
    const sy = from.y + (dy / len) * pad;
    const tx = to.x - (dx / len) * pad;
    const ty = to.y - (dy / len) * pad;

    const path = document.createElementNS(NS, "path");
    path.setAttribute("d", `M ${sx} ${sy} L ${tx} ${ty}`);
    path.setAttribute("stroke", "#c9bfae");
    path.setAttribute("stroke-width", "2");
    path.setAttribute("fill", "none");
    path.setAttribute("marker-end", "url(#arrow)");
    svg.append(path);

    const mx = (sx + tx) / 2;
    const my = (sy + ty) / 2;
    const label = document.createElementNS(NS, "text");
    label.setAttribute("x", mx);
    label.setAttribute("y", my - 5);
    label.setAttribute("text-anchor", "middle");
    label.setAttribute("font-size", String(fs.amount));
    label.setAttribute("fill", "#5d6b74");
    label.textContent = shortMoney(hop.amount);
    svg.append(label);
  });

  hops.forEach((hop, i) => {
    const p = pos[i];
    const member = detail.members.find((m) => m.account_id === hop.source) || {};
    const fill =
      member.role === "cash-out" ? "#b91c1c" : member.role === "entry" ? "#0f766e" : "#b45309";

    const circle = document.createElementNS(NS, "circle");
    circle.setAttribute("cx", p.x);
    circle.setAttribute("cy", p.y);
    circle.setAttribute("r", 19);
    circle.setAttribute("fill", fill);
    circle.setAttribute("fill-opacity", "0.12");
    circle.setAttribute("stroke", fill);
    circle.setAttribute("stroke-width", "2");
    svg.append(circle);

    const idText = document.createElementNS(NS, "text");
    idText.setAttribute("x", p.x);
    idText.setAttribute("y", p.y + 4);
    idText.setAttribute("text-anchor", "middle");
    idText.setAttribute("font-size", String(fs.id));
    idText.setAttribute("font-weight", "700");
    idText.setAttribute("fill", fill);
    idText.textContent = hop.source.replace("AX-", "");
    svg.append(idText);

    const a = (-90 + (360 / n) * i) * (Math.PI / 180);
    const off = narrow ? 40 : 44;
    let lx = cx + (R + off) * Math.cos(a);
    const ly = cy + (R + off) * Math.sin(a);
    if (narrow) lx = Math.min(W - 46, Math.max(46, lx));
    const name = document.createElementNS(NS, "text");
    name.setAttribute("x", lx);
    name.setAttribute("y", ly);
    const anchor = narrow ? "middle" : (Math.cos(a) > 0.25 ? "start" : Math.cos(a) < -0.25 ? "end" : "middle");
    name.setAttribute("text-anchor", anchor);
    name.setAttribute("font-size", String(fs.name));
    name.setAttribute("fill", "#131a20");
    name.textContent = (member.holder || "").split(" ")[0];
    svg.append(name);

    if (narrow) return;
    const role = document.createElementNS(NS, "text");
    role.setAttribute("x", lx);
    role.setAttribute("y", ly + 14);
    role.setAttribute("text-anchor", anchor);
    role.setAttribute("font-size", String(fs.role));
    role.setAttribute("fill", "#5d6b74");
    role.textContent = member.role || "";
    svg.append(role);
  });

  return svg;
}

/* --------------------------------------------------------------- dossier */
function renderDossier() {
  const box = document.getElementById("dossier");
  box.innerHTML = "";
  const d = state.detail;
  if (!d) {
    box.append(el("div", "empty", "Reading the bank…"));
    return;
  }

  const s = d.summary;

  const head = el("div", "d-head");
  const left = el("div");
  left.append(el("h3", null, s.ring_id));
  const sub = el("p", "d-sub");
  sub.textContent = `${s.member_count} accounts · ${s.repeats} passes · ${money(s.moved_per_pass)} per pass · first seen ${when(s.first_seen)}`;
  left.append(sub);
  head.append(left);

  const right = el("div", "d-score");
  right.append(el("div", `tier tier-${s.tier}`, s.tier_label));
  const n = el("div", "n", String(Math.round(s.score)));
  right.append(n);
  right.append(el("div", "of", `ring score out of ${d.max_possible}`));
  head.append(right);
  box.append(head);

  const body = el("div", "d-body");
  const main = el("div", "d-main");
  const side = el("div", "d-side");

  const loopWrap = el("div", "loop-wrap");
  loopWrap.append(loopSvg(d));
  main.append(loopWrap);

  main.append(el("div", "section-title", "Members"));
  const table = el("table", "members");
  const thead = document.createElement("thead");
  thead.innerHTML =
    "<tr><th>Account</th><th>Holder</th><th>Role</th><th>Proposed action</th></tr>";
  table.append(thead);
  const tbody = document.createElement("tbody");
  d.members.forEach((m) => {
    const tr = document.createElement("tr");
    tr.append(el("td", "mono", m.account_id));
    const holder = el("td");
    holder.append(el("div", null, m.holder));
    holder.append(el("div", "tiny muted", `${m.bank} · ${m.city} · ${m.age_days} days old`));
    tr.append(holder);
    const roleTd = el("td");
    const tag = el("span", `role-tag role-${m.role.replace("-", "")}`, m.role);
    roleTd.append(tag);
    tr.append(roleTd);
    tr.append(el("td", null, m.action_label));
    tbody.append(tr);
  });
  table.append(tbody);
  main.append(table);

  side.append(el("div", "section-title", "Why this ring scores"));
  const checks = el("div", "checks");
  d.checks.fired.forEach((c) => {
    const row = el("div", "check");
    row.append(el("span", "pts", `+${c.points}`));
    row.append(el("span", null, c.label));
    row.append(el("span", "tiny muted", "fired"));
    row.append(el("div", "detail", c.detail));
    checks.append(row);
  });
  d.checks.missed.forEach((c) => {
    const row = el("div", "check miss");
    row.append(el("span", "pts", `+${c.points}`));
    row.append(el("span", null, c.label));
    row.append(el("span", "tiny", "—"));
    row.append(el("div", "detail", c.detail));
    checks.append(row);
  });
  side.append(checks);

  const total = el("div", "total-line");
  total.append(el("span", null, "Ring score"));
  total.append(el("span", null, `${Math.round(s.score)} of ${d.max_possible}`));
  side.append(total);

  body.append(main);
  body.append(side);
  box.append(body);

  box.append(takedownPanel(d));
  box.append(auditStrip());
}

/* -------------------------------------------------------------- takedown */
function takedownPanel(d) {
  const wrap = el("div", "audit");
  const plan = el("div", "plan");
  const s = d.summary;
  const holds = d.members.filter((m) => m.needs_approval).length;
  const verifies = d.members.filter((m) => m.action === "verify").length;
  const escalates = d.members.filter((m) => m.action === "escalate").length;

  plan.append(el("h4", null, "Takedown plan"));

  if (!d.takedown) {
    plan.append(
      el("p", "hint", `Freeze ${holds} cash-out ${holds === 1 ? "account" : "accounts"}, escalate ${escalates}, verify ${verifies}. A hold needs a legal basis and a supervisor's signature.`)
    );
    const actions = el("div", "actions");
    const build = el("button", "primary", "Build the plan");
    build.type = "button";
    build.addEventListener("click", () => openPlanForm(plan, s.ring_id));
    actions.append(build);
    plan.append(actions);
  } else {
    const p = d.takedown;
    const summary = el("ul", "plan-summary");
    [
      ["Accounts in the plan", String(p.accounts)],
      ["Holds requested", String(p.holds)],
      ["Legal basis", p.legal_basis],
      ["Proposed by", p.requested_by],
    ].forEach(([k, v]) => {
      const li = document.createElement("li");
      li.append(el("span", "muted", k));
      li.append(el("span", null, v));
      summary.append(li);
    });
    plan.append(summary);

    if (p.status === "pending_approval") {
      plan.append(banner("info", `Waiting for a supervisor's signature. Proposed by ${p.requested_by}.`));
      if (state.role === "supervisor") {
        const actions = el("div", "actions");
        const ok = el("button", "primary", "Sign off the plan");
        ok.type = "button";
        ok.addEventListener("click", () => decide(s.ring_id, "approve", plan));
        const no = el("button", "danger", "Reject");
        no.type = "button";
        no.addEventListener("click", () => decide(s.ring_id, "reject", plan));
        actions.append(ok, no);
        plan.append(actions);
      } else {
        plan.append(el("p", "hint", "Switch to Supervisor in the header to sign this off. The proposer cannot sign their own plan."));
      }
    } else if (p.status === "approved") {
      plan.append(banner("ok", `Signed off by ${p.decided_by} at ${when(p.decided_at)}. The holds can be executed.`));
    } else {
      plan.append(banner("bad", `Rejected by ${p.decided_by} at ${when(p.decided_at)}.`));
    }
  }

  wrap.append(plan);
  return wrap;
}

function banner(kind, text) {
  const b = el("div", `banner ${kind}`);
  b.textContent = text;
  return b;
}

function openPlanForm(container, ringId) {
  const existing = container.querySelector(".plan-form");
  if (existing) {
    existing.remove();
    return;
  }
  const form = el("form", "plan-form");
  const label = el("label", "field", "Legal basis");
  const input = el("input");
  input.type = "text";
  input.placeholder = "e.g. CrPC Sec 102 / NCRP complaint 2026-8841";
  input.required = true;
  input.maxLength = 300;
  form.append(label, input);

  const noteLabel = el("label", "field", "Note for the supervisor");
  const note = el("textarea");
  note.rows = 2;
  note.placeholder = "Optional context";
  note.maxLength = 500;
  form.append(noteLabel, note);

  const actions = el("div", "actions");
  const submit = el("button", "primary", "Send for sign-off");
  submit.type = "submit";
  const cancel = el("button", "ghost", "Cancel");
  cancel.type = "button";
  cancel.addEventListener("click", () => form.remove());
  actions.append(submit, cancel);
  form.append(actions);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    submit.disabled = true;
    try {
      await api(`/api/rings/${ringId}/takedown`, {
        method: "POST",
        body: JSON.stringify({
          legal_basis: input.value.trim(),
          note: note.value.trim(),
          actor: state.role,
        }),
      });
      await refresh();
    } catch (err) {
      submit.disabled = false;
      form.append(banner("bad", err.message));
    }
  });

  container.append(form);
  input.focus();
}

async function decide(ringId, action, container) {
  try {
    await api(`/api/rings/${ringId}/${action}`, {
      method: "POST",
      body: JSON.stringify({ actor: state.role, note: "" }),
    });
    await refresh();
  } catch (err) {
    container.append(banner("bad", err.message));
  }
}

/* ------------------------------------------------------------------ audit */
function auditStrip() {
  const wrap = el("div", "audit");
  wrap.append(el("div", "section-title", "Activity"));
  if (!state.audit.length) {
    wrap.append(el("p", "tiny muted", "Nothing recorded yet in this session."));
    return wrap;
  }
  const ul = el("ul");
  state.audit.slice(0, 6).forEach((a) => {
    const li = document.createElement("li");
    li.append(el("span", "who", a.actor));
    li.append(el("span", null, `${a.action} on ${a.ring_id}`));
    li.append(el("span", "muted", when(a.ts)));
    ul.append(li);
  });
  wrap.append(ul);
  return wrap;
}

/* ------------------------------------------------------------------ state */
async function select(ringId) {
  state.selected = ringId;
  renderList();
  const [detail, audit] = await Promise.all([
    api(`/api/rings/${ringId}`),
    api("/api/audit"),
  ]);
  state.detail = detail;
  state.audit = audit.entries;
  renderDossier();
}

async function refresh() {
  const data = await api("/api/rings");
  state.rings = data.rings;
  state.asOf = data.as_of;
  const audit = await api("/api/audit");
  state.audit = audit.entries;
  if (!state.selected || !state.rings.some((r) => r.ring_id === state.selected)) {
    state.selected = state.rings[0] ? state.rings[0].ring_id : null;
  }
  renderList();
  if (state.selected) {
    state.detail = await api(`/api/rings/${state.selected}`);
    renderDossier();
  }
}

document.querySelectorAll(".role").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".role").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.role = btn.dataset.role;
    if (state.detail) renderDossier();
  });
});

refresh().catch((err) => {
  document.getElementById("dossier").innerHTML = "";
  document.getElementById("dossier").append(banner("bad", err.message));
});
