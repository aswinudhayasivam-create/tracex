import { readFileSync } from "node:fs";
import { loadModel, score } from "./eval_model.mjs";
const model = loadModel();
const { rows, preds } = JSON.parse(readFileSync("/tmp/val.json", "utf8"));
let worst = 0;
rows.forEach((row, i) => { worst = Math.max(worst, Math.abs(score(model, row) / 100 - preds[i])); });
console.log("trees:", model.tree_count, "| max abs diff JS vs Python:", worst.toExponential(3));
