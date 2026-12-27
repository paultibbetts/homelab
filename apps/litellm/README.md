# LiteLLM inference gateway

The opt-in [Hindsight pilot](../hindsight/README.md) documents the memory
callback, dedicated virtual keys, identity requirements and rollback.

The Talkback callback and its dedicated key identity are described in the
[Talkback deployment guide](../talkback/README.md).

LiteLLM routes chat requests to the MacBook and Strata. It routes embeddings
to the MacBook and HomeOps NUC. A dedicated PostgreSQL instance in
the `litellm` namespace provides virtual-key storage; Redis is not configured.
Existing clients use the master key, which is an administrator credential:
use only on the trusted homelab network.

`macbook-qwen` is a separate trial route to `qwen3.8:27b` via
`https://macbook-ollama.cloud.paultibbetts.uk`. It requires the manually created
`litellm-macbook-ollama` Secret with key `MACBOOK_OLLAMA_API_KEY`; no value is
stored in Git. Enable ai-share on the MacBook before using this route. When it
is off, requests to this route fail. There is no automatic fallback. LiteLLM verifies HTTPS to the ingress normally, but the
ingress forwards to the MacBook over HTTP: the token and conversation content
are exposed on that LAN hop and the ingress cannot authenticate its upstream.
This is an explicitly accepted trial limitation. Restore verified upstream TLS
before relying on end-to-end encryption. Streaming, tool calls, provider
availability and the ingress source address still require end-to-end testing.

## Grounded Docs embeddings

The `embed-auto` group uses the native Ollama `/api/embed` endpoint with
`nomic-embed-text:v1.5` on both machines. Deployment order prefers the
MacBook with its existing ai-share credential, then the HomeOps NUC over
private HTTPS. Requests fail if both are unavailable. The embedding deployments
drop unsupported parameters such as `encoding_format`. Ollama returns floats
by default. The per-attempt timeouts in [values.yaml](values.yaml) are five
seconds for the MacBook and 30 seconds for the NUC. The router can try the
MacBook twice before fallback.
The MacBook receives indexed text and search queries over the existing
ingress, including the LAN hop described above.

See the [Grounded Docs deployment guide](../groundeddocs/README.md) for
the required virtual key, model alias, rollout checks and rollback.

## Strata trial

The chart can add `strata-gaming-pc` using the OpenAI-compatible API. The
ingress is `https://strata.cloud.paultibbetts.uk/v1`. The generic upstream model
name `strata` lets the running Strata server select its loaded model. A direct
test with compact loaded returned `qwen4-35b-a3b-compact`; recheck this behaviour
after Strata updates. Create a Secret named
`litellm-strata` in namespace `litellm`, with key `STRATA_API_KEY`, using your
usual ignored `*.shh.yaml` file and `kubectl apply -f`; do not commit the file
or paste the credential into chat. The Secret must exist before enabling
`strata.enabled`, or the LiteLLM pod cannot start. Review the API URL and model
ID and deploy through GitOps; set `strata.enabled` to false to remove the route.

Strata runs only when Windows sharing is enabled. Version 0.2.29 remembers its
sharing state after restart; explicitly stop sharing before quitting when it
should be unavailable, and unload the model to free GPU memory. TLS terminates
at homeprod ingress; the final HTTP hop exposes credentials and conversation
content on the LAN. Keep the Windows firewall restricted to the ingress host.
There is no provider fallback. Existing readiness probes do not test inference.
The new Open WebUI model can use the existing LiteLLM connection; configure its
description and disable tools and unqualified features in the UI after sync.

## Vercel Token Pass

The chart can expose Vercel AI Gateway's currently featured Token Pass models
as separate LiteLLM model names. It leaves the existing `local-auto` model
group unchanged and does not add a global fallback. This lets you try the
external models manually before enabling a local-first fallback for the
Open WebUI key.

Create an API key in Vercel AI Gateway with **Restrict to Token Pass only**
enabled. This keeps the key within the Token Pass allowance; when the allowance
or five-hour window is exhausted, requests through that key fail instead of
using paid AI Gateway credits. The $5 tier has a five-hour usage cap, so an
automation can still be unavailable until that window resets. Token Pass
currently includes several models; the model list and IDs in `values.yaml`
should be checked against Vercel's current [Token Pass model list](https://vercel.com/docs/ai-gateway/token-pass#featured-models-and-providers)
before upgrading or changing the chart.

Save the key in the ignored `apps/litellm/vercel-secret.shh.yaml` file, using
this shape, then apply it before setting `vercel.enabled: true`:

```yaml
apiVersion: v1
kind: Secret
metadata:
  name: litellm-vercel-ai-gateway
  namespace: litellm
type: Opaque
stringData:
  api-key: ""
```

Do not commit the file or paste the key into chat. Once the Secret exists,
enable `vercel.enabled` and sync LiteLLM. Add the model names you want to test
to the Open WebUI LiteLLM virtual key's allowed models. For the Hindsight
pilot, this is the `hindsight-webui` key. The key needs permission for both
`local-auto` and the chosen fallback model because LiteLLM checks fallback
access against the caller's key.

After manual model testing, configure a key-level fallback from `local-auto`
to the selected `vercel-*` model on the Open WebUI virtual key. Do not configure
this as a global fallback: Hindsight's worker key and coding-agent keys should
remain local-only during this trial. Keep `hindsight-worker`'s model access
unchanged. A local-first fallback sends the full prompt, including retrieved
memory, to Vercel when local inference fails. Token Pass requests currently
have zero data retention and are not used for training, but the upstream
serving provider is Wafer and follows its terms.

Grafana can show LiteLLM's external provider latency, token counts, fallback
counts and estimated spend. Treat spend as an estimate and compare it with
Vercel AI Gateway's Token Pass usage meter, which is authoritative for the
subscription allowance. See the [metrics guide](../../system/monitoring-system/custom/litellm/README.md).

## Deployment and secret

Before deploying the PostgreSQL-enabled chart, fill in the ignored
`apps/litellm/postgres-secret.shh.yaml` with two different random passwords and
apply it yourself with `kubectl apply -f apps/litellm/postgres-secret.shh.yaml`.
Use only ASCII letters and digits for the application `password`: it is inserted
into a database URL without URL encoding. Keep the file private. The admin
password initializes PostgreSQL; the application password initializes the
non-superuser `litellm` database owner and is used by the proxy. Passwords are
set only on first database initialization: editing the Kubernetes Secret alone
does not change the database roles and will break authentication. Rotate the
database role password and Secret together when needed.

The single PostgreSQL pod uses a 2 GiB Longhorn claim, retained on Argo prune
or application deletion. Namespace or manual claim deletion can destroy it.
There is no backup workflow for this trial; losing it loses virtual keys and
other database state. PostgreSQL initialization runs only on an empty claim.
LiteLLM waits for PostgreSQL before startup and initializes its schema. This
changes the existing proxy deployment and causes a brief interruption on sync;
database availability and schema migration failures may prevent startup.
After syncing, check both deployments and verify existing master-key traffic
before creating any virtual keys. Keep prompt logging disabled.

Edit the ignored `apps/litellm/secret.shh.yaml` locally and replace the
placeholder with a long random value such as an `sk-` prefix plus 32 random
bytes. Do not commit the file or paste its contents into logs. From repository
root, before the application starts:

```sh
kubectl create namespace litellm --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f apps/litellm/secret.shh.yaml
```

Commit and merge the chart using the normal GitOps workflow. Argo's apps
ApplicationSet discovers it. After sync:

```sh
kubectl -n litellm rollout status deployment/litellm
kubectl -n argocd get application litellm
kubectl -n litellm get pods,svc
```

Missing secret leaves the pod unable to start. Changing the Secret requires a
pod restart to reload the environment variable. The image is pinned by digest
in [values.yaml](values.yaml). A ConfigMap checksum triggers a rollout when its
configuration changes. Prompts are not stored in spend logs. Message logging to
callbacks is disabled, and LiteLLM telemetry is disabled. The local Prometheus
callback records aggregate request, latency, token, fallback and spend metrics,
not request or response bodies. HTTP metadata and errors may still be logged;
avoid verbose/debug logging for normal operation.

## Metrics and diagnostics

LiteLLM's Prometheus callback is enabled alongside Talkback and Hindsight. The
metrics configuration is allowlisted to request counts and failures, end-to-end
and provider latency, streaming time to first token, token throughput, fallback
and cooldown counts, and estimated spend. Labels retain model, deployment,
provider and key alias where useful, but exclude user emails, client IPs, raw
key hashes and end-user identifiers. Prompt storage remains off.

The existing `monitoring-system` application scrapes `/metrics` every 30 seconds
with a dedicated virtual key restricted to that route. Create the key and
Kubernetes Secret before syncing the monitoring changes. The key must never be
the LiteLLM master key. See the [monitoring integration guide](../../system/monitoring-system/custom/litellm/README.md)
for key and Secret setup, validation, and dashboard interpretation.

The `LiteLLM Inference Performance` Grafana dashboard compares requested model
groups and concrete deployment IDs. End-to-end latency includes LiteLLM work
and the provider call; provider latency isolates the upstream inference. Time
to first token is only populated for streaming requests. Token rates describe
work completed, not model quality or GPU utilization. The spend panel is an
estimate and becomes useful for external providers only when LiteLLM has
accurate pricing for their models. Low-traffic p50/p95 values can be noisy.

LiteLLM's `/metrics` endpoint is authenticated. A missing or invalid scrape
Secret makes the Prometheus target fail but does not interrupt inference.
Prometheus samples are aggregate and are not a live per-request trace. Use the
Logs page for individual status and duration, and LiteLLM/worker pod logs for
in-flight failures. The Logs page intentionally has no request/response body
because `store_prompts_in_spend_logs` remains false. Do not enable it globally
for routine diagnostics; use a short synthetic test window if inspecting a
specific request body is necessary.

## Endpoints and checks

LAN endpoint: `https://litellm.lab.paultibbetts.uk/v1`. In Kubernetes:
`http://litellm.litellm.svc.cluster.local:4000/v1`. Traefik follows the
existing lab route and TLS conventions. The hostname is not intended to be
published through Pangolin or external forwarding. LiteLLM health endpoints are
unauthenticated; inference and model-list endpoints require the master key.

Set the shell variable to the value you entered into the secret file without
putting it in shell history. For example, read it silently:

```sh
read -rs 'LITELLM_KEY?LiteLLM key: '; echo
export LITELLM_KEY
export LITELLM_URL=https://litellm.lab.paultibbetts.uk
curl -sS -o /dev/null -w '%{http_code}\n' "$LITELLM_URL/v1/models" # 401 expected
curl -sS -H "Authorization: Bearer $LITELLM_KEY" "$LITELLM_URL/v1/models" | jq '.data[].id'
for model in macbook-qwen; do
  curl -sS "$LITELLM_URL/v1/chat/completions" \
    -H "Authorization: Bearer $LITELLM_KEY" -H 'Content-Type: application/json' \
    -d "{\"model\":\"$model\",\"messages\":[{\"role\":\"user\",\"content\":\"Reply hello.\"}],\"max_tokens\":20,\"stream\":false}" | jq
  curl -sS -N "$LITELLM_URL/v1/chat/completions" \
    -H "Authorization: Bearer $LITELLM_KEY" -H 'Content-Type: application/json' \
    -d "{\"model\":\"$model\",\"messages\":[{\"role\":\"user\",\"content\":\"Reply hello.\"}],\"max_tokens\":20,\"stream\":true}"
done
unset LITELLM_KEY
```

The commands use zsh's silent `read` syntax. Expect nonempty replies and SSE
`data:` events. A successful response alone cannot prove no thinking tokens
were generated: verify the upstream request in a controlled mock test or inspect
request translation without enabling logging of real user content. The isolated
v1.113.1 mock check observed `think: false` for both default aliases. Per-request
parameters may override defaults; do not configure clients to request reasoning.

Configure Open WebUI under admin Connections with OpenAI-compatible base URL
`http://litellm.litellm.svc.cluster.local:4000/v1` and the same key. Remove the RK1 native Ollama connection from saved Open WebUI settings after
the gateway is verified. The in-cluster RK1 Ollama endpoint is retired; direct
MacBook and NUC Ollama clients are separate.

To check restart behaviour, after deployment use `kubectl -n litellm rollout
restart deploy/litellm`, wait for rollout, then repeat the model-list and chat
checks. This is a manual post-deployment test and briefly interrupts the proxy.
Rollback by reverting the Git chart change and syncing Argo; remove the manually
created Secret only if it is no longer needed. This rollback does not restore
the retired cluster Ollama service or its model data.

## Experimental multi-worker pool

The chart enables the experimental `localAuto.enabled` pool. The
`macbook-qwen` and `strata-gaming-pc` IDs remain unchanged; `minimal` is retired.
The old RK1 `assistant` alias is retired so Open WebUI can use that ID for its
personal assistant preset. When enabled, `local-auto` contains the MacBook's
`ollama_chat/muse-glimmer-1.5:latest` and Strata's configured OpenAI-compatible model.
The explicit `macbook-qwen` route retains `qwen3.8:27b`; the models can have
different resource requirements. Both routes reuse the existing endpoints and
Kubernetes Secrets. Install the pool model on the MacBook before testing.
`strata.enabled` must be
true. This is not yet a validated production pool.

`local-auto` prefers the gaming PC (`order: 1`) and uses the MacBook
(`order: 2`) after the PC deployment fails or is unavailable. Least-busy routing
still applies within the same order. Existing session affinity can keep an
already-pinned conversation on its current deployment; new sessions start with
the PC preference. The pool allows up to eight outstanding requests per
LiteLLM deployment and proxy process, including requests waiting at a worker.
The limit is an admission bound, not an inference concurrency setting: a ninth
request selected for that deployment can receive a 429 rather than wait. The
worker receives up to eight requests and manages execution and its local queue.
Strata documents one executing request by default and a server queue; preserve
its existing single-slot settings. Ollama has native model scheduling and
`OLLAMA_NUM_PARALLEL`, `OLLAMA_MAX_LOADED_MODELS`, and `OLLAMA_MAX_QUEUE` server
settings. The MacBook's Ollama 0.40.22 process had none of these explicitly set
when inspected: its MLX runner chooses parallelism according to available memory,
and the documented server queue default is 512. It is therefore not verified to
run exactly one inference at a time. To require one per model and bound the
server-wide queue, configure `OLLAMA_NUM_PARALLEL=1`,
`OLLAMA_MAX_LOADED_MODELS=1` and, for example, `OLLAMA_MAX_QUEUE=8` in the
MacBook Ollama service environment and restart Ollama when convenient. The Mac
service is not managed by this chart; these are manual host settings and do not
turn sharing on. Verify actual running settings and queue behaviour afterward.

Limits are per deployment/process, not per physical worker: explicit aliases,
other proxy processes and direct connections have separate accounting. Native
worker scheduling remains responsible for execution across these paths. The
gateway limit does not bound aggregate worker queue size. Least-busy counts the
pool's outstanding calls, including waiting calls, but cannot see direct or
explicit traffic. Affinity may keep a session on a busy worker. It cannot move a
request after it has joined a worker queue. No shared queue or global FIFO is
provided; adding a worker does not change the client model ID.

The pool uses one retry, a 60-second cooldown, and a one-hour idle
session-affinity TTL. A 502 Bad Gateway is configured to trigger cooldown after
the first failure; 429 and 503 have a high tolerance so temporary congestion is
not normally classified as an outage. Failure mappings and retries are still
subject to LiteLLM behaviour; the first request to a previously unseen offline
worker can fail. If both are offline, the request fails; it is not queued for a
worker to return. After cooldown expiry a new request can try a recovered worker.
The pool does not schedule regular worker
health probes: a request can discover an offline machine, and cooldown expiry
allows another request to try it again. LiteLLM's background model health checks
can issue inference and potentially load models, consume capacity or disturb
sleep; `/health/readiness` and `/health/liveliness` check the proxy, not worker
availability. A retry after streaming has started cannot be assumed to resume a
response. Cooldowns and affinity are in-memory and reset on restart.

LiteLLM's MacBook and Strata routes use 1,800 seconds for both request and
stream timeouts, allowing for native queueing and slow first tokens. Open WebUI's
outbound total timeout is 2,100 seconds, including queueing and generation; it
applies to its other outbound requests too. The repository's Traefik settings do
not override its default unlimited response write and response-header timeouts;
the MacBook Caddy configuration likewise does not set upstream response-header
or read timeouts. Other ingress/tunnel layers, browser connections and clients
may impose shorter limits, and the external worker ingress settings are not
managed here. Connection establishment is governed by client and ingress defaults,
not a separately configured LiteLLM connect timeout. Verify long queued streams
end to end; these settings do not promise unlimited waits.

Affinity uses `x-litellm-session-id` for each conversation turn and tool
iteration. In Open WebUI v0.14.0, edit the existing LiteLLM connection under
admin Settings > Connections and add the per-connection Headers JSON
`{"x-litellm-session-id":"{{CHAT_ID}}"}`. This connection is stored in the
Open WebUI database, so the repository cannot enforce that setting with the
existing chart; retain its current URL and key. Custom headers avoid globally
forwarding user identity to every provider. Check that a non-empty, stable chat
ID is actually sent on tool iterations; calls without one have no affinity.
Other clients must send their own stable session ID. Affinity is best effort:
restarts and expiry clear pins, failover can change models, and same-session
concurrent requests may contend. Verify the actual failover and return-to-pin
behaviour before relying on it.

These are different model deployments. The Strata model currently described by
the operator has a 64K context; neither the MacBook's actual context nor common
vision, tool calling and reasoning formats have been established. `think: false`
applies to MacBook only. Do not advertise a common context size, vision, MCP or
tool support without testing both paths. Clients needing a specific model or
capability should select its explicit ID. Native least-busy does not express a
reliable gaming-PC preference on idle ties, and this configuration does not
filter by capability. Preference, physical-worker accounting, capability
filtering and a defined cross-worker queue need further design; no custom service
is introduced here.

### Mock verification

The pinned LiteLLM 1.113.2 image was tested with two temporary HTTP mock workers,
each serializing requests for three seconds and streaming a short response. Four
simultaneous calls all returned 200: two per worker completed in approximately
3 and 6 seconds. With one mock returning 502, three simultaneous calls completed
on the other in approximately 3, 6 and 9 seconds. Both mocks returning 502
produced a 502; after restoration and the test's 10-second cooldown, four calls
again reached both. A separate test with a one-second stream timeout returned
408 in about two seconds including one retry. These tests used mock queues, not
real Ollama, Strata, Open WebUI, ingress or tool calls; they do not prove the
production end-to-end acceptance test or the real workers' queue bounds.

### Validation after deployment

First render both variants with `helm lint apps/litellm` and `helm template
litellm apps/litellm --set localAuto.enabled=true`. Test the latter only in an
isolated gateway with test credentials and exclusive worker access. The
experiment changes the router strategy globally, so also regression-test
`macbook-qwen`. Do not use real prompts or secrets in logs or Git.

Use a protected shell with `LITELLM_URL` and `LITELLM_KEY` set as described
above. For each model ID below, use a unique session ID and inspect the HTTP
status, timing, response, `x-litellm-model-id` and `x-litellm-call-id` headers;
correlate them with `kubectl -n litellm logs deploy/litellm` and worker logs.
Do not include authorization headers in saved output. For example:

```sh
curl -sS -D /private/tmp/litellm-headers -o /private/tmp/litellm-response \
  "$LITELLM_URL/v1/chat/completions" \
  -H "Authorization: Bearer $LITELLM_KEY" -H 'Content-Type: application/json' \
  -H 'x-litellm-session-id: test-session-01' \
  -d '{"model":"local-auto","messages":[{"role":"user","content":"Reply hello"}],"max_tokens":32}'
cat /private/tmp/litellm-headers
```

Record versions, time, worker state, model IDs, headers, status and observations
for these checks. Repeat streaming with `stream: true` and `curl -N`; inspect
both the stream and worker logs, including cancellation and partial failure.

1. Call `macbook-qwen` and `strata-gaming-pc` separately; identify each worker.
   With both idle, send new `local-auto` sessions and confirm the PC deployment
   serves them. Then make the PC deployment unavailable and confirm the MacBook
   serves a new request in the same model group.
2. Hold a long request open on each `local-auto` deployment in turn and start
   simultaneous new sessions. Repeat with both occupied and measure whether
   the next request fails or waits. Repeat with an explicit request holding each
   worker and `local-auto` arriving, and vice versa. Observe actual worker-side
   active counts and queue depths across aliases. Also test
   direct worker traffic and multiple proxy processes if used.
3. Disconnect each worker in turn, disable Strata inference sharing, and retry
   with both unavailable. Observe errors, retry count, cooldown, latency and
   which deployment is used. Restore each worker and test before and after the
   cooldown expires. A reachable ingress alone does not prove inference works.
4. Send consecutive turns with the same session ID and different IDs; compare
   deployment headers. Repeat through Open WebUI with an MCP tool call and
   multiple tool iterations. Take the pinned worker offline, observe failover,
   restore it, and test where subsequent turns go. Check headers or a controlled
   upstream trace to establish what Open WebUI actually sent.
5. Test native tool calls and MCP end to end, reasoning output, images, streaming,
   cancellation, and representative long prompts on **each explicit route** and
   through the pool. Measure each worker's actual configured context and rejection
   or truncation behaviour, including tool schemas and history. Test failover
   with existing tool results and reasoning history; do not infer compatibility
   from a successful plain-text request.
6. Compare worker CPU/GPU use, loaded models and sleep behaviour over an idle
   period with the gateway running. If investigating background health checks,
   repeat in isolation with probes enabled and inspect request and model-load
   logs. Keep probes disabled if they cause inference or wake the machine.

Upstream references: [LiteLLM routing and affinity](https://docs.litellm.ai/docs/routing),
[router state keys](https://litellm.vercel.app/docs/router/api_reference/state_and_cache_keys),
and [Open WebUI connection headers](https://docs.openwebui.com/reference/env-configuration/).
