# Ollama on the 32 GB RK1

This chart creates one CPU-only Ollama Deployment and a 40 GiB Longhorn model
cache. It is prepared for review; do not commit or sync until reviewed. The
ApplicationSet discovers `apps/ollama`. The chart requires the separately
managed `longhorn-models` StorageClass and a node-specific Talos label. Both the
label and hostname are required, so another RK1 cannot receive the pod even if
it is accidentally given the label.

## Deploy after review

1. Confirm node headroom and review `metal/patches/nodes/ollama-rk1.yaml`. The
   existing Talos initial and normal apply scripts include this patch only when
   applying the shared control-plane configuration to `10.1.21.214`. Run the
   normal configuration workflow from `metal/` when applying all nodes:

   ```sh
   ./scripts/01-generate-config
   ./scripts/10-apply-config
   ```

   To apply only the label to the existing node without reapplying the shared
   configuration to every node, use the existing Talos credentials:

   ```sh
   talosctl --talosconfig ./metal/talosconfig --endpoints 10.1.21.214 \
     --nodes 10.1.21.214 patch machineconfig \
     --patch @./metal/patches/nodes/ollama-rk1.yaml
   kubectl get node talos-1as-xc7 --show-labels
   ```

   Check Talos output and existing labels. The node-specific patch is not added
   to the shared generated configuration; the apply scripts layer it on only
   for the target IP. Update the scripts and selector if that node is replaced.
2. Commit and push the reviewed files using the normal GitOps workflow. Argo CD
   discovers the chart and reconciles the Longhorn config application. Wait for
   `longhorn-models`, then `kubectl -n ollama rollout status deploy/ollama` and
   `kubectl -n ollama get pvc,pods -o wide`. The chart can remain Pending until
   both the label and StorageClass exist.
3. Download exactly the initial model and warm it using the commands below.
   This does not block Argo sync. The post-start hook attempts to warm this model
   if it is already present; it does not download it. The hook stops retrying
   after five minutes, so check `ollama ps` and warm manually if needed.

The initial model is `qwen3.5:0.8b`: the Ollama library marks the family as
supporting tools, but correctness at this size is unproven. The requested
`lfm2.5:1.2b` was not found as an official tool-capable tag. Alternatives are
`qwen3.5:2b`, `ministral-3:3b` and `qwen3.5:4b`. Check the pulled model's
quantisation with `ollama show --modelfile MODEL` or `/api/show`; tags can move.
Only one model stays loaded, and selecting another can evict the fallback.
To change which model is automatically warmed after restart, update the hook in
`templates/deployment.yaml` as well as the client configuration.

## Endpoints and client setup

Within Kubernetes use `http://ollama.ollama.svc.cluster.local:11434` for the
native Ollama API, and `http://ollama.ollama.svc.cluster.local:11434/v1` for
OpenAI-compatible clients. In Open WebUI, add the native base URL under Ollama
connections. A future LiteLLM instance should use its Ollama provider settings.

The Traefik route provides `https://ollama.lab.paultibbetts.uk` on the homelab
network, with `/api` for Ollama's native API and `/v1` for OpenAI-compatible
clients. ExternalDNS targets the existing Traefik DNS name and the route uses
Traefik's default TLS certificate, like other apps in this repository. Once
deployed, check DNS and certificate resolution from a LAN client.

Configure Home Assistant's Ollama integration with the HTTPS base URL, select
the downloaded tool-capable model, and enable Device control. Expose only the
entities required. In Open WebUI, add the same base URL as an Ollama connection,
or use the Kubernetes service URL when Open WebUI runs in the cluster.

The Ollama API has no authentication in this chart. It is intended for the
trusted homelab network; enabling Pangolin or other public forwarding for this
hostname would change its exposure. For local administration you can also use
`kubectl -n ollama port-forward svc/ollama 11434:11434`.

## Models and requests

From the homelab network, after deployment:

```sh
export OLLAMA_URL=https://ollama.lab.paultibbetts.uk
export MODEL=qwen3.5:0.8b
# Pull one model, and list installed and currently loaded models.
curl -sS "$OLLAMA_URL/api/pull" -d "{\"model\":\"$MODEL\",\"stream\":false}"
curl -sS "$OLLAMA_URL/api/tags" | jq
curl -sS "$OLLAMA_URL/api/ps" | jq
# Warm/load, then unload. The empty prompt loads without generation.
curl -sS "$OLLAMA_URL/api/generate" -d "{\"model\":\"$MODEL\",\"prompt\":\"\",\"keep_alive\":-1,\"stream\":false}" | jq
curl -sS "$OLLAMA_URL/api/generate" -d "{\"model\":\"$MODEL\",\"keep_alive\":0,\"stream\":false}" | jq
# Remove an installed model (only after unloading if desired).
curl -sS -X DELETE "$OLLAMA_URL/api/delete" -d "{\"model\":\"$MODEL\"}"
# Basic warm conversation; keep timing fields to calculate throughput.
curl -sS "$OLLAMA_URL/api/chat" -d "{\"model\":\"$MODEL\",\"stream\":false,\"think\":false,\"messages\":[{\"role\":\"user\",\"content\":\"Say hello in one sentence.\"}]}" | jq '{message,load_duration,prompt_eval_count,prompt_eval_duration,eval_count,eval_duration,prompt_tokens_per_second:(.prompt_eval_count * 1000000000 / (.prompt_eval_duration // 1)),generation_tokens_per_second:(.eval_count * 1000000000 / (.eval_duration // 1))}'
```

Durations are nanoseconds. Run the same request twice to compare cold and warm.
Measure streaming time to first token separately with a client timer; a non-streaming
response only gives total timings. Test structured tool calls without executing them:

```sh
curl -sS "$OLLAMA_URL/api/chat" -d '{
  "model":"qwen3.5:0.8b","stream":false,"think":false,
  "messages":[{"role":"system","content":"Use the tool when asked to change a device."},{"role":"user","content":"Turn on the kitchen light."}],
  "tools":[{"type":"function","function":{"name":"set_light","description":"Set a room light on or off","parameters":{"type":"object","properties":{"room":{"type":"string"},"state":{"type":"string","enum":["on","off"]}},"required":["room","state"]}}}]
}' | jq
```

Check for `message.tool_calls` selecting `set_light` with room `kitchen` and
state `on`. For a longer realistic test, repeat with the actual Home Assistant
system prompt and tool definitions, anonymised as appropriate. Record request
length, timing fields, correct tool/arguments, and a no-tool case. Small models
may fail; never assume a syntactically valid tool call is correct.

## Monitoring and recovery

Use existing Grafana/Prometheus and `kubectl top node talos-1as-xc7`,
`kubectl -n ollama top pod`, `kubectl -n ollama get pod`, and
`kubectl describe node talos-1as-xc7` to inspect CPU, memory, pressure and
restarts. Check cAdvisor throttling, OOM/restart metrics and API-server latency
in Prometheus if scraped. No custom exporter is required. Check PVC usage,
Longhorn replica locality and health in Longhorn. Probes only establish API
health, not model availability or successful inference.

One replica can be remote even with best-effort locality. If its disk is lost,
model data can be lost: recreate the PVC if necessary and pull the model again.
The node itself is a single point of failure. The PVC has Argo retention
annotations, but the StorageClass has `Delete` reclaim policy: deleting the PVC
can delete its backing data. Model downloads are not automatic backups.

To roll back, revert the chart and storage-class Git changes and sync through
Argo. The retained PVC may need explicit manual deletion if removing the cache is
intended; deleting it destroys its contents. Remove the node label separately
through Talos after the workload is gone. No change to existing volumes is
required.

Future NPU work is separate: [chat-rk1](https://github.com/eburgueno/chat-rk1)
documents a Rocket/llama.cpp path with a Rockchip Talos extension and a compatible
runtime. This deployment does not enable or depend on that stack.
