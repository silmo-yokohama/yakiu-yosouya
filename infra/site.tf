# 仕様: SCR-common, OVW-promises
# 設計: ARC-pages, ARC-services, ARC-guards

# ---- 合言葉 ----

# 検証環境は数字6桁。スマホで打ちやすくし、通りすがりの目と検索から隠すだけ。総当たりには耐えない
# 本番は英小文字と数字で16文字
resource "random_password" "site" {
  length  = var.place == "stg" ? 6 : 16
  lower   = var.place != "stg"
  upper   = false
  special = false

  # 合言葉を入れ替えるときは、この数を1つ増やす。両方の環境で変わり、検証環境の分はメールで届く（infra/ci/mail-site.sh）
  keepers = { version = 1 }
}

resource "aws_ssm_parameter" "password" {
  name  = "${local.parameters[var.place]}site-password"
  type  = "SecureString"
  value = random_password.site.result
}

resource "aws_ssm_parameter" "url" {
  name  = "${local.parameters[var.place]}site-url"
  type  = "String"
  value = "https://${aws_cloudfront_distribution.site.domain_name}/"
}

# ---- 配信 ----

resource "aws_cloudfront_function" "viewer_request" {
  name    = "${local.name}-viewer-request"
  runtime = "cloudfront-js-2.0"
  publish = true
  code    = replace(file("${path.module}/edge/viewer-request.js"), "__PASSWORD_SHA256__", sha256(random_password.site.result))
}

resource "aws_cloudfront_origin_access_control" "site" {
  name                              = "${local.name}-site"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

# 無料プランで使えるのは、AWS が用意した決まりだけ
data "aws_cloudfront_cache_policy" "optimized" {
  name = "Managed-CachingOptimized"
}

data "aws_cloudfront_response_headers_policy" "security" {
  name = "Managed-SecurityHeadersPolicy"
}

resource "aws_cloudfront_distribution" "site" {
  enabled             = true
  comment             = local.name
  default_root_object = "index.html"
  http_version        = "http2and3"
  is_ipv6_enabled     = true
  web_acl_id          = aws_wafv2_web_acl.site.arn

  origin {
    origin_id                = "site"
    domain_name              = aws_s3_bucket.main["site"].bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.site.id
  }

  default_cache_behavior {
    target_origin_id           = "site"
    viewer_protocol_policy     = "redirect-to-https"
    allowed_methods            = ["GET", "HEAD"]
    cached_methods             = ["GET", "HEAD"]
    compress                   = true
    cache_policy_id            = data.aws_cloudfront_cache_policy.optimized.id
    response_headers_policy_id = data.aws_cloudfront_response_headers_policy.security.id

    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.viewer_request.arn
    }
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }
}

# ---- 守りと料金プラン ----

# 無料プランに入るのに要る。プランの外では月5ドル以上かかるので、プランと一緒に作り、一緒に消す
resource "aws_wafv2_web_acl" "site" {
  provider = aws.global

  name  = "${local.name}-site"
  scope = "CLOUDFRONT"

  default_action {
    allow {}
  }

  # 1つの住所から5分に2,000回を超えたら断る。合言葉の総当たりも、ここで遅くする
  rule {
    name     = "too-many-requests"
    priority = 1

    action {
      block {}
    }

    statement {
      rate_based_statement {
        limit              = 2000
        aggregate_key_type = "IP"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = false
      metric_name                = "too-many-requests"
      sampled_requests_enabled   = false
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = false
    metric_name                = "site"
    sampled_requests_enabled   = false
  }
}

resource "aws_pricingplanmanager_subscription" "site" {
  provider = aws.global

  plan_family   = "CloudFront"
  plan_tier     = "FREE"
  resource_arns = [aws_cloudfront_distribution.site.arn, aws_wafv2_web_acl.site.arn]
}
