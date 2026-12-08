variable "enabled" {
  description = "Permite instalar os charts somente depois que o EKS estiver disponivel."
  type        = bool
  default     = false
}
variable "argocd_chart_version" {
  type    = string
  default = null
}
variable "external_secrets_chart_version" {
  type    = string
  default = null
}
variable "metrics_server_chart_version" {
  type    = string
  default = null
}
