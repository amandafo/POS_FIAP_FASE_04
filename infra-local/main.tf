terraform {
  required_version = ">= 1.13.0"
  required_providers {
    helm = { source = "hashicorp/helm", version = "~> 2.17" }
  }
}
locals { root = abspath("${path.module}/..") }
resource "terraform_data" "cluster" {
  triggers_replace = [filesha256("${local.root}/local/kind.yaml")]
  provisioner "local-exec" {
    command = "kind create cluster --name togglemaster-local --config ${local.root}/local/kind.yaml --wait 120s"
  }
  provisioner "local-exec" {
    when    = destroy
    command = "kind delete cluster --name togglemaster-local"
  }
}
provider "helm" {
  kubernetes {
    config_path    = pathexpand("~/.kube/config")
    config_context = "kind-togglemaster-local"
  }
}
resource "helm_release" "argocd" {
  depends_on       = [terraform_data.cluster]
  name             = "argocd"
  namespace        = "argocd"
  create_namespace = true
  repository       = "https://argoproj.github.io/argo-helm"
  chart            = "argo-cd"
  version          = "10.18.0"
  timeout          = 600
  values = [yamlencode({
    configs        = { params = { "server.insecure" = true } }
    dex            = { enabled = false }
    notifications  = { enabled = false }
    applicationSet = { replicas = 0 }
  })]
}
