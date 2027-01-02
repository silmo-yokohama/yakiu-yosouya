// 設計: ARC-guards
import { describe, expect, it } from "vitest";
import { newServices, planProblems, planSummary, type Plan } from "./plan.ts";

const plan = (
  type: string,
  actions: string[],
  after: Record<string, unknown> | null = {},
): Plan => ({
  resource_changes: [
    { address: `${type}.x`, type, change: { actions, after } },
  ],
});
const role = (name: string) => `arn:aws:iam::example:role/${name}`;

describe("planProblems", () => {
  it.each([["delete"], ["delete", "create"], ["create", "delete"]])(
    "データベースを消す、作り直す変更を止める（%s）",
    (...actions) => {
      expect(
        planProblems(plan("aws_dsql_cluster", actions), "prod", false),
      ).toHaveLength(1);
    },
  );

  it("全部を消すと決めたときは、消せる", () => {
    expect(
      planProblems(plan("aws_dsql_cluster", ["delete"], null), "stg", true),
    ).toEqual([]);
  });

  it("中身をなくさない物は、作り直してよい", () => {
    expect(
      planProblems(
        plan("aws_cloudfront_function", ["delete", "create"]),
        "prod",
        false,
      ),
    ).toEqual([]);
  });

  it("検証環境の関数に、本番の役割を付けさせない", () => {
    const wrong = plan("aws_lambda_function", ["update"], {
      role: role("yakiu-prod-batch"),
    });
    expect(planProblems(wrong, "stg", false)).toHaveLength(1);
    expect(planProblems(wrong, "prod", false)).toEqual([]);
  });

  it("役割が分からないままなら止める", () => {
    expect(
      planProblems(plan("aws_lambda_function", ["create"]), "stg", false),
    ).toHaveLength(1);
  });

  it("検証環境の設定で、本番の役割の中身を書き換えさせない", () => {
    const wrong = plan("aws_iam_role_policy", ["update"], {
      role: "yakiu-prod-batch",
    });
    expect(planProblems(wrong, "stg", false)).toHaveLength(1);
    expect(planProblems(wrong, "prod", false)).toEqual([]);
  });

  it("時刻の合図の役割も見る", () => {
    const wrong = plan("aws_scheduler_schedule", ["create"], {
      target: [{ role_arn: role("yakiu-prod-scheduler") }],
    });
    expect(planProblems(wrong, "stg", false)).toHaveLength(1);
  });
});

describe("newServices", () => {
  const having = (type: string, mode = "managed") => ({
    prior_state: { values: { root_module: { resources: [{ type, mode }] } } },
  });

  it("まだ使っていないサービスを作る変更を見つける", () => {
    expect(
      newServices({
        ...plan("aws_nat_gateway", ["create"]),
        ...having("aws_s3_bucket"),
      }),
    ).toEqual(["aws_nat"]);
  });

  it("何もない環境では、全部を新しいと見る", () => {
    expect(newServices(plan("aws_s3_bucket", ["create"]))).toEqual(["aws_s3"]);
  });

  it("もう使っているサービスに足す物は、新しいと見ない", () => {
    expect(
      newServices({
        ...plan("aws_s3_bucket_policy", ["create"]),
        ...having("aws_s3_bucket"),
      }),
    ).toEqual([]);
  });

  it("読むだけの物は、使っていることに数えない", () => {
    expect(
      newServices({
        ...plan("aws_route53_record", ["create"]),
        ...having("aws_route53_zone", "data"),
      }),
    ).toEqual(["aws_route53"]);
  });

  it.each([["update"], ["delete"], ["no-op"]])(
    "作らない変更（%s）は見ない",
    (action) => {
      expect(newServices(plan("aws_s3_bucket", [action]))).toEqual([]);
    },
  );

  it("同じ頭を使う別のサービスを、分けて見る", () => {
    expect(
      newServices({
        ...plan("aws_cloudwatch_event_rule", ["create"]),
        ...having("aws_cloudwatch_log_group"),
      }),
    ).toEqual(["aws_cloudwatch_event"]);
  });

  it("乱数は見ず、知らない部品は新しいと見る", () => {
    expect(newServices(plan("random_password", ["create"]))).toEqual([]);
    expect(newServices(plan("terraform_data", ["create"]))).toEqual([
      "terraform_data",
    ]);
  });
});

describe("planSummary", () => {
  it("変わる物の名前だけを出す", () => {
    expect(
      planSummary(plan("aws_ssm_parameter", ["create"], { value: "secret" })),
    ).toEqual(["create: aws_ssm_parameter.x"]);
  });

  it("変わらない物と、読むだけの物は出さない", () => {
    expect(planSummary(plan("aws_s3_bucket", ["no-op"]))).toEqual([
      "変わるものはない",
    ]);
  });
});
