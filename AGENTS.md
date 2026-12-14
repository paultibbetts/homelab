# Agent guide

This repository describes a Talos-based homelab, its Kubernetes workloads,
and external infrastructure. Argo CD reconciles much of the Kubernetes
configuration from Git. The working tree can contain local credentials and
generated files; treat it as sensitive.

## Working in this repository

- Inspect the relevant chart, README and nearby examples before changing a
  service. Deployment and secret mechanisms differ between directories.
- Preserve unrelated local changes. Do not assume an ignored file is
  disposable or safe to print.
- Keep changes in the appropriate layer and trace their effect through Argo CD
  generators, namespaces, dependencies and persistent storage.
- Follow applicable local patterns and `.editorconfig`; verify that an example
  fits the task before copying it.
- Never commit credentials or disclose their values. Do not assume `.gitignore`
  covers every sensitive file.
- Cluster access, bootstrap, Terraform apply, Talos operations, secret changes,
  and deletion or migration of persistent data can affect live infrastructure.
  Do not execute them without explicit authorization and understood impact.
  A Git change can cause automated sync and pruning after merge.
- Do not perform Talos upgrades or recovery unless the maintainer explicitly
  authorizes that specific work in the current task.
- Run the narrowest relevant validation available. Report what was run, what
  was only inspected, and checks or live effects that remain unverified.
- Update relevant documentation when behavior or workflows change. Link to
  the source of truth instead of copying configuration into guides.

## Find the right context

- For boundaries, GitOps, environments and examples, read
  [architecture and patterns](docs/agents/architecture.md).
- For secrets, operational risk and validation, read
  [safety and validation](docs/agents/safety-validation.md).
- For a workload, start with its README, chart, values and templates. For
  previews, read [dev/README.md](dev/README.md); for cluster initialization,
  read [bootstrap/README.md](bootstrap/README.md).
- Documentation describes repository evidence, not a guarantee of live state.
  If conventions are unclear or examples conflict, surface the uncertainty and
  ask the maintainer instead of inventing a rule.
