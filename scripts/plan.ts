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
  /** 当てる前にある物。まだ何もなければ入らない */
  prior_state?: {
    values?: { root_module?: { resources?: { type: string; mode: string }[] } };
  };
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

/** サービスの名前。例: aws_s3_bucket_policy は aws_s3。cloudwatch と ssm は、別のサービスが同じ頭を使うので次の語まで見る */
function service(type: string): string | undefined {
  // 乱数は手元で作るだけで、料金がない。ほかの知らない部品は、そのままの名前で新しいサービスとして扱う
  if (type.startsWith("random_")) return undefined;
  return /^aws_(?:(?:cloudwatch|ssm)_)?[^_]+/.exec(type)?.[0] ?? type;
}

/** この環境でまだ使っていないサービスのうち、新しく使い始めるもの。料金がかかり始めるおそれがある */
export function newServices(plan: Plan): string[] {
  const used = new Set(
    (plan.prior_state?.values?.root_module?.resources ?? [])
      .filter((x) => x.mode === "managed")
      .map((x) => service(x.type)),
  );
  const started = changed(plan)
    .filter((x) => x.change.actions.includes("create"))
    .map((x) => service(x.type))
    .filter((x) => x !== undefined)
    .filter((x) => !used.has(x));
  return [...new Set(started)].sort();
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
