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
