# MCP gateway and Mealie trial

## Grocy read-only trial

The household endpoint federates [Private Grocy MCP](https://github.com/HappyCynic/pv-grocy)
0.2.1, pinned to its Linux ARM64 image. The adapter requires Grocy 4.4.1 or
newer; verify the running version because the Grocy chart uses an unpinned image.

The adapter is explicitly configured with `PV_GROCY_WRITE=disabled`: it does
not register write tools and its read client blocks print endpoints. The
gateway independently allowlists all 32 tools registered in read-only mode,
including household, file download and generic entity reads. The generic tools
cannot access Grocy API keys, sessions or the permission hierarchy. Assistants
with household access can read other exposed household information, files and
stock notes; the shared gateway key is not a per-agent authorization boundary.
The gateway authenticates to the adapter using the existing `upstream-token`,
also used for Mealie. An init container writes its SHA-256 hash and the Grocy
URL to an ephemeral config file; no new Secret key or manual hash is needed.
The adapter receives the existing `grocy-api-key`. A NetworkPolicy permits
gateway pod ingress only; see the [controller documentation](../../system/kube-network-policies/README.md)
for enforcement limitations. Use a dedicated least-privilege Grocy account
where possible.

Use `grocy_stock_due` for products needing attention and their next due dates;
`grocy_stock_entries` accepts a product name or ID and returns dated batches.
It also supports date and location filters and paging. Pages default to 50,
with a maximum of 200 and a `next_offset` for subsequent pages; the server
fetches matching entries before slicing the response. `stock_due` is not paged,
and responses and individual text fields have no general byte bound. Product
names may be ambiguous; use `grocy_stock_search` and explicit IDs, particularly
for parent and child products. Verify aggregation and unit conversions against
real data. The upstream preview tools do not apply stock or shopping changes.

The adapter exposes `/healthz` for readiness and liveness; the default probe
checks the process, not Grocy connectivity. The pinned images and rendered
household route were tested together locally with a synthetic Grocy API:
discovery returned 32 Grocy and nine Mealie tools, `stock_due` and
`stock_entries` returned fixture dates, and the gateway rejected a stock write.
The 32 Grocy tool definitions were 33,611 serialized JSON bytes in that test,
excluding Mealie and client formatting; bytes are not tokens. Live behavior,
real response sizes and the installed Grocy version still need verification.

Keep `grocy-api-key` and `upstream-token` in the existing manually managed
`platform/mcp-gateway/secret.shh.yaml`; never commit it or paste credentials
into chat. No Secret change is needed when both existing keys are present.
After normal commit, merge and Argo CD sync, check both rollouts and refresh or
reconnect the household connection in Open WebUI: Grocy tool names have changed.
Test dated stock entries, product details, due dates and Mealie through the
gateway. Confirm that write tools are absent from discovery and verify policy
enforcement before relying on network isolation. Do not log inventory results.
Rollout may briefly omit Grocy tools while the new adapter starts.

To roll back, revert the Grocy workload, target and allowlist through GitOps.
The manually created Secret is shared with the other integrations and is not
chart-managed; preserve it and its other keys. No stock or persistent storage
changes are part of this chart.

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

The gateway exposes all nine of the adapter's read tools:
`mealie_search_recipes`, `mealie_list_recipes`, `mealie_get_recipe`,
`mealie_list_recipe_organizers`, `mealie_parse_ingredients`,
`mealie_list_meal_plans`, `mealie_get_meal_plan_for_date`,
`mealie_list_shopping_lists` and `mealie_get_shopping_list`. Search and
list calls must explicitly set `per_page` to 1 through 10. To obtain a recipe
count, call search with `per_page: 1` and read the `total` field; this returns
at most one recipe summary. `list_meal_plans` defaults to the next 7 days when
no date range is given, and the adapter itself rejects ranges longer than
about three months; `get_meal_plan_for_date` defaults to today. `parse_ingredients`
is capped at 100 lines by the tool schema and changes nothing in Mealie. The
adapter is read-only and the gateway independently enforces the tool allowlist. `get_recipe` is one recipe, but individual recipe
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
connection and test recipe search and count, a meal plan query and a shopping
list read in text, then test Realtime voice delegation. Do not enable this for
other assistants until those tests pass.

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

## Grounded Docs on the development endpoint

The gateway connects directly to the [Grounded Docs MCP server](../../apps/groundeddocs/README.md)
over its ClusterIP service. It sends the public lab hostname in the Host header
for the server's hostname check. The existing development endpoint uses the
gateway client key and strips Authorization before forwarding to Grounded Docs.
This integration requires no new Secret.

Anyone with the shared gateway client key can search the index, start crawls
and inspect jobs through `/development/mcp`.

- `groundeddocs_list_libraries` and `groundeddocs_find_version` identify indexed versions.
- `groundeddocs_search_docs` searches the index.
- `groundeddocs_list_pages` and `groundeddocs_read_page` browse and read pages.
- `groundeddocs_scrape_docs` indexes a new library or version in the background.
- `groundeddocs_list_jobs` lists jobs. Pass the returned job ID to
  `groundeddocs_get_job_info` as `jobId` to check progress, errors and warnings.

The gateway rejects `replace: true` and excludes refresh, deletion, cancellation
and arbitrary URL fetching. Use the Grounded Docs UI to manage existing versions.

After sync, refresh the existing Development Gateway connection in Open WebUI.
Check that discovery lists all eight tools. Call `groundeddocs_list_libraries`
before starting a crawl to avoid duplicating a version. Once the job completes,
search the new version with `groundeddocs_search_docs`. If tools are missing,
check the gateway logs for upstream errors. The gateway skips unavailable
targets, so Gitea and Plane
can still appear when Grounded Docs is unreachable.

## Plane on the development endpoint

### Plane Steward skill

The Open WebUI Plane Steward skill source is maintained alongside this gateway in
[`skills/plane-steward/SKILL.md`](skills/plane-steward/SKILL.md). It includes
the project conventions and cursor pagination instructions. The `plane-steward`
skill must already exist in Open WebUI; its ownership, access grants, activation,
metadata, other files and model attachments are not managed by the script.
The Plane PM model also has pagination guidance because a delegated sub-agent
may inherit its parent chat's skills rather than its own.

Open WebUI stores skills in its database; this chart does not automatically
reconcile them. After reviewing and committing changes, check and apply them
using the existing Open WebUI API token and a private backup directory:

```sh
python3 platform/mcp-gateway/skills/plane-steward/reconcile.py --token-file /private/tmp/open-webui-api-key --backup-dir /private/tmp/open-webui-backups
python3 platform/mcp-gateway/skills/plane-steward/reconcile.py --token-file /private/tmp/open-webui-api-key --backup-dir /private/tmp/open-webui-backups --apply
```

The first command reports content drift without changing anything. The second
backs up the current skill metadata, access grants and every skill file before
updating only `SKILL.md`. It uses the current Open WebUI version ID to reject
concurrent edits. Repeating it when content matches makes no update. API
credentials are never stored in Git. Argo CD alone does not apply the skill;
automatic reconciliation would require a separately configured credential and
job with an appropriate backup destination.

Verify the reconciler with:

```sh
python3 platform/mcp-gateway/skills/plane-steward/test_reconcile.py
```

Plane uses the [official Plane MCP server](https://github.com/makeplane/plane-mcp-server)
v0.3.7 pinned to its ARM64 image and the existing Plane CE v1.5.1 API. The
development connection federates Gitea and Plane; Open WebUI needs no new
connection. After syncing, refresh or reconnect the development tool server in
Open WebUI if the new tools are not discovered, and enable it for the project
manager assistant. Existing chats may need a new session.

The gateway exposes `plane_project`, `plane_workitem`, `plane_state`,
`plane_label`, `plane_module`, `plane_cycle`, `plane_workitem_comment` and
`plane_member`. These resource tools group multiple actions into each schema.
They can change real Plane data. Existing project, work item and state tools
include delete actions; the gateway blocks deletion of labels, modules, cycles
and comments. `plane_member` is limited to `me`; it returns the identity whose
Plane token the gateway uses. Only enable the development connection for
assistants trusted with these permissions. The shared development bearer key is
not a separate per-agent authorisation boundary.

### Guide for project manager agents

- Discover projects with `plane_project(action="list", per_page=10)` and
  retrieve a project by UUID. Project retrieval returns `module_view`,
  `cycle_view` and other feature flags.
- List labels with `plane_label(action="list", project_id=..., per_page=10)`;
  results include names and UUIDs. Use `create` and `update` to manage labels,
  then `plane_workitem(action="manage_label", ..., add_label_id=...)` or
  `remove_label_id` to change an item's labels.
- Use `plane_module` to list, create and update modules and
  `manage_workitems` with `add_ids` or `remove_ids` to change membership.
  Modules must first be enabled in the project's Plane settings.
- Use `plane_state` for project states and `plane_cycle` for iterations;
  cycles must be enabled in project settings. Cycle creation requires an
  `owned_by` user UUID; `plane_member(action="me")` returns the current user.
- Use `plane_workitem` to create, retrieve and update work items. Set `parent`
  to a work-item UUID for a parent-child relationship. Use
  `plane_workitem_comment` to create, list and retrieve comments.
- `plane_workitem(action="search", query=...)` searches work-item names and
  identifiers across the workspace. The current CE API defaults to at most ten
  summaries; it does not provide pagination through this MCP action, so refine
  the query if ten are returned. Do not assume this default survives an upgrade.
- For supported list actions, set `per_page` to 1–10 and follow the returned
  cursor. For example, call `plane_workitem(action="list", project_id=...,
  per_page=10)`, then pass the exact returned `next_cursor` as `cursor` on the
  next call with the same project and page size. Continue while
  `next_page_results` is true; stop when it is false even if `next_cursor` is
  nonempty. Repeating a call without `cursor` repeats page one. If the cursor
  or IDs repeat, stop and report an incomplete listing instead of looping.
  The workspace-wide work-item list returned 404 on the installed CE API;
  specify the project ID. Individual descriptions, comments and other fields
  are not bounded by bytes, even when the number of results is limited; use
  `fields` for a smaller list and retrieve details separately when needed.

On 13 December 2026, the live gateway's project-scoped BRAIN work-item list
returned 29 unique items across pages of 10, 10 and 9 using the exact returned
cursors `10:1:0` and `10:2:0`. The last response had
`next_page_results: false` despite a nonempty `next_cursor`. A PM sub-agent's
earlier incomplete listing repeated the first-page request without `cursor`;
the gateway returned the next cursor correctly in those responses. This verifies
the project list path for that data at that time, not every list action or
behaviour when items change during pagination.

### Plane CE compatibility

The MCP server's `project` actions `get_features` and `update_features` call a
route absent from this CE installation. The gateway rejects them with a concise
message; use project retrieval to inspect flags, and Plane project settings to
change them. In particular, SLOP's `module_view` was observed to be false:
enable Modules for that project in the Plane UI before asking the agent to
create a module. Enable Cycles there if needed. Do not treat labels as modules.

PQL filtering returned an unsupported-edition error from the installed API;
the gateway rejects nonempty PQL to avoid returning a large reference with the
error. Search by name or identifier, or page through lists instead. The upstream
`workitem_relation` dependency operations returned 404 and are not exposed;
parent-child links do work. Epic work-item types are documented as a Pro
feature and are not part of this CE integration. The MCP server advertises
additional tools, but they are intentionally not exposed without compatibility
and response-size testing. See the [upstream CE feature endpoint issue](https://github.com/makeplane/plane-mcp-server/issues/234).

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
The gateway injects one shared Plane token and workspace slug for all clients;
changes are attributed to the owner of that token. Per-agent Plane identities
and credentials are not configured. No additional secret is needed for the
expanded tool list.

A failed upstream may be skipped, but an upstream authentication rejection can
still disrupt the federated connection. Test Gitea and Plane together after
rollout.

An isolated instance of the pinned gateway was tested with the real Plane MCP
server and temporary projects. It discovered eight Plane tools with 24,842
serialized schema bytes, excluding Gitea and client formatting; bytes are not
tokens. Tests covered project retrieval, label create/list/update and assignment,
module create/list/update and adding and removing an item, cycle list/create/update, state
list/create/update, item create/retrieve/update and parent, and comment
create/list/retrieve. A 12-match search returned ten summaries. Test projects
were deleted afterwards. Retest the deployed gateway and Open WebUI after sync;
some other actions remain unvalidated. The adapter used about 128 MiB idle in an earlier
local test; the chart requests 192 MiB and limits it to 512 MiB as a trial.

After sync, reconnect the Development Gateway in Open WebUI if needed. Ask the
project manager to list the tools, list SLOP's labels, and inspect its project
features. Enable Modules in SLOP's project settings, then ask it to create the
requested module and labels. To roll back the expansion, revert the gateway
values change through Git and sync Argo CD; the existing Plane data and secret
remain in place.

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
# Talkback route

The separate `/talkback/mcp` route uses the existing gateway client key and
injects the producer's management token from `talkback-gateway-token`.
Apply that Secret before syncing this change and follow the
[Talkback deployment guide](../../apps/talkback/README.md). This grants
editorial write access to clients holding the gateway key.

# Music Assistant adapter

Music Assistant joins the existing household endpoint (`/household/mcp`) as
another backend target, so no separate route or Open WebUI connection is
needed. It connects to Music Assistant's builtin MCP server, which
serves its tools at `/mcp`, using a separate Music Assistant long-lived token
stored under the `music-assistant-mcp-token` key of the manually managed
`mcp-gateway-secrets` Secret. The gateway
allowlist covers library queries, playback, volume, grouping and queue
control; it does not expose the library write tools (favorites and playlist
edits) or any server configuration. Anyone with the shared gateway client key
can use these controls.

The MCP server serves its endpoint on every request authenticated with a
bearer token, and offers no per-tool settings. Which tools it exposes is
decided by the permissions (scopes) of the Music Assistant user the token
belongs to. Create a dedicated long-lived access token for a user
that holds the library, playback, player and queue permissions you want to
use. Add it under the `music-assistant-mcp-token` key of the ignored
`platform/mcp-gateway/secret.shh.yaml`, and apply it before syncing:

```sh
kubectl apply -f platform/mcp-gateway/secret.shh.yaml
```

The gateway reads the Secret at startup, so restart the gateway deployment if
the Secret was applied after it started. After the gateway has rolled out,
reconnect the existing Household Gateway connection in Open WebUI so it picks
up the new Music Assistant tools. The token's user permissions can further
restrict them. Adding this adapter does not itself issue playback commands.
