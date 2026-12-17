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

The first deployment uses the published `main` image. `Always` pulls at pod
startup but new builds do not restart pods. After each Gitea build succeeds,
verify its `sha-<commit SHA>` image tag exists, change `image` in values to
that tag (and optionally its verified digest), and merge to promote it through
Argo. Subsequent builds require the same explicit promotion; there is no image
updater. The Recreate strategy preserves the claim and prevents concurrent
writers during rollout. Promote the first verified SHA too.

## MCP and LiteLLM

The separate gateway endpoint is `https://mcp.lab.paultibbetts.uk/talkback/mcp`.
Configure it in Open WebUI as a streamable HTTP MCP connection using the
existing gateway client key. Gateway authorization allows the eight producer
tools; the gateway uses the management token to reach the producer. Only
trusted operators should have access: these tools can change editorial data.
Reconnect and verify discovery and `producer_status`; do not enable a session
as a connectivity check. The route and upstream authentication require live
validation after sync.

The [LiteLLM chart](../litellm/values.yaml) stages the app's callback and a
`radio-dj` alias, initially disabled. The router maps it to the existing
`local-auto` model group, sharing its MacBook and gaming-PC deployments,
concurrency limits and health state. Verify the public alias and key identity
are still visible to the callback and accepted by the virtual-key allowlist
before enabling the integration. The current proxy
has no virtual-key database, so a dedicated authenticated key alias cannot yet
be created. Do not enable the callback until an authenticated virtual key
restricted to `radio-dj` and named `christmas-radio-key` exists, and the key
identity and public model alias at the hook have been verified without logging
prompts or credentials. Adding a database or changing authentication requires
its own design and review to preserve existing traffic. Then set
`talkback.enabled: true`, review the prompt signatures and rollout. The
selection token Secret must already exist. The callback catches failures and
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
