# LiteLLM inference gateway

Single stateless LiteLLM Proxy using the existing Ollama service. `minimal` and
`assistant` both route to `qwen3.5:0.8b` with `think: false`. They are aliases,
not separate models or concurrent capacity. Ollama handles one request at a
time; clients can queue behind each other. The gateway uses no database or
Redis; dynamic virtual-key and UI configuration features requiring a database
are not enabled. All clients share the master key, which is an administrator
credential: use only on the trusted homelab network.

`macbook-qwen` is a separate trial route to `qwen3.8:27b` via
`https://macbook-ollama.cloud.paultibbetts.uk`. It requires the manually created
`litellm-macbook-ollama` Secret with key `MACBOOK_OLLAMA_API_KEY`; no value is
stored in Git. Enable ai-share on the MacBook before using this route. When it
is off, requests fail; `minimal` and `assistant` remain on the RK1. There is no
automatic fallback. LiteLLM verifies HTTPS to the ingress normally, but the
ingress forwards to the MacBook over HTTP: the token and conversation content
are exposed on that LAN hop and the ingress cannot authenticate its upstream.
This is an explicitly accepted trial limitation. Restore verified upstream TLS
before relying on end-to-end encryption. Streaming, tool calls, provider
availability and the ingress source address still require end-to-end testing.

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

## Deployment and secret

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
pod restart to reload the environment variable. The image is pinned to the ARM64
manifest of LiteLLM v1.113.1. A ConfigMap checksum triggers a rollout when its
configuration changes. Prompts are not intentionally logged; no external
logging callbacks are configured, and telemetry is disabled. HTTP metadata and
errors may still be logged; avoid verbose/debug logging for normal operation.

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
for model in minimal assistant; do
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
`http://litellm.litellm.svc.cluster.local:4000/v1` and the same key. Keep its
native Ollama connection until this gateway is verified. Home Assistant's native
Ollama integration may continue using Ollama directly.

To check restart behaviour, after deployment use `kubectl -n litellm rollout
restart deploy/litellm`, wait for rollout, then repeat the model-list and chat
checks. This is a manual post-deployment test and briefly interrupts the proxy.
Rollback by reverting the Git chart change and syncing Argo; remove the manually
created Secret only if it is no longer needed. Ollama and its PVC are separate.

## Experimental multi-worker pool

The chart enables the experimental `localAuto.enabled` pool. The
existing `macbook-qwen`, `strata-gaming-pc`, `minimal` and `assistant` IDs remain
unchanged. When enabled, `local-auto` contains the MacBook's
`ollama_chat/qwen3.6:35b-mlx` and Strata's configured OpenAI-compatible model.
The explicit `macbook-qwen` route retains `qwen3.8:27b`; the models can have
different resource requirements. Both routes reuse the existing endpoints and
Kubernetes Secrets. Install the pool model on the MacBook before testing.
`strata.enabled` must be
true. This is not yet a validated production pool.

LiteLLM's least-busy counters
include the model group, while `max_parallel_requests` is per deployment and
per proxy process. The explicit routes and `local-auto` are separate
deployments, so an explicit request can overlap a `local-auto` request on the
same worker. Direct connections to Ollama or Strata bypass LiteLLM altogether.
The experimental caps of one therefore do not enforce one request per physical
worker. A single replica and Recreate rollout avoid overlapping pods, but do not
establish that the image runs only one proxy process. Redis shares some router
state, but does not turn these per-process caps or per-group counters into a
physical-worker semaphore. Do not assume repeated model IDs across groups fix
this: deployment-ID collisions can alter registry behaviour and must be tested.
Hide the explicit models in Open WebUI and use `local-auto` for normal traffic
to reduce accidental overlap. This does not prevent clients from calling the
explicit IDs or reaching workers directly. Enforcement needs a proven worker-side
limit, or shared admission and occupancy
accounting that covers every access path. Explicit traffic must also contribute
to automatic routing's busy signal. Until then, direct or explicit requests can
overlap pool requests and cause them to queue or fail at the worker.

The experiment selects native `least-busy`, one retry, a 60-second cooldown,
and a one-hour idle session-affinity TTL. It does not schedule regular worker
health probes: a request can discover an offline machine, and cooldown expiry
allows another request to try it again. LiteLLM's background model health checks
can issue inference and potentially load models, consume capacity or disturb
sleep; `/health/readiness` and `/health/liveliness` in the Deployment check the
proxy, not worker availability. Do not enable model probes without measuring
those effects. Actual retry, cooldown, busy-response and failover behaviour
must be tested with the pinned image; a retry after streaming has started cannot
be assumed to resume a response. If both workers are busy, the experimental
per-deployment caps are intended to reject rather than queue, but the precise
response and retry timing remain unverified. Limits and cooldowns are local to
this instance; restarts lose in-memory state.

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
is introduced here. Once the pool is made safe, adding a compatible worker to the
model group would leave the `local-auto` client ID unchanged.

### Validation after deployment

First render both variants with `helm lint apps/litellm` and `helm template
litellm apps/litellm --set localAuto.enabled=true`. Test the latter only in an
isolated gateway with test credentials and exclusive worker access. The
experiment changes the router strategy globally, so also regression-test
`minimal` and `assistant`. Do not use real prompts or secrets in logs or Git.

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
   With both idle, send multiple new `local-auto` sessions and record the chosen
   deployments. This is a selection test, not proof of a preference.
2. Hold a long request open on each `local-auto` deployment in turn and start
   simultaneous new sessions. Repeat with both occupied and measure whether
   the next request fails or waits. Repeat with an explicit request holding each
   worker and `local-auto` arriving, and vice versa. Observe actual worker-side
   active counts; this is the expected cross-alias blocker above. Also test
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
