terraform {
  required_version = ">= 1.5"
  required_providers {
    gitea = {
      source  = "go-gitea/gitea"
      version = "= 0.8.1"
    }
  }
}

resource "gitea_org" "ai" {
  name       = "ai"
  visibility = "private"

  lifecycle {
    prevent_destroy = true
  }
}

resource "gitea_repository" "ai" {
  for_each = {
    brain  = "Shared AI platform, operating principles and runtime adapters"
    agents = "Personal and household assistant definitions"
    skills = "Reusable skills for personal and household assistants"
  }
  username       = gitea_org.ai.name
  name           = each.key
  description    = each.value
  private        = true
  auto_init      = false
  default_branch = "main"

  lifecycle {
    prevent_destroy = true
  }
}
