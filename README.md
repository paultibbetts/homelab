# Homelab

## Homelab Terraform

From the repository root, run `make terraform-init` once and after changing
modules or providers. Use `make terraform-plan` to preview the shared
Cloudflare and Gitea configuration. `make terraform-apply` shows a fresh plan
and asks for confirmation.

The recipes load the existing S3 environment from `external/secrets.sh` when
present. Set `gitea_token` in the ignored `external/terraform.tfvars` alongside
the existing provider variables. Terraform loads this file automatically. If
the variable is absent there, the wrapper also accepts `GITEA_TOKEN_FILE`
or `TF_VAR_gitea_token` from the environment.
