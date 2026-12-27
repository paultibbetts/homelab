# Terminals trial

This chart deploys the Open WebUI Terminals 0.5.2 orchestrator using its direct
Kubernetes backend. It creates workspaces from the custom restricted Open
Terminal image in [values](values.yaml). Open WebUI continues to use its existing
chart and configuration. The
versioned [upstream README](https://github.com/open-webui/terminals/blob/v0.5.2/README.md)
describes the Machines API and licensing; verify the license for your use.

The controller and Argo CD/Longhorn staging policies are managed separately; see
[network policy controller](../../system/kube-network-policies/README.md).
The optional `gitea` network profile allows workspaces DNS and HTTPS to the
shared Caddy ingress at `10.1.21.9`, including Gitea and other sites on that
ingress. Workspaces without a profile have no outbound internet or homelab
access by default. The `agent` profile adds access to the in-cluster
LiteLLM service on TCP port 4000. The service IP is included in the policy;
update it if the service is recreated with a different address.
The orchestrator can reach the Kubernetes API, CoreDNS and workspace services;
Open WebUI can reach the orchestrator. These rules are tailored to this cluster's
current API endpoints and DNS service; update them if those addresses change.

## Before and after sync

1. Confirm the network policy controller is running on all nodes and that the
   Argo CD and Longhorn staging policies remain in place. A disposable egress
   denial test was successful, but repeat it when controller behavior changes.
2. Commit and merge this chart through the normal GitOps workflow. Argo CD creates
   the `terminals` namespace. The orchestrator waits for its API key Secret.
3. Fill the ignored `apps/terminals/secret.shh.yaml` placeholder with a unique
   API key and apply it manually after the namespace exists. Never commit or
   share the key. Then check the orchestrator rollout and `/health` endpoint.
4. In the ignored `apps/open-webui/machines-secret.shh.yaml` placeholder, replace
   the API key placeholder with the same key. Apply it in the `open-webui`
   namespace before syncing the Open WebUI chart; otherwise its replacement pod
   cannot start. The chart uses the Secret to seed its Machines connection to
   `http://terminals.terminals.svc.cluster.local:3000`. Existing saved settings
   can take precedence; verify the connection in administrator integration
   settings. Removing the environment variable does not remove a saved connection.
5. Create a machine template with `scope: user`, `storage_mode: per-user`, and
   no extra mounts, privileged settings, environment credentials or host network.
   Only grant connection/template write access to trusted users. Confirm the
   generated workspace has no service-account token or host access before use.
6. After the orchestrator rollout, edit Trial's machine template in Open WebUI
   and select the `gitea` network profile. Start or restart the workspace to
   apply the profile; restart preserves files, unlike reset or deletion. Confirm
   its pod has the `homelab.paultibbetts.uk/network-profile=gitea` label.
   Verify DNS resolution and an HTTPS clone from Gitea, then test denied egress
   to the internet, other LAN hosts, the API server and another workspace. Check
   logs and Argo CD/Longhorn health. Other trusted template authors can select
   the same profile for their machines. Profiles label pods; NetworkPolicies
   enforce the access, so verify the controller is enforcing them.

On 15 December 2026, Trial started with the `gitea` profile label, resolved
Gitea and reached its HTTPS API. A read-only Git reference lookup succeeded,
and the user reported an HTTPS clone of the public homelab repository. Attempts
from Trial to reach `1.1.1.1:443` and the Kubernetes API service timed out.
Other LAN destinations, other workspaces, private-repository credentials and
persistence across restarts were not verified by those checks.

## OpenCode in agent workspaces

The [Terminals chart](templates/opencode.yaml) uses Kubernetes 1.36
[mutating admission](https://kubernetes.io/docs/reference/access-authn-authz/mutating-admission-policy/)
on creation of Terminals-managed `agent` pods in the `terminals` namespace.
The [runtime configuration](files/opencode.json) mounts read-only at
`/etc/opencode/opencode.json`. OpenCode 2.5.1 evaluates managed provider policies
before user and project policies. The default, title, summary and compaction
models use the [local pool](../litellm/README.md). The CLI can retry the gateway
when unavailable. The `gitea` profile alone receives neither mount nor key.

1. Check that the cluster serves `admissionregistration.k8s.io/v1` for both
   MutatingAdmissionPolicy and MutatingAdmissionPolicyBinding and that Argo CD
   can manage them. Provision a dedicated LiteLLM virtual key limited to
   `local-auto` and store it in the `terminals` namespace Secret
   `terminals-opencode` under `api-key`. Use the ignored
   `apps/terminals/opencode.shh.yaml` workflow. A missing Secret blocks startup.
   All processes in an agent workspace can read this shared credential.
   The gateway connection uses in-cluster HTTP. Restrict agent template access
   to trusted users.
2. Sync the chart and verify the policy and binding before starting workspaces.
   Select `agent` and stop and start existing workspaces to recreate the pods
   with their original home PVCs. Repeat after key rotation. The ConfigMap
   updates in place after sync. Use a fresh standalone process after projection
   or restart the workspace to refresh a running service. Skillshare continues
   to manage global agents and skills under the persistent home.
3. Check the mount, Secret reference and labels on the new pod. Confirm only
   `litellm/local-auto` is listed and inspect both profiles and permissions.
   Run these probes in a disposable directory and confirm the two requests
   in LiteLLM. The last command must exit nonzero with `Model unavailable`.

   ```sh
   opencode models --standalone
   opencode debug agents --standalone
   opencode run --standalone --agent software-engineer 'Reply OK without tools.'
   opencode run --standalone --agent software-reviewer 'Reply OK without tools.'
   opencode run --standalone --agent software-reviewer --model openai/gpt-4o 'Reply OK.'
   ```

4. Refresh Merlin's `software-delegation` skill and model instructions using
   the ai/system engineering setup guide. For future per-agent routing, add
   local aliases in LiteLLM, scope the virtual key to them, declare them under
   `providers.litellm.models` and set `agents.<name>.model` in the runtime file.
   Verify tool calling on each worker before relying on engineering workflows.

## Security and storage

The namespace has a default-deny NetworkPolicy and a `default` ServiceAccount
with token automount disabled. The orchestrator uses a separate ServiceAccount
with Kubernetes API permissions in this namespace; it must be trusted to create
pods and read the per-workspace Secrets. The API key grants access to the
Machines service and must be kept private.

Templates can override pod settings, including ServiceAccount, host networking
and mounts. The default ServiceAccount and restricted defaults are not an
admission boundary against a template author. Give template and connection write
access only to trusted users; do not attach production credentials. Verify
that Argo CD applies the default ServiceAccount before creating workspaces.

Network isolation is not continuous across every controller lifecycle event:
v1.1.3 attempts to remove its firewall rules during graceful shutdown. Stop
workspaces during controller maintenance, confirm readiness and retest denial
before use. NRI was unavailable on the Talos nodes at the last check, so the
controller cannot use its NRI-based early pod tracking. Runtime behavior and
startup timing are not yet verified.

The orchestrator database uses `terminals-data` on Longhorn. Workspace PVCs are
created by the backend and are separate from that claim; stopping a machine is
intended to preserve files, while reset or deletion can destroy them. The
orchestrator PVC is marked `Prune=false` and `helm.sh/resource-policy: keep`;
workspace PVCs do not inherit those annotations. PVCs are not backups. Review
Longhorn reclaim policy and backups before deletion or migration.

The restricted workspace image starts as non-root. The configured `fsGroup`
is intended to make the mounted home writable; verify startup, file writes and
persistence on Longhorn. Existing workspace pods must be stopped and recreated
to pick up changed image or pod security defaults. The image does not support
automatic system-wide package installation; user-level installs and their
persistence remain to be tested when network access is available.

## Custom workspace image

The [image Dockerfile](image/Dockerfile) extends the restricted Open Terminal
image with Codex, OpenCode, Vim, DNS tools, ping, the SSH client
(`openssh-client`, including `ssh-keygen`) and Skillshare. The
[Gitea Actions workflow](../../.gitea/workflows/open-terminal-image.yaml) builds
an ARM64 image and pushes `gitea.cloud.paultibbetts.uk/paul/open-terminal` with
a `sha-<commit>` tag when the image or workflow changes on `main`, or when
manually dispatched. It follows the existing runner's Buildx and `PACKAGE_TOKEN`
pattern; make that registry-push secret available to this repository. The
workflow does not update the deployed image.

After a successful build, inspect the image digest and test the image under the
restricted workspace settings before updating `machineImage` in values through
GitOps. The allowed-image setting follows that value. Check whether the image
is publicly pullable or requires registry credentials on the workspace pod.
Changing the image requires a workspace restart; preserve its PVC and do not use
reset or deletion. The first ARM64 image was published by Gitea Actions and its
digest verified in the registry; its startup on the cluster remains to be tested.
The chart supplies the OpenCode configuration and LiteLLM credentials at runtime.

The LimitRange supplies default container requests of 250m CPU and 512Mi memory
and limits of 2 CPU and 2Gi memory where not otherwise specified. The server
also configures machine CPU, memory and storage caps, a 10Gi default workspace,
30-minute idle shutdown, and an allowed image. Template changes can alter pod
settings; verify the actual generated pod, quotas and available node capacity.

## Rollback

Disable the Open WebUI connection and prevent new workspace starts; stop running
workspaces while the orchestrator is available. Preserve the API key and PVCs
until their data is no longer needed. Revert the chart through GitOps. Keep the
controller and staging policies in place unless deliberately rolling them back
following the controller README. Never remove policies while workspaces are
running and assume they remain isolated.
