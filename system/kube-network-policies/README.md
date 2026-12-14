# Network policy controller

This chart runs the standard kube-network-policies controller alongside Talos
Flannel. It enforces existing Kubernetes NetworkPolicies cluster-wide. The
temporary `argocd-allow-all` and `longhorn-system-allow-all` policies must be
present before enabling it; they keep those namespaces permissive during the
initial rollout. Keep them until their existing policies have been reviewed.
The controller namespace allows privileged pods because the DaemonSet needs
host networking, host paths and network-administration capabilities. Limit
access to create workloads in this namespace.

The chart uses v1.1.3 with `--fail-open=false`. The upstream v1.1.3 install
manifest still references the older v1.1.2 image; the v1.1.3 image is published
for ARM64 and includes fixes for pod IP reuse and existing connections. See the
[v1.1.3 release notes](https://github.com/kubernetes-sigs/kube-network-policies/releases/tag/v1.1.3).

## Initial checks

After GitOps sync, check the DaemonSet on all nodes and inspect its logs for
errors and whether the NRI plugin connects or falls back to Kubernetes API
information. Check Argo CD, Longhorn, DNS and application connectivity. Test
allowed and denied traffic using a disposable pod and policy before relying on
isolation; pod readiness alone does not establish that rules are active. Remove
test resources after the test. Live tests require authorization.

## Failure and rollback

With `--fail-open=false`, a graceful controller shutdown attempts to remove its
nftables table; restrictions can disappear during a restart. An abrupt failure
may leave rules behind and block traffic. Initial rule synchronization can
fail while the process continues. These behaviors require verification on this
cluster. Stop workspaces during controller maintenance, and recheck enforcement
before using them. See the [v1.1.3 source](https://github.com/kubernetes-sigs/kube-network-policies/blob/v1.1.3/pkg/dataplane/controller.go).

For rollback, prevent new workspace starts and stop existing workspaces while
their orchestrator is available. Preserve their data and keep the Argo CD and
Longhorn staging policies. Revert the controller through GitOps, allow graceful
shutdown, and check controller logs and affected service connectivity. If
cleanup fails or traffic is impaired, stop and diagnose; do not assume rules
were removed or flush node firewall rules blindly. Emergency recovery and
cleanup on these Talos nodes have not been tested.
