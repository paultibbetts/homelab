# MCP gateway and Mealie trial

This chart deploys standalone agentgateway v1.8.1 and Mealie Agent MCP v0.1.1.
The Mealie image is pinned to its Linux ARM64 manifest. Both workloads are
scheduled normally. There is no database, controller, or inference gateway.

The ClusterIP service exposes Streamable HTTP at
`http://mcp-gateway.mcp-gateway.svc.cluster.local/household/mcp`. The Traefik
route exposes only that path at `https://mcp.lab.paultibbetts.uk/household/mcp`.
The existing lab ingress DNS points to the private Traefik IP, and Traefik has
a default wildcard certificate. Verify the new host, certificate and private
reachability after deployment. No admin or metrics port is exposed by a Service
or IngressRoute.

The gateway exposes `mealie_search_recipes` and `mealie_get_recipe`. Search
calls must explicitly set `per_page` to 1 through 10. To obtain a recipe count,
call search with `per_page: 1` and read the `total` field; this returns at most
one recipe summary. The adapter is read-only and the gateway independently
enforces the tool allowlist. `get_recipe` is one recipe, but individual recipe
text has no proven byte limit. Do not assume every response fits the context.

The gateway enforces a per-instance request rate of up to 60 requests per
minute with an initial burst of 60, a 32-request concurrent limit, and 30s
target request and 5s connection timeouts. MCP sessions and tool discovery
also use requests. Counters reset on restart and are not shared across
replicas. The MCP backend is configured to skip unavailable targets; test this
again when adding another target. Neither this nor the other limits prevents
inference loops in Open WebUI or LiteLLM. Cancellation and response-byte
limits have not been established.

The upstream chart provides startup and readiness probes but does not offer a
liveness probe override. Kubernetes restarts the process if it exits, but a
stuck process might remain running; monitor readiness. No independent liveness
endpoint is documented for this release. The adapter has readiness and
liveness probes. Prometheus discovers the chart's PodMonitor; verify actual
scrapes after deployment. Requests and memory limits are initial estimates.

## Deploy and configure

Follow the normal commit, merge and Argo CD workflow. Argo CD creates the
`mcp-gateway` namespace. Pods will wait for the Secret until it exists. Fill in
the ignored `secret.shh.yaml`, then apply it manually:

```sh
kubectl apply -f platform/mcp-gateway/secret.shh.yaml
kubectl -n mcp-gateway rollout status deployment/mcp-gateway
kubectl -n mcp-gateway rollout status deployment/mealie-mcp
```

Use distinct random credentials for the gateway client and adapter bearer
token, and a dedicated least-privilege Mealie API account. The session key can
be generated with `openssl rand -hex 32`. Never commit the secret file. Secrets
are read at startup; restart both deployments after changing credentials.

In Open WebUI's administrator integration settings, add an MCP Streamable HTTP
connection using the internal URL and Bearer authentication with `client-key`.
Existing connection settings are stored in the Open WebUI database; Helm
defaults do not overwrite them. Disable the direct Mealie OpenAPI tool for the
test assistant, retaining the connection for rollback. Confirm the gateway
connection and test recipe search and count in text, then test Realtime voice
delegation. Do not enable this for other assistants until those tests pass.

For Codex, configure an HTTP MCP server using the private HTTPS URL and its
own gateway credential after a separate credential has been added to the chart;
the current trial key is intended for Open WebUI. Additional client identities
are not configured yet.

## Gitea development endpoint

The official `gitea/gitea-mcp-server` v1.13.0 runs separately in read-only
mode, with a pinned ARM64 image. It exposes only `gitea_search_repos`,
`gitea_list_issues`, and `gitea_list_pull_requests`. Each call must include
`per_page` between 1 and 10. Results are reduced summaries, but text fields
have no verified byte limit. The server drops pagination metadata for these
calls; a full page does not prove whether more results exist. File content,
diffs, attachment downloads, and all write tools are excluded.

Create a dedicated Gitea access token with read-only repository and issue
scopes and only the repository access needed. Put it in the ignored
`secret.shh.yaml` file under `gitea-api-token`; do not put it in Git or paste it into chat.
The gateway injects this token into requests to the Gitea adapter; the adapter
does not hold the token. The adapter's ClusterIP is not an authentication
boundary for clients that already possess their own Gitea credentials.

**Reapply the existing Secret before merging or syncing this change:** the existing
gateway Deployment needs the Secret to start. Applying it afterwards can leave
the replacement gateway pod waiting and disrupt Mealie during the rollout.

```sh
kubectl apply -f platform/mcp-gateway/secret.shh.yaml
```

After the usual commit and merge, check Argo CD and the `gitea-mcp` and
`mcp-gateway` deployment rollouts. The internal endpoint is
`http://mcp-gateway.mcp-gateway.svc.cluster.local/development/mcp`; the private
TLS endpoint is `https://mcp.lab.paultibbetts.uk/development/mcp`. Add the
development endpoint as a second MCP connection in Open WebUI, using the
existing gateway `client-key` as its Bearer credential. Its separate path
keeps Gitea schemas out of household-only chats. Test repository search and
issue and pull-request lists with a page size of 3, and retest Mealie after the
gateway rolls out. No live Gitea data has yet been tested.

The official adapter image was tested locally with an emulated Gitea API and
the pinned gateway: MCP discovery returned three tools (2,480 serialized schema
bytes), a one-result repository search succeeded, oversized or omitted page
sizes were rejected, and a write tool could not be invoked. This does not prove
the Gitea token scopes or the response sizes on the deployed instance.

## Plane on the development endpoint

Plane uses the official `makeplane/plane-mcp-server` v0.3.7 ARM64 image. The
same development connection federates Gitea and Plane, so Open WebUI does not
need another connection. The gateway exposes `plane_project`, `plane_workitem`
and `plane_state`; these tools include write and delete actions and operate on
the real Plane instance. Their three definitions serialized to 11,906 bytes in
the local test, before Gitea tools, Open WebUI instructions and model-specific
formatting. This is not a token count. Only enable the development connection
for assistants that need those tools.

The gateway requires `per_page` between 1 and 10 for project and work-item
lists. Work-item `search` is blocked because this server version ignores its
page-size argument; use paginated lists and PQL where supported. Individual
items and other action responses have no proven byte limit.

Create a Plane API token with the desired write permissions and find the
workspace slug in your Plane workspace URL. Add them to the existing ignored
`secret.shh.yaml` as `plane-api-token` and `plane-workspace-slug`. Reapply the
Secret **before merging and syncing**; the new gateway pod cannot start if the
keys are missing. Existing secret values must remain in that file:

```sh
kubectl apply -f platform/mcp-gateway/secret.shh.yaml
```

The adapter calls the Plane API via the internal
`http://plane-api.plane.svc.cluster.local:8000` service. Version 0.3.7 starts
its unused OAuth routes even for API-key HTTP, so it requires non-functional
loopback OAuth placeholder settings; the gateway uses only its API-key route.
No OAuth registration or database is required. The adapter listens only on a
ClusterIP service; request/response payload logging is disabled. TCP probes
only show that the port is listening, not that Plane's API is healthy.

The repository also prepares an upgrade of Plane CE from v1.2.1 to v1.5.1:
v1.2.1 lacks the `projects-lite` endpoint used by the official adapter, while
v1.5.1 provides it. The vendored chart's migrator Job is versioned because
Argo CD renders a fixed Helm revision; sync waves run it before upgrading the
Plane application Deployments. Database migrations may not be reversible by
simply reverting the images. Check the migration Job and Plane rollout before
testing the adapter. The actual upgrade, token validation and Plane API calls
have not been tested against the running installation.
A failed upstream may be skipped, but an upstream authentication rejection can
still disrupt the federated connection. Test Gitea and Plane together after
rollout. No real Plane projects have been modified by local tests.

Local tests used the official container, the pinned gateway and a fixture API.
Discovery returned the three selected Plane tools; project listing and fixture
project creation succeeded while Gitea was unavailable. The image started as
a non-root user with a read-only filesystem. The adapter used about 128 MiB at
idle locally; the chart requests 192 MiB and limits it to 512 MiB as a trial.

## Validation and rollback

Local tests used the pinned gateway binary, the adapter source, dummy
credentials and a fixture Mealie API. Initialization and discovery returned two
tools. Unauthenticated requests received 401, non-allowlisted calls were
rejected, and absent or excessive page limits were rejected. A three-item
fixture search returned 458 bytes; a count request returned the total of 42
with one recipe in 190 bytes. These are fixture sizes, not limits on real data.
An unavailable fixture produced a prompt error. The tool definitions were 1,972
serialized bytes, not a tokenizer measurement. The pinned ARM64 image started
healthy with a read-only root filesystem and used about 78 MiB idle locally.

Live search/count, private HTTPS, actual memory and Prometheus metrics, client
identity in logs, model prompt tokens, inference passes, response durations and
Realtime voice are still to be validated. Do not log arguments or results.

To roll back, remove this chart through the normal GitOps workflow and sync
Argo CD. The manually created Secret is not chart-managed; remove it manually
only when no longer needed. Restore the existing Open WebUI tool settings if
changed. No unrelated applications need to be modified.
