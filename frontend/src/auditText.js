// Audit rows carry a machine payload in their detail column. Nobody should have to
// read raw JSON on a phone, so every audit entry is rendered as a sentence, with the
// payload kept one tap away.

const ACTION_WORDS = {
  monitor: "keep at monitor",
  verify: "verify the holder",
  escalate: "escalate to the fraud cell",
  hold: "place a hold request",
  approved: "approved",
  rejected: "rejected",
};

function humanKey(key) {
  return key.replace(/_/g, " ");
}

function parse(detail) {
  if (!detail) return null;
  if (typeof detail === "object") return detail;
  try {
    const parsed = JSON.parse(detail);
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

export function isJsonDetail(detail) {
  return parse(detail) !== null;
}

/** A sentence a person would say, built from the payload's own fields. */
export function describeDetail(detail, holderFor = () => null) {
  const obj = parse(detail);
  if (!obj) return typeof detail === "string" ? detail : "";

  const acc = obj.account_id || obj.payee_account_id || null;
  const holder = acc ? holderFor(acc) : null;
  const subject = acc ? `${acc}${holder ? ` (${holder})` : ""}` : null;

  const parts = [];
  const action = obj.chosen_action || obj.action;
  if (action) {
    const words = ACTION_WORDS[String(action).toLowerCase()] || humanKey(String(action));
    parts.push(subject ? `${words} on ${subject}` : words);
  } else if (subject) {
    parts.push(`on ${subject}`);
  }

  if (obj.amount !== undefined && obj.amount !== null) {
    parts.push(`amount ${Number(obj.amount).toLocaleString("en-IN")}`);
  }
  if (obj.status) parts.push(String(obj.status));
  if (obj.legal_basis) parts.push(`legal basis recorded: ${obj.legal_basis}`);
  if (obj.note) parts.push(String(obj.note));

  if (parts.length === 0) {
    parts.push(
      Object.entries(obj)
        .map(([k, v]) => `${humanKey(k)}: ${v}`)
        .join(", "),
    );
  }

  const sentence = parts.join(" \u00b7 ");
  return sentence.charAt(0).toUpperCase() + sentence.slice(1);
}

/** The payload, kept for anyone who wants the machine record. */
export function rawDetail(detail) {
  if (detail === undefined || detail === null) return "";
  if (typeof detail === "string") return detail;
  try {
    return JSON.stringify(detail, null, 2);
  } catch {
    return String(detail);
  }
}
