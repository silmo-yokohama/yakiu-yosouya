# 設計: ARC-guards
# 環境の取り違えを、AWS につながずに確かめる。役割の権限では断れない組み合わせのため

mock_provider "aws" {
  mock_data "aws_region" {
    defaults = { region = "ap-northeast-1" }
  }
  mock_data "aws_caller_identity" {
    defaults = { account_id = "aws" }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{}" }
  }
}

mock_provider "aws" {
  alias = "global"
}

mock_provider "random" {}

override_data {
  target = data.aws_iam_role.program["batch"]
  values = { arn = "arn:aws:iam::aws:role/batch" }
}

override_data {
  target = data.aws_iam_role.program["build"]
  values = { arn = "arn:aws:iam::aws:role/build" }
}

override_data {
  target = data.aws_iam_role.program["scheduler"]
  values = { arn = "arn:aws:iam::aws:role/scheduler" }
}

run "staging_uses_only_staging_roles" {
  command = plan

  variables {
    place = "stg"
  }

  assert {
    condition     = alltrue([for role in data.aws_iam_role.program : startswith(role.name, "yakiu-stg-")])
    error_message = "検証環境が、検証環境でない役割を使っている"
  }

  assert {
    condition     = aws_lambda_function.batch.function_name == "yakiu-stg-batch" && aws_lambda_function.batch.environment[0].variables.PLACE == "stg"
    error_message = "検証環境の関数が、検証環境の名前と設定になっていない"
  }

  assert {
    condition     = toset([for name in aws_ssm_parameter.cluster : name.name]) == toset(["/yakiu/stg/cluster-id/stg", "/yakiu/prod/cluster-id/stg"])
    error_message = "検証環境のデータベースの番号を、両方の環境の下に置いていない"
  }

  assert {
    condition     = aws_lambda_function.batch.environment[0].variables.CLUSTER_IDS == "/yakiu/stg/cluster-id/"
    error_message = "検証環境のプログラムに、番号を読む所を正しく渡していない"
  }

  assert {
    condition     = aws_lambda_function.batch.environment[0].variables.CLAUDE_IDS == "/yakiu/stg/claude-ids"
    error_message = "検証環境のプログラムに、Claude API につなぐ番号を読む所を正しく渡していない"
  }

  assert {
    condition     = !contains(keys(aws_s3_bucket.main), "copies")
    error_message = "両方で使うバケットは、本番と一緒に1つだけ作る"
  }

  assert {
    condition     = !contains(keys(aws_lambda_function.batch.environment[0].variables), "COPIES_BUCKET")
    error_message = "検証環境のプログラムに、写しの置き場を渡している"
  }

  assert {
    condition     = aws_lambda_function.batch.environment[0].variables.COPIES_NAME == "/yakiu/stg/copies-bucket" && length(aws_ssm_parameter.copies) == 0
    error_message = "検証環境のプログラムに、写しの置き場の名前を読む所を正しく渡していない"
  }

  assert {
    condition     = toset(one([for rule in data.aws_iam_policy_document.batch.statement : rule.actions if rule.sid == "ReadCopies"])) == toset(["s3:GetObject", "s3:ListBucket"])
    error_message = "検証環境のプログラムが、写しを読むほかのこともできる"
  }

  assert {
    condition     = toset(one([for rule in data.aws_iam_policy_document.batch.statement : rule.resources if rule.sid == "ReadCopies"])) == toset(["arn:aws:s3:::yakiu-shared-copies-*"])
    error_message = "検証環境のプログラムが、写しのほかの置き場も読める"
  }

  assert {
    condition     = one(one([for rule in data.aws_iam_policy_document.batch.statement : rule.condition if rule.sid == "ReadCopies"])).variable == "aws:ResourceAccount"
    error_message = "写しを読む権限が、自分のアカウントの置き場に絞られていない"
  }

  assert {
    condition     = random_password.site.length == 6 && !random_password.site.lower && !random_password.site.special
    error_message = "検証環境の合言葉が、数字6桁でない"
  }
}

run "production_uses_only_production_roles" {
  command = plan

  variables {
    place = "prod"
  }

  assert {
    condition     = alltrue([for role in data.aws_iam_role.program : startswith(role.name, "yakiu-prod-")])
    error_message = "本番が、本番でない役割を使っている"
  }

  assert {
    condition     = aws_lambda_function.batch.environment[0].variables.PLACE == "prod"
    error_message = "本番の関数が、本番の設定になっていない"
  }

  assert {
    condition     = toset([for name in aws_ssm_parameter.cluster : name.name]) == toset(["/yakiu/stg/cluster-id/prod", "/yakiu/prod/cluster-id/prod"])
    error_message = "本番のデータベースの番号を、両方の環境の下に置いていない"
  }

  assert {
    condition     = aws_lambda_function.batch.environment[0].variables.CLUSTER_IDS == "/yakiu/prod/cluster-id/"
    error_message = "本番のプログラムに、番号を読む所を正しく渡していない"
  }

  assert {
    condition     = aws_lambda_function.batch.environment[0].variables.CLAUDE_IDS == "/yakiu/prod/claude-ids"
    error_message = "本番のプログラムに、Claude API につなぐ番号を読む所を正しく渡していない"
  }

  assert {
    condition     = contains(keys(aws_lambda_function.batch.environment[0].variables), "COPIES_BUCKET")
    error_message = "本番のプログラムに、写しの置き場を渡していない"
  }

  assert {
    condition     = one(aws_ssm_parameter.copies).name == "/yakiu/stg/copies-bucket"
    error_message = "写しの置き場の名前を、検証環境が読む所に書いていない"
  }

  assert {
    condition     = random_password.site.length == 16 && random_password.site.lower
    error_message = "本番の合言葉が、英小文字と数字の16文字でない"
  }
}

run "programs_stop_themselves" {
  command = plan

  variables {
    place = "prod"
  }

  assert {
    condition = alltrue([
      for program in [aws_lambda_function.batch, aws_lambda_function.build] :
      program.timeout <= 1800 && program.reserved_concurrent_executions == 1
    ])
    error_message = "PRC-budget のとおり、30分までに打ち切り、同時に動くのを1つにする"
  }

  assert {
    condition     = alltrue([for config in aws_lambda_function_event_invoke_config.program : config.maximum_retry_attempts == 0])
    error_message = "PRC-budget のとおり、失敗しても自動でやり直さない"
  }

  assert {
    condition     = alltrue([for timer in aws_scheduler_schedule.main : timer.state == "DISABLED"])
    error_message = "毎日の更新ができる前に、時刻の合図を入れない"
  }

  assert {
    condition     = aws_dsql_cluster.main.deletion_protection_enabled
    error_message = "データベースを、消せない守りから外さない"
  }
}
