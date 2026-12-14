export const TOKEN_KEY = "traceguard_token";

async function request(path, options = {}) {
  const token = localStorage.getItem(TOKEN_KEY);
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };

  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(path, {
    ...options,
    headers,
  });

  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!response.ok) {
    const message =
      (data && typeof data.detail === "string" && data.detail) ||
      (data && Array.isArray(data.detail) && data.detail.map((d) => d.msg).join(", ")) ||
      `Request failed (${response.status})`;
    const err = new Error(message);
    err.status = response.status;
    throw err;
  }

  return data;
}

export function login(email, password) {
  return request("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function me() {
  return request("/api/auth/me");
}

export function listCases() {
  return request("/api/cases");
}

export function createCase(payload) {
  return request("/api/cases", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getCase(id) {
  return request(`/api/cases/${encodeURIComponent(id)}`);
}

export function decide(caseId, payload) {
  return request(`/api/cases/${encodeURIComponent(caseId)}/decisions`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function pendingApprovals() {
  return request("/api/approvals");
}

export function decideApproval(id, action, note = "", legalBasis = "") {
  const verb = action === "reject" ? "reject" : "approve";
  return request(`/api/approvals/${encodeURIComponent(id)}/${verb}`, {
    method: "POST",
    body: JSON.stringify({ note, legal_basis: legalBasis }),
  });
}

export function auditLog(params = {}) {
  const search = new URLSearchParams();
  if (params.case_id !== undefined && params.case_id !== null && params.case_id !== "") {
    search.set("case_id", String(params.case_id));
  }
  if (params.limit !== undefined && params.limit !== null && params.limit !== "") {
    search.set("limit", String(params.limit));
  }
  const qs = search.toString();
  return request(`/api/audit${qs ? `?${qs}` : ""}`);
}

export function prePaymentCheck(payload) {
  return request("/api/prepayment/check", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function modelCard() {
  return request("/api/model-card");
}

export function health() {
  return request("/api/health");
}
