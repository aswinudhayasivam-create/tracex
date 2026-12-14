import { readFileSync } from "node:fs";
import { loadModel, score } from "./eval_model.mjs";

const model = loadModel();
const rows = JSON.parse(readFileSync("/tmp/seeded_val.json", "utf8"));
let worst = 0, worstId = "", scoreMismatch = 0;

for (const r of rows) {
  const js = score(model, r.features) / 100;
  const diff = Math.abs(js - r.python_probability);
  if (diff > worst) { worst = diff; worstId = r.account_id; }
  if (Math.round(js * 1000) / 10 !== r.python_score) scoreMismatch++;
}

const caseRows = rows.filter((r) => r.in_case);
console.log(`accounts checked: ${rows.length} (${caseRows.length} of them in case MR-2026-0001)`);
console.log(`max |JS probability - Python probability|: ${worst.toExponential(2)} (${worstId})`);
console.log(`nodes whose displayed score differs after rounding to one decimal: ${scoreMismatch}`);
console.log("\ncase nodes, Python vs JavaScript:");
for (const r of caseRows) {
  const js = score(model, r.features) / 100;
  console.log(`  ${r.account_id}  python ${String(r.python_score).padStart(5)}  js ${(Math.round(js * 1000) / 10).toFixed(1).padStart(5)}`);
}
