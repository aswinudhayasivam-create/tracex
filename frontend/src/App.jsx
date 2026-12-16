import React, { useCallback, useEffect, useState } from "react";
import { TOKEN_KEY, health, login, me } from "./api";
import {
  ApprovalsPage,
  AuditPage,
  CasePage,
  CasesPage,
  ModelCardPage,
  PrePaymentPage,
} from "./pages";

const PAGES = ["cases", "approvals", "prepayment", "audit", "model"];

// Every screen lives in the URL hash, so the back button returns to the case list
// and a single case can be linked to and opened directly.
function readHash() {
  const raw = window.location.hash.replace(/^#\/?/, "");
  const [name, id] = raw.split("/");
  if (name === "case" && id) {
    const caseId = Number(id);
    if (Number.isFinite(caseId)) return { page: "case", caseId };
    return { page: "cases", caseId: null };
  }
  if (PAGES.includes(name)) return { page: name, caseId: null };
  return { page: "cases", caseId: null };
}

function BrandMark() {
  return (
    <div className="flex items-center gap-2.5 select-none">
      <svg
        width="30"
        height="24"
        viewBox="0 0 36 28"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="shrink-0"
        aria-hidden="true"
      >
        <line x1="7" y1="7" x2="18" y2="14" stroke="#38bdf8" strokeWidth="2.2" strokeLinecap="round" />
        <line x1="7" y1="21" x2="18" y2="14" stroke="#38bdf8" strokeWidth="2.2" strokeLinecap="round" />
        <line
          x1="21"
          y1="14"
          x2="29"
          y2="14"
          stroke="#ef4444"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeDasharray="2.5 3.5"
        />
        <circle cx="7" cy="7" r="3.5" fill="#111a2b" stroke="#38bdf8" strokeWidth="2" />
        <circle cx="7" cy="21" r="3.5" fill="#111a2b" stroke="#38bdf8" strokeWidth="2" />
        <circle cx="18" cy="14" r="4" fill="#38bdf8" />
        <circle cx="30" cy="14" r="3.5" fill="#111a2b" stroke="#ef4444" strokeWidth="2" />
      </svg>
      <div className="flex min-w-0 items-center gap-2">
        <span className="truncate text-base font-bold tracking-tight text-[#e6edf7]">
          TraceGuard
        </span>
        <span className="hidden shrink-0 rounded border border-[#1e2a3f] bg-[#0b1220] px-1.5 py-0.5 text-xs font-medium uppercase tracking-wider text-[#8ba0bd] sm:inline">
          Fraud Ops
        </span>
      </div>
    </div>
  );
}

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY) || "");
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(Boolean(localStorage.getItem(TOKEN_KEY)));
  const [page, setPage] = useState(() => readHash().page);
  const [selectedCaseId, setSelectedCaseId] = useState(() => readHash().caseId);
  const [notice, setNotice] = useState("");

  const [email, setEmail] = useState("analyst@traceguard.demo");
  const [password, setPassword] = useState("TraceGuard#2026");
  const [loginError, setLoginError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const go = useCallback((nextPage, caseId = null) => {
    setPage(nextPage);
    setSelectedCaseId(caseId);
    const target =
      nextPage === "case" && caseId !== null ? `#/case/${caseId}` : `#/${nextPage}`;
    if (window.location.hash !== target) {
      window.history.pushState(null, "", target);
    }
  }, []);

  useEffect(() => {
    const onHistory = () => {
      const next = readHash();
      setPage(next.page);
      setSelectedCaseId(next.caseId);
    };
    window.addEventListener("hashchange", onHistory);
    window.addEventListener("popstate", onHistory);
    return () => {
      window.removeEventListener("hashchange", onHistory);
      window.removeEventListener("popstate", onHistory);
    };
  }, []);

  useEffect(() => {
    let active = true;
    health()
      .then((res) => {
        if (active && res?.notice) setNotice(res.notice);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!token) {
      setUser(null);
      setAuthLoading(false);
      return;
    }
    let active = true;
    setAuthLoading(true);
    me()
      .then((profile) => {
        if (active) {
          setUser(profile);
          setAuthLoading(false);
        }
      })
      .catch(() => {
        if (active) {
          localStorage.removeItem(TOKEN_KEY);
          setToken("");
          setUser(null);
          setAuthLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [token]);

  async function handleLogin(e) {
    e.preventDefault();
    setLoginError("");
    setSubmitting(true);
    try {
      const res = await login(email.trim(), password);
      localStorage.setItem(TOKEN_KEY, res.access_token);
      setToken(res.access_token);
      const profile = await me();
      setUser(profile);
      go("cases");
    } catch (err) {
      setLoginError(err.message || "Sign in failed");
    } finally {
      setSubmitting(false);
    }
  }

  function handleSignOut() {
    localStorage.removeItem(TOKEN_KEY);
    setToken("");
    setUser(null);
    go("cases");
  }

  function openCase(id) {
    go("case", id);
  }

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#0b1220] text-sm text-[#8ba0bd]">
        Checking session…
      </div>
    );
  }

  if (!token || !user) {
    return (
      <div className="flex min-h-screen flex-col justify-between bg-[#0b1220] px-4 py-8">
        <div className="mx-auto my-auto w-full max-w-md">
          <div className="mb-6 flex justify-center">
            <BrandMark />
          </div>
          <div className="card p-6">
            <h1 className="text-lg font-semibold text-[#e6edf7]">Sign in to Fraud Operations</h1>
            <p className="mt-1 text-xs text-[#8ba0bd]">
              Trace reported scam payments and review proportional account actions.
            </p>
            <form onSubmit={handleLogin} className="mt-5 space-y-4">
              <div>
                <label className="label" htmlFor="login-email">
                  Email
                </label>
                <input
                  id="login-email"
                  type="email"
                  className="input"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="label" htmlFor="login-password">
                  Password
                </label>
                <input
                  id="login-password"
                  type="password"
                  className="input"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>
              {loginError && (
                <p className="rounded-lg border border-[#ef4444]/40 bg-[#ef4444]/10 px-3 py-2 text-xs text-[#fca5a5]">
                  {loginError}
                </p>
              )}
              <button type="submit" className="btn-primary w-full" disabled={submitting}>
                {submitting ? "Signing in…" : "Sign in"}
              </button>
            </form>
            <div className="mt-5 border-t border-[#1e2a3f] pt-4 text-xs leading-relaxed text-[#8ba0bd]">
              <p className="font-medium text-[#e6edf7]">Demo accounts (password: TraceGuard#2026)</p>
              <p className="mt-1">
                analyst@traceguard.demo · supervisor@traceguard.demo · viewer@traceguard.demo ·
                admin@traceguard.demo
              </p>
            </div>
          </div>
        </div>
        <footer className="mt-8 space-y-1 text-center text-xs text-[#8ba0bd]">
          {notice && <p>{notice}</p>}
          <p>
            <a
              className="underline decoration-[#1e2a3f] underline-offset-2 hover:text-[#e6edf7]"
              href="https://tracex-radar.onrender.com"
            >
              Open the ring radar demo &rarr;
            </a>
          </p>
        </footer>
      </div>
    );
  }

  const role = user.role;
  const navItems = [
    { key: "cases", label: "Cases", visible: true },
    {
      key: "approvals",
      label: "Approvals",
      visible: role === "supervisor" || role === "admin",
    },
    { key: "prepayment", label: "Pre-Payment Check", visible: true },
    { key: "audit", label: "Audit log", visible: role !== "analyst" },
    { key: "model", label: "Model card", visible: true },
  ].filter((item) => item.visible);

  return (
    <div className="flex min-h-screen flex-col bg-[#0b1220] text-[#e6edf7]">
      <header className="sticky top-0 z-20 border-b border-[#1e2a3f] bg-[#111a2b]/95 backdrop-blur">
        <div className="flex min-h-14 flex-wrap items-center justify-between gap-x-3 gap-y-1 px-3 py-2 sm:px-5">
          <button
            type="button"
            onClick={() => go("cases")}
            className="min-w-0 text-left focus:outline-none"
          >
            <BrandMark />
          </button>
          <div className="flex min-w-0 items-center gap-2 sm:gap-3">
            <span className="hidden truncate text-sm font-medium text-[#e6edf7] sm:inline">
              {user.name}
            </span>
            <span className="chip shrink-0 uppercase tracking-wider text-[#38bdf8]">{role}</span>
            <button
              type="button"
              onClick={handleSignOut}
              className="btn-ghost shrink-0 whitespace-nowrap text-xs"
            >
              Sign out
            </button>
          </div>
        </div>

        <nav
          aria-label="Sections"
          className="flex gap-1.5 overflow-x-auto border-t border-[#1e2a3f] px-3 py-2 lg:hidden"
        >
          {navItems.map((item) => {
            const active = page === item.key || (item.key === "cases" && page === "case");
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => go(item.key)}
                className={`shrink-0 whitespace-nowrap rounded-full border px-3.5 py-2.5 text-xs font-medium transition-colors ${
                  active
                    ? "border-[#38bdf8]/30 bg-[#38bdf8]/15 text-[#38bdf8]"
                    : "border-[#1e2a3f] text-[#8ba0bd]"
                }`}
              >
                {item.label}
              </button>
            );
          })}
        </nav>
      </header>

      <div className="flex flex-1">
        <aside className="hidden w-52 shrink-0 border-r border-[#1e2a3f] bg-[#111a2b]/60 p-3 lg:block">
          <nav className="space-y-1">
            {navItems.map((item) => {
              const active =
                page === item.key || (item.key === "cases" && page === "case");
              return (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => go(item.key)}
                  className={`flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors ${
                    active
                      ? "bg-[#38bdf8]/15 text-[#38bdf8] border border-[#38bdf8]/30"
                      : "text-[#8ba0bd] hover:bg-[#1e2a3f]/50 hover:text-[#e6edf7]"
                  }`}
                >
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </aside>

        <main className="min-w-0 flex-1 p-3 sm:p-5">
          {page === "cases" && <CasesPage onOpenCase={openCase} user={user} />}
          {page === "case" && selectedCaseId !== null && (
            <CasePage
              caseId={selectedCaseId}
              user={user}
              onBack={() => go("cases")}
            />
          )}
          {page === "approvals" && <ApprovalsPage />}
          {page === "prepayment" && <PrePaymentPage />}
          {page === "audit" && <AuditPage />}
          {page === "model" && <ModelCardPage />}
        </main>
      </div>

      <footer className="border-t border-[#1e2a3f] bg-[#111a2b]/60 px-5 py-2.5 text-center text-xs text-[#8ba0bd]">
        {notice && <span className="mr-2">{notice}</span>}
        <a
          className="whitespace-nowrap underline decoration-[#1e2a3f] underline-offset-2 hover:text-[#e6edf7]"
          href="https://tracex-radar.onrender.com"
        >
          Ring radar demo &rarr;
        </a>
      </footer>
    </div>
  );
}
