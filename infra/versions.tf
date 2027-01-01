# 設計: ARC-overview, ARC-guards
# AWS の一式。検証環境と本番を、同じファイルから作る。当てるのは .github/workflows/infra.yml だけ

terraform {
  # 使う版は .github/terraform/Dockerfile が決める
  required_version = "~> 1.17"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.75.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "2.8.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "3.9.0"
    }
  }

  # 控えの置き場の名前は公開しないので、当てるときに渡す
  backend "s3" {
    region       = "ap-northeast-1"
    encrypt      = true
    use_lockfile = true
  }
}

provider "aws" {
  region = "ap-northeast-1"

  default_tags {
    tags = local.tags
  }
}

# CloudFront につなぐ守り（WAF）と料金プランは、この地域にしか置けない
provider "aws" {
  alias  = "global"
  region = "us-east-1"

  default_tags {
    tags = local.tags
  }
}
