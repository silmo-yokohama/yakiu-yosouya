# 仕様: PRC-budget
# 設計: ARC-services, ARC-guards

locals {
  batch = "${local.name}-batch"
  build = "${local.name}-build"

  # 同時に動く数
  concurrency = var.run_one_at_a_time ? 1 : -1
}

# 最初に置く空のプログラム。本物は、入れ替えのワークフロー（deploy.yml）が入れる
data "archive_file" "empty" {
  type        = "zip"
  output_path = "${path.module}/.terraform/empty.zip"

  source {
    filename = "README"
    content  = "deploy.yml が本物に入れ替える"
  }
}

resource "aws_cloudwatch_log_group" "program" {
  for_each = toset([local.batch, local.build])

  name              = "/aws/lambda/${each.key}"
  retention_in_days = 14
}

# ---- 記録集め、計算、文章 ----

data "aws_iam_policy_document" "batch" {
  statement {
    sid       = "Database"
    actions   = ["dsql:DbConnectAdmin"]
    resources = [aws_dsql_cluster.main.arn]
  }

  statement {
    sid       = "Settings"
    actions   = ["ssm:GetParameter", "ssm:GetParameters"]
    resources = ["arn:aws:ssm:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:parameter${local.parameters[var.place]}*"]
  }

  statement {
    sid       = "Usage"
    actions   = ["cloudwatch:GetMetricStatistics"]
    resources = ["*"]
  }

  statement {
    sid       = "Alerts"
    actions   = ["sns:Publish"]
    resources = [local.alert_topic]
  }

  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.program[local.batch].arn}:*"]
  }

  statement {
    sid     = "Files"
    actions = ["s3:GetObject", "s3:PutObject", "s3:ListBucket"]
    resources = flatten([
      for name, bucket in aws_s3_bucket.main : [bucket.arn, "${bucket.arn}/*"]
      if contains(["data", "copies"], name)
    ])
  }

  # 検証環境は、本番が残した写しを読むだけ。書くのは、共通の設定が持つ役割の上限でも断る
  dynamic "statement" {
    for_each = var.place == "stg" ? ["copies"] : []

    content {
      sid       = "ReadCopies"
      actions   = ["s3:GetObject", "s3:ListBucket"]
      resources = ["arn:aws:s3:::${local.copies_prefix}*"]

      # 同じ名前で始まる、よそのアカウントの置き場には届かせない
      condition {
        test     = "StringEquals"
        variable = "aws:ResourceAccount"
        values   = [data.aws_caller_identity.current.account_id]
      }
    }
  }

  statement {
    sid       = "BuildPages"
    actions   = ["lambda:InvokeFunction"]
    resources = [aws_lambda_function.build.arn]
  }

  # Claude API へ見せる身分証。宛先は Claude API だけ
  statement {
    sid       = "ClaudeApi"
    actions   = ["sts:GetWebIdentityToken"]
    resources = ["*"]

    condition {
      test     = "ForAllValues:StringEquals"
      variable = "sts:IdentityTokenAudience"
      values   = ["https://api.anthropic.com"]
    }
  }
}

resource "aws_iam_role_policy" "batch" {
  name   = "run"
  role   = data.aws_iam_role.program["batch"].name
  policy = data.aws_iam_policy_document.batch.json
}

resource "aws_lambda_function" "batch" {
  function_name = local.batch
  role          = data.aws_iam_role.program["batch"].arn
  runtime       = "python${trimspace(file("${path.module}/../batch/.python-version"))}"
  handler       = "yakiu.jobs.handler.handler"
  filename      = data.archive_file.empty.output_path
  memory_size   = 1024
  timeout       = 1800

  reserved_concurrent_executions = local.concurrency

  environment {
    variables = merge(
      {
        PLACE       = var.place
        ALERT_TOPIC = local.alert_topic
        CLUSTER_IDS = local.cluster_ids[var.place]
        CLAUDE_IDS  = "${local.parameters[var.place]}claude-ids"
      },
      # ページの組み立てに渡すデータを置く所
      { DATA_BUCKET = aws_s3_bucket.main["data"].id },
      # 取得したページの写しを書くのは本番だけ。検証環境には、置き場の名前を読む所を渡す
      var.place == "prod" ? { COPIES_BUCKET = aws_s3_bucket.main["copies"].id } : { COPIES_NAME = local.copies_name },
    )
  }

  lifecycle {
    ignore_changes = [filename, source_code_hash, s3_bucket, s3_key]
  }

  depends_on = [aws_cloudwatch_log_group.program]
}

# ---- ページの組み立て ----

data "aws_iam_policy_document" "build" {
  statement {
    sid       = "Pages"
    actions   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:ListBucket"]
    resources = [aws_s3_bucket.main["site"].arn, "${aws_s3_bucket.main["site"].arn}/*"]
  }

  statement {
    sid       = "Data"
    actions   = ["s3:GetObject", "s3:ListBucket"]
    resources = [aws_s3_bucket.main["data"].arn, "${aws_s3_bucket.main["data"].arn}/*"]
  }

  statement {
    sid       = "Alerts"
    actions   = ["sns:Publish"]
    resources = [local.alert_topic]
  }

  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.program[local.build].arn}:*"]
  }
}

resource "aws_iam_role_policy" "build" {
  name   = "run"
  role   = data.aws_iam_role.program["build"].name
  policy = data.aws_iam_policy_document.build.json
}

resource "aws_lambda_function" "build" {
  function_name = local.build
  role          = data.aws_iam_role.program["build"].arn
  runtime       = "nodejs${trimspace(file("${path.module}/../.nvmrc"))}.x"
  handler       = "infra/build/handler.handler"
  filename      = data.archive_file.empty.output_path
  memory_size   = 2048
  # ふだんは1分かからない。本番の毎日の分が全部上限まで動いても、入れ替えと検証環境の分の無料の枠が残る長さにする
  timeout = 300

  reserved_concurrent_executions = local.concurrency

  environment {
    variables = {
      SITE_BUCKET = aws_s3_bucket.main["site"].id
      DATA_BUCKET = aws_s3_bucket.main["data"].id
      # 当てるときと入れ替えるときに、ワークフローが読む
      CODE_BUCKET = aws_s3_bucket.main["code"].id
    }
  }

  lifecycle {
    ignore_changes = [filename, source_code_hash, s3_bucket, s3_key]
  }

  depends_on = [aws_cloudwatch_log_group.program]
}

# ---- 失敗したとき ----

# 自動でやり直さず、知らせる。プログラムが自分で知らせられない止まり方（打ち切り、メモリ不足）も拾う
resource "aws_lambda_function_event_invoke_config" "program" {
  for_each = {
    batch = aws_lambda_function.batch.function_name
    build = aws_lambda_function.build.function_name
  }

  function_name          = each.value
  maximum_retry_attempts = 0

  destination_config {
    on_failure {
      destination = local.alert_topic
    }
  }

  depends_on = [aws_iam_role_policy.batch, aws_iam_role_policy.build]
}
