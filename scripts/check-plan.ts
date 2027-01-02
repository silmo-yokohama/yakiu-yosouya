// 設計: ARC-guards
// 使い方: node scripts/check-plan.ts <terraform show -json の結果> <stg|prod> <look|apply|delete>
// look は見るだけ。新しいサービスを使い始めるなら、その名前を GITHUB_OUTPUT の services に書く。
// apply は、承認の済んだサービス（APPROVED_SERVICES）のほかに、新しいサービスを使い始める変更を止める
import { appendFileSync, readFileSync } from "node:fs";
import { newServices, planProblems, planSummary, type Plan } from "./plan.ts";

const [file, place, mode] = process.argv.slice(2);
if (
  !file ||
  (place !== "stg" && place !== "prod") ||
  (mode !== "look" && mode !== "apply" && mode !== "delete")
)
  throw new Error(
    "使い方: check-plan.ts <ファイル> <stg|prod> <look|apply|delete>",
  );

const plan = JSON.parse(readFileSync(file, "utf8")) as Plan;
for (const line of planSummary(plan)) console.log(line);
const problems = planProblems(plan, place, mode === "delete");

const approved =
  mode === "apply" ? (process.env.APPROVED_SERVICES ?? "").split(" ") : [];
const started =
  mode === "delete"
    ? []
    : newServices(plan).filter((name) => !approved.includes(name));
if (started.length > 0) {
  const names = `${place} で新しく使い始めるサービス: ${started.join("、")}`;
  if (mode === "look") {
    console.log(`::notice::${names}。SilMo さんの承認を待つ`);
    if (process.env.GITHUB_OUTPUT)
      appendFileSync(
        process.env.GITHUB_OUTPUT,
        `services=${started.join(" ")}\n`,
      );
  } else {
    problems.push(
      `${names}。今の回で承認したものに入っていないので当てない。Infra を main から動かし直す`,
    );
  }
}

for (const problem of problems) console.error(`::error::${problem}`);
process.exitCode = problems.length > 0 ? 1 : 0;
