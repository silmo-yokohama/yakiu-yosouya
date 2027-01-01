# 仕様: PRC-morning, PRC-results
# 設計: ARC-overview

locals {
  # 日本の時刻。朝は11時に出し終えるための仮の時刻で、T8 でかかる長さを測って決める
  timers = {
    morning = "cron(30 10 * * ? *)"
    day     = "cron(0 18 * * ? *)"
    night   = "cron(0 22 * * ? *)"
    late    = "cron(0 23 * * ? *)"
  }
}

data "aws_iam_policy_document" "scheduler" {
  statement {
    actions   = ["lambda:InvokeFunction"]
    resources = [aws_lambda_function.batch.arn]
  }
}

resource "aws_iam_role_policy" "scheduler" {
  name   = "run"
  role   = data.aws_iam_role.program["scheduler"].name
  policy = data.aws_iam_policy_document.scheduler.json
}

resource "aws_scheduler_schedule" "main" {
  for_each = local.timers

  name                         = "${local.name}-${each.key}"
  schedule_expression          = each.value
  schedule_expression_timezone = "Asia/Tokyo"
  # 毎日の更新を作る T8 で、本番だけを入れる。検証環境はずっと切っておく
  state = "DISABLED"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.batch.arn
    role_arn = data.aws_iam_role.program["scheduler"].arn
    input    = jsonencode({ job = each.key })

    retry_policy {
      maximum_event_age_in_seconds = 300
      maximum_retry_attempts       = 0
    }
  }
}
