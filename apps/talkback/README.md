# Talkback

The producer is a single-replica service with a Longhorn `talkback-data` PVC
mounted at `/data`. A new database has no active session. Do not run multiple
replicas. The claim is retained on Argo prune and application deletion, but
namespace or manual PVC deletion can still destroy it. Back up SQLite with its
backup API or while the pod is stopped, and verify restores; the PVC is not a
backup.

## Before GitOps sync

1. Fill the ignored `tokens.shh.yaml` with two distinct, long random tokens.
   The management token must match in the talkback and mcp-gateway Secrets;
   the selection token must match in the talkback and litellm Secrets. Keep
   this file private and backed up. Do not paste values into chat or Git.
2. Create the talkback namespace if needed and apply the file yourself:

   ```sh
   kubectl create namespace talkback --dry-run=client -o yaml | kubectl apply -f -
   kubectl apply -f apps/talkback/tokens.shh.yaml
   ```

   Apply the gateway Secret before merging the gateway configuration. After
   changing a token, update every copy and restart the affected pods; Secret
   environment variables do not update in running processes.
3. Confirm registry access. Munchie currently runs a Gitea image without an
   explicit pull Secret; if this package is private, create a registry Secret
   in `talkback` and set `imagePullSecrets` in [values.yaml](values.yaml).
4. Commit and merge the homelab changes. Argo discovers `apps/talkback`.
   Check the Application, pod, PVC, DNS, TLS and ingress policy. The hostname
   is `https://talkback.lab.paultibbetts.uk`; application routes except
   `/healthz` require a bearer token. The ingress is for the private lab;
   do not publish it externally. Cluster traffic to the service is HTTP.

## Image promotion

The image value pins a published `sha-<commit SHA>` tag and verified digest.
New builds do not restart pods. After each Gitea build succeeds, verify the tag
and digest, update `image` in values, and merge to promote it through Argo.
There is no image updater. The Recreate strategy preserves the claim and
prevents concurrent writers during rollout.

## MCP and LiteLLM

The separate gateway endpoint is `https://mcp.lab.paultibbetts.uk/talkback/mcp`.
Configure it in Open WebUI as a streamable HTTP MCP connection using the
existing gateway client key. Gateway authorization allows the producer's
editorial and broadcast tools; the gateway uses the management token to reach the producer. Only
trusted operators should have access: these tools can change editorial data.
Reconnect and verify discovery and `producer_status`; do not enable a session
as a connectivity check. The route and upstream authentication require live
validation after sync.

The [LiteLLM chart](../litellm/values.yaml) enables the app's callback. The
`radio-dj` alias maps to the existing
`local-auto` model group, sharing its MacBook and gaming-PC deployments,
concurrency limits and health state. Verify the public alias and key identity
are still visible to the callback and accepted by the virtual-key allowlist
before enabling the integration. The LiteLLM chart adds a PostgreSQL database
for virtual keys; see the [LiteLLM guide](../litellm/README.md) for the Secret
and rollout prerequisites. The authenticated virtual key must be restricted to
`radio-dj` and named `christmas-radio-key`. Verify the key identity and public
model alias at the hook without logging prompts or credentials. The selection
token Secret must already exist. The callback catches failures and
requires its model, authenticated key, markers, signatures and request shape;
it should leave all other traffic unchanged. This behavior and callback load
are not yet validated against the live proxy.

For the first live test, follow the app's [README](https://gitea.cloud.paultibbetts.uk/paul/music-assistant-talkback/src/branch/main/README.md)
in the source checkout: use a dedicated host and transition and a short window
containing the present, with a harmless one-off item. Check its offer count,
and separately listen; an offer does not prove playback. Test inactive and
unrelated traffic and fail-open behavior. Afterwards replace the complete
session with `active: false` using the MCP `configure_session` tool, retaining
the required broadcast ID, offset-aware timestamps and timezone. Do not alter
existing Music Assistant hosts, sections, queues or TTS settings.

## v0.2 rollout and broadcast setup

Deploy the v0.2 [callback copy](../litellm/files/talkback_callback.py) first
and verify the LiteLLM rollout is healthy while Talkback still runs v0.1.
The v0.2 callback accepts both v0.1 and v0.2 selection responses. Only after
that, promote a verified v0.2 image SHA in [values.yaml](values.yaml) and deploy
the gateway allowlist and producer chart. Reverting the application precedes
reverting the callback: the v0.1 callback cannot process segment responses.
Stop or finish an active broadcast deliberately before any rollback; neither
operation is performed by deployment.

Broadcast integration is disabled by default. To configure it, fill the ignored
`broadcast.shh.yaml` with a reachable internal Music Assistant URL, a dedicated
long-lived token, and the intended queue ID, manual AI Radio host ID, and
ordered segment playlist URIs and guidance. The JSON follows the app's
`segments.example.json`; placeholder values are not an operable setup. Keep
the file private, since it contains a token and potentially household data.
Apply it yourself, then set `broadcast.enabled: true` and deploy. The Secret
must exist before enabling; token changes need a pod restart. Changes to the
segments file require restarting the pod to pick up the mounted Secret.

The gateway's shared client key grants access to broadcast tools that can
change playback, including start, stop and queue modifications. Only trusted
operators and agents acting on explicit instructions should receive it. This
is not a per-user permission boundary. Review Open WebUI access before sync.
No host, queue, playlist or session is modified by this setup while broadcast
configuration remains disabled. On later enablement, v0.2 can reconcile saved
state and automatically refill a previously running broadcast; inspect that
state before enabling and do not rely on a restart to be read-only.

After rollout, verify health, session inactivity and MCP tool discovery, and
check Music Assistant connection and command permissions using read-only calls.
Do not start a broadcast or test playback without explicit operator approval.
