.PHONY: help terraform-init terraform-plan terraform-apply

help:
	@echo 'make terraform-init    Initialise the shared homelab Terraform root'
	@echo 'make terraform-plan    Preview changes to Cloudflare and Gitea'
	@echo 'make terraform-apply   Review the plan and confirm before applying'

terraform-init terraform-plan terraform-apply:
	@bash scripts/homelab-terraform.sh $(@:terraform-%=%)
