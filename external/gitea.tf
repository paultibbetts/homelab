variable "gitea_token" {
  type      = string
  sensitive = true
}

provider "gitea" {
  base_url = "https://gitea.cloud.paultibbetts.uk"
  token    = var.gitea_token
}

module "gitea_ai" {
  source = "../internal/gitea/ai"
}
