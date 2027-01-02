# 仕様: OVW-promises
# 設計: ARC-services, ARC-pages

locals {
  copies_prefix = "yakiu-shared-copies-"
  # 本番の写しの置き場の名前。名前の終わりは作ったときに決まるので、検証環境の下に書いて渡す
  copies_name = "${local.parameters["stg"]}copies-bucket"

  buckets = merge(
    {
      # 組み立てたページと絵
      site = "${local.name}-site-"
      # 入れ替えるプログラムを渡す所。入れ替えの役割が書けるのは、この名前で始まる所だけ
      code = "${local.name}-site-code-"
      # Python が書き出し、組み立てが読むデータ
      data = "${local.name}-data-"
    },
    # 取得したページの写し。書くのは本番だけなので、本番と一緒に1つだけ作る
    var.place == "prod" ? { copies = local.copies_prefix } : {},
  )
}

resource "aws_s3_bucket" "main" {
  for_each = local.buckets

  bucket_prefix = each.value
  force_destroy = var.allow_delete
}

resource "aws_ssm_parameter" "copies" {
  count = var.place == "prod" ? 1 : 0

  name  = local.copies_name
  type  = "String"
  value = aws_s3_bucket.main["copies"].id
}

resource "aws_s3_bucket_public_access_block" "main" {
  for_each = aws_s3_bucket.main

  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

data "aws_iam_policy_document" "bucket" {
  for_each = aws_s3_bucket.main

  statement {
    sid       = "TlsOnly"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [each.value.arn, "${each.value.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "private" {
  for_each = { for name, bucket in aws_s3_bucket.main : name => bucket.id if name != "site" }

  bucket = each.value
  policy = data.aws_iam_policy_document.bucket[each.key].json

  # バケットの設定を同時に変えると断られることがあるので、順番に当てる
  depends_on = [aws_s3_bucket_public_access_block.main]
}

# 配信に頼るのは、ページのバケットだけにする。まとめて書くと、配信を片付けるときに、ほかのバケットの決まりまで消える
data "aws_iam_policy_document" "site" {
  source_policy_documents = [data.aws_iam_policy_document.bucket["site"].json]

  # 一覧の権限も渡す。ないと、存在しないページが「見つからない」でなく「断られた」になる
  statement {
    sid       = "ReadFromCloudFront"
    actions   = ["s3:GetObject", "s3:ListBucket"]
    resources = [aws_s3_bucket.main["site"].arn, "${aws_s3_bucket.main["site"].arn}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceArn"
      values   = [aws_cloudfront_distribution.site.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "site" {
  bucket = aws_s3_bucket.main["site"].id
  policy = data.aws_iam_policy_document.site.json

  depends_on = [aws_s3_bucket_public_access_block.main]
}

# 前の版へ戻すときは、そのコミットから作り直す。渡し終えたプログラムは残さなくてよい
resource "aws_s3_bucket_lifecycle_configuration" "code" {
  bucket = aws_s3_bucket.main["code"].id

  rule {
    id     = "old-code"
    status = "Enabled"

    # この外に置く構成の印（infra/ci/common.sh の mark_address）は消さない
    filter {
      prefix = "programs/"
    }

    expiration {
      days = 7
    }

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}
