# 仕様: PRC-budget
# 設計: ARC-services, ARC-guards

resource "aws_dsql_cluster" "main" {
  deletion_protection_enabled = !var.allow_delete
  tags                        = { Name = local.name }
}

locals {
  # 環境の名前を後ろに足すと、その環境のデータベースの番号を置く所になる
  cluster_ids = { for place in local.places : place => "${local.parameters[place]}cluster-id/" }
}

# 使った量は、本番と検証環境を足して見る。プログラムは自分の側の名前しか読めないので、両方の名前の下に書く
resource "aws_ssm_parameter" "cluster" {
  for_each = toset(local.places)

  name  = "${local.cluster_ids[each.key]}${var.place}"
  type  = "String"
  value = aws_dsql_cluster.main.identifier
}
