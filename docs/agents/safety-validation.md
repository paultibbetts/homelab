# Safety and validation

## Sensitive material and live changes

The root [.gitignore](../../.gitignore) ignores `*.shh.yaml` and some other
files; it does not guarantee that all credentials, state, backups or generated
machine configuration are ignored. Avoid printing or copying secret values,
Terraform state or variable files, kubeconfigs, Talos configuration and
backups into logs, documentation or commits. Inspect metadata and references
instead of secret contents where possible.

Some workloads reference Kubernetes Secrets with `secretKeyRef`. The current
manual workflow is for an agent to create a placeholder local secret file with
the `.shh.yaml` suffix; the maintainer fills in the values and applies it at
the appropriate time. Never populate it with real credentials or apply it on
the maintainer's behalf without explicit authorization. See the
[MCP gateway README](../../platform/mcp-gateway/README.md) for a workload-specific
example and rollout caveats. An ignored local secret is not available to Argo CD
from Git. Check the workload's instructions for timing and rotation. Identity
and authentication settings are workload-specific; inspect its chart and README.

Argo CD can prune removed resources and self-heal drift. Changes to generated
Application paths, names, namespaces, PVCs, storage, ingress, authentication,
CRDs or sync policy can affect running services and data after merge. Check
dependencies, migration and recovery plans with the maintainer where needed.
When adding or changing a stateful workload, identify its PVCs, storage class
and mount paths. Preserve existing claims and data unless the change explicitly
requires otherwise. Before proposing a rename, removal or storage change,
explain the expected effect on data and any migration or recovery steps that
need maintainer review. A PVC alone does not establish that backups exist.
Bootstrap's `init.sh` applies resources; Talos scripts, Terraform apply,
manual kubectl operations and service-specific deployment commands can change
live state. Read scripts before use and obtain explicit authorization for live
operations.

When introducing or upgrading CRDs, check how the particular chart and Argo CD
handle their installation, upgrades and ordering. The
[Traefik CRD procedure](../../system/traefik/README.md) and its
[update script](../../hack/update-traefik-crds.sh) show one existing approach,
not a universal pattern. The script updates Helm repository information,
downloads CRDs and rewrites a tracked manifest; read it and review the result
before use.

## Validation choices

- Read the affected workload README for its own checks and prerequisites.
  For example, [LiteLLM](../../apps/litellm/README.md) documents Helm lint and
  rendering for its variants. Helm rendering may need chart dependencies and
  appropriate values; avoid exposing rendered secrets.
- For chart changes, consider `helm lint <chart>` and `helm template <release>
  <chart>` with the same relevant values as the deployment. These are local
  checks, not proof that reconciliation or runtime behavior will succeed.
- For Terraform changes, `terraform fmt -check` in the relevant configuration
  is a local formatting check; validation may require initialized providers and
  backend access. Do not run plan or apply casually against real state.
- Test application code using its own documented tests where present.
- [format-prettier.sh](../../scripts/format-prettier.sh) downloads Prettier
  and rewrites tracked files across the repository; it is not a read-only or
  narrowly scoped check. It skips Helm templates.

These are inspection-based suggestions, not a claim that commands were run or
that a repository-wide CI suite exists. Report prerequisites, failures and
checks not run. `.editorconfig` specifies UTF-8, LF, two-space indentation and
final newlines, with a Makefile exception.
