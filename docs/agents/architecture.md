# Architecture and patterns

This is a map of repository evidence, not an inventory of live resources.
Inspect the relevant sources and Git history before relying on an example.

## Layers and reconciliation

| Path | Observed role |
| --- | --- |
| `metal/` | Talos machine configuration, patches, image notes and operational scripts. Some files are sensitive or generated. |
| `bootstrap/` | Argo CD seed chart, root ApplicationSets and dev root. See [bootstrap README](../../bootstrap/README.md) and [init.sh](../../bootstrap/init.sh). |
| `system/` | Core infrastructure services that make the homelab operate, including networking, storage, certificate management, and the collection and storage of monitoring data. |
| `config/` | Local settings and resources for services that must already be installed, usually from `system/`; also includes static storage resources. |
| `platform/` | Tools and shared capabilities that help developers and operators build, understand and work with the homelab and its applications. |
| `apps/` | Application deployments, predominantly Helm charts, and some application-specific code. |
| `dev/` | Development applications and preview specifications; see [dev README](../../dev/README.md). |
| `charts/` | Reusable charts, including [web-app](../../charts/web-app/README.md). |
| `external/` | Terraform for external services, currently including a Cloudflare module. |
| `scripts/`, `hack/` | Repository utilities and helpers. |

Classify services by their primary responsibility. For example, monitoring
collection belongs in `system/`, while Grafana belongs in `platform/` because
it provides access to that data. Some services span both roles; document the
reason for their placement where it is not obvious.

The `config/` stack follows `system/` in the configured sync waves. For example,
`system/traefik/` installs and configures Traefik via its chart, while
`config/traefik/` adds local resources on top. These additions need not be chart
values: they can be custom resources or access configuration for the installed
service. Inspect both sides and their dependencies when changing a system service.

[Cluster values](../../bootstrap/cluster/values.yaml) select the Git repository,
`main` revision and bootstrap, system, config, platform and apps stacks.
[stack.yaml](../../bootstrap/cluster/templates/stack.yaml) generates an
Application for each matching immediate directory, with automated sync, prune
and self-heal. `config` applications receive a `config-` prefix; most other
names and destination namespaces derive from directory names. Bootstrap uses
the `argocd` namespace. Homepage has a separate generator. Check the templates
for exceptions and sync options before renaming, moving or deleting paths.
The configured Git source is the desired state for these Applications; local
files and live cluster state may differ.

The dev root defines a separate Argo CD project and ApplicationSets, targeting
the same in-cluster API. Preview specs generate `preview-` Applications; the
`web-app` preset uses the shared chart. This establishes a workload separation,
not evidence of a separate physical cluster. See the
[preview generator](../../dev/root/applicationset-previews.yaml) and
[dev root application](../../bootstrap/dev-root/templates/application.yaml).

[metal image notes](../../metal/image/README.md) describe an ARM64 Talos image;
[external/main.tf](../../external/main.tf) and
[external/versions.tf](../../external/versions.tf) describe external Terraform
and its backend. Do not assume Terraform manages Talos or Kubernetes resources.
The old root guide's claims that `metal/` is exclusively Proxmox Terraform and
`bootstrap/` is Ansible do not match these files.

## Starting points

- Developer previews: developers can deploy work in progress so they and others
  can try it and provide feedback. See the [dev README](../../dev/README.md),
  [preview generator](../../dev/root/applicationset-previews.yaml), and
  [web-app chart](../../charts/web-app/README.md).
- Application using an upstream chart: `apps/opengist/` wraps a dependency
  with values and a local IngressRoute; `apps/penpot/` adds more local resources.
- Application using local Kubernetes manifests in a Helm chart: `apps/grocy/`
  is a compact structural example; its `latest` image tag is not a version
  pin. `apps/komga/` shows more settings exposed through values, alongside
  workload-specific constants and storage. [LiteLLM](../../apps/litellm/README.md)
  is a more specialized example with values and operational notes.
- One example of the system and config split: `system/traefik/` and
  `config/traefik/`.

For applications, prefer an appropriate existing Helm chart when practical,
using values and adding local resources where needed. This is a preference,
not a rule: where a suitable chart is unavailable or does not fit, local
Kubernetes manifests can be packaged in a Helm chart. `apps/kavita/` also has
raw manifests. Some applications are trials and may be removed, so assess the
example's fit and dependencies before copying it. `*.shh.yaml` is ignored and
workload-specific secret handling varies.

Use these examples to find relevant techniques, not as templates to copy in
full. Exposing more settings through values does not by itself make a chart
more suitable; choose the configuration the service actually needs. Consider a
specific image version for predictable updates, rather than copying a `latest`
tag without review. [Renovate configuration](../../renovate.json) includes
managers for Helm values and Kubernetes YAML and requests Docker digest pinning;
it can monitor recognized dependencies, but coverage depends on how each
dependency is declared. Check the configuration and update history rather than
assuming every image or chart is detected. Match probes, storage, security, ingress and documentation
to the workload. Document operational details where they are useful, but do not
copy another application's procedures or assume they are safe for this one.
