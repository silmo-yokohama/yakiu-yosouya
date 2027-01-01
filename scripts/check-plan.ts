// 設計: ARC-guards
// 使い方: node scripts/check-plan.ts <terraform show -json の結果> <stg|prod> <apply|delete>
import { readFileSync } from "node:fs";
import { planProblems, planSummary, type Plan } from "./plan.ts";

const [file, place, mode] = process.argv.slice(2);
if (!file || (place !== "stg" && place !== "prod") || !mode)
  throw new Error("使い方: check-plan.ts <ファイル> <stg|prod> <apply|delete>");

const plan = JSON.parse(readFileSync(file, "utf8")) as Plan;
for (const line of planSummary(plan)) console.log(line);
const problems = planProblems(plan, place, mode === "delete");
for (const problem of problems) console.error(`::error::${problem}`);
process.exitCode = problems.length > 0 ? 1 : 0;
