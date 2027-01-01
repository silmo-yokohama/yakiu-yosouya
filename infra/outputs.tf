# 設計: ARC-services
# 公開の記録に出るので、住所と番号を出さない

output "pricing_plan" {
  description = "CloudFront の料金プランと、その状態"
  value       = "${aws_pricingplanmanager_subscription.site.plan_tier} ${aws_pricingplanmanager_subscription.site.status}"
}
