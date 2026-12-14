// Evaluates the exported TraceGuard tree ensemble. Same trees as the Python build,
// same splits, same scores. Nothing is retrained here.
//
// Two details make it match xgboost exactly:
//  - xgboost stores features and thresholds as float32, so both sides of every
//    comparison go through Math.fround. Without it, a value that sits exactly on a
//    threshold (retention_ratio 0.0216 against 0.0216000006) takes the wrong branch.
//  - a missing feature follows the node's "missing" child, which is what the dump's
//    missing field records.
import { readFileSync } from "node:fs";

export function loadModel(path = new URL("./model_export.json", import.meta.url)) {
  return JSON.parse(readFileSync(path, "utf8"));
}

function leafFor(tree, row) {
  let node = tree;
  while (node.leaf === undefined) {
    const raw = row[node.split];
    const missing = raw === undefined || raw === null || Number.isNaN(raw);
    let goLeft;
    if (missing) {
      goLeft = node.missing === node.yes;
    } else {
      goLeft = Math.fround(Number(raw)) < Math.fround(node.split_condition);
    }
    const next = goLeft ? node.yes : node.no;
    node = node.children.find((c) => c.nodeid === next);
    if (!node) throw new Error("bad tree node " + next);
  }
  return node.leaf;
}

export function margin(model, row) {
  let m = model.base_score_margin;
  for (const tree of model.trees) m += leafFor(tree, row);
  return m;
}

export function score(model, row) {
  return (1 / (1 + Math.exp(-margin(model, row)))) * 100;
}
