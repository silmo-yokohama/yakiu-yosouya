// 設計: ARC-guards
import { describe, expect, it } from "vitest";
import { planProblems, planSummary, type Plan } from "./plan.ts";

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
