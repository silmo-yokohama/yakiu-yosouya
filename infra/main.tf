# 設計: ARC-overview, ARC-guards

variable "place" {
  description = "stg（検証環境）か prod（本番）"
  type        = string

  validation {
    condition     = contains(local.places, var.place)
    error_message = "place は stg か prod にする。"
  }
}

variable "allow_delete" {
  description = "全部を消すときだけ true にする。消せない守りと、中身のあるバケットの守りを外す"
  type        = bool
  default     = false
}

variable "run_one_at_a_time" {
  description = "同時に動く数を1つにする。アカウントの枠が足りず、AWS に断られるときだけ false にする"
  type        = bool
  default     = true
}

variable "config_mark" {
  description = "この設定の印。入れ替えのワークフローが、当て終えた設定かを見分ける"
  type        = string
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

locals {
  places = ["stg", "prod"]
  name   = "yakiu-${var.place}"
  tags   = { project = "yakiu-yosouya", env = var.place }

  # 知らせの宛先は、ほかと共通の設定が持つ
  alert_topic = "arn:aws:sns:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:yakiu-alerts"
}

# プログラムが使う役割は、ほかと共通の設定が上限つきで作ってある。ここでは中身の権限だけを書く
data "aws_iam_role" "program" {
  for_each = toset(["batch", "build", "scheduler"])
  name     = "${local.name}-${each.key}"
}
