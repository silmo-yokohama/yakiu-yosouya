// 設計: ARC-guards
// AWS の構成を当てる前に、失うと戻せない物を消さないかと、環境の取り違えがないかを見る

interface Change {
  address: string;
  type: string;
  change: {
    actions: string[];
    after: Record<string, unknown> | null;
  };
}
export interface Plan {
  resource_changes?: Change[];
}

/** 消すと中身が戻らない物と、外すと料金がかかり始める物 */
const PROTECTED = [
  "aws_dsql_cluster",
  "aws_s3_bucket",
  "aws_pricingplanmanager_subscription",
  "aws_wafv2_web_acl",
  "aws_cloudfront_distribution",
];

const changed = (plan: Plan) =>
  (plan.resource_changes ?? []).filter(
    ({ change }) => !["no-op", "read"].includes(change.actions.join()),
  );

/** 中身の値は出さない。公開の記録に残るため */
export function planSummary(plan: Plan): string[] {
  const lines = changed(plan).map(
    (x) => `${x.change.actions.join(" と ")}: ${x.address}`,
  );
  return lines.length > 0 ? lines : ["変わるものはない"];
}

export function planProblems(
  plan: Plan,
  place: "stg" | "prod",
  deleting: boolean,
): string[] {
  const problems: string[] = [];
  for (const { address, type, change } of changed(plan)) {
    if (
      !deleting &&
      change.actions.includes("delete") &&
      PROTECTED.includes(type)
    )
      problems.push(`${address} を消すか作り直そうとしている`);
    for (const role of rolesIn(type, change.after))
      if (!String(role).includes(`:role/yakiu-${place}-`))
        problems.push(`${address} が、${place} のものでない役割を使っている`);
  }
  return problems;
}

/** プログラムと時刻の合図が使う役割。権限では断れないので、ここで見る */
function rolesIn(
  type: string,
  after: Record<string, unknown> | null,
): unknown[] {
  if (!after) return [];
  if (type === "aws_lambda_function") return [after.role];
  // 役割の中身は、住所でなく名前で指す
  if (type === "aws_iam_role_policy") return [`:role/${String(after.role)}`];
  if (type === "aws_scheduler_schedule")
    return (after.target as { role_arn?: string }[]).map((x) => x.role_arn);
  return [];
}
