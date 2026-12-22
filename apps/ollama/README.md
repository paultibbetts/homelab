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
3. Pull `nomic-embed-text:v1.5` using the API below after checking available
   PVC space. Model downloads are a separate live operation; the chart does
   not pull or warm models automatically. The first embedding request loads it.

## Embeddings

The RK1 instance is intended for embeddings, not chat. Open WebUI connects
using `http://ollama.ollama.svc.cluster.local:11434` and the model
`nomic-embed-text:v1.5`; see the [Open WebUI guide](../open-webui/README.md)
for its persisted settings and retrieval test. Ollama handles one request at a
time and keeps one model loaded. Other clients can still call its API and load
other models, evicting the embedding model; retiring the LiteLLM route does not
prevent direct chat access. Review any Home Assistant integration using the old
chat model before switching it off.

The Traefik route is `https://ollama.lab.paultibbetts.uk` on the trusted homelab
network. The Ollama API has no authentication; do not expose it publicly. For
local administration, `kubectl -n ollama port-forward svc/ollama 11434:11434`
provides an alternative to the LAN endpoint.

After authorizing live changes, pull and test from the homelab network:

```sh
export OLLAMA_URL=https://ollama.lab.paultibbetts.uk
curl -fsS "$OLLAMA_URL/api/pull" -d '{"model":"nomic-embed-text:v1.5","stream":false}'
curl -fsS "$OLLAMA_URL/api/tags" | jq '.models[].name'
curl -fsS "$OLLAMA_URL/api/embed" -d '{"model":"nomic-embed-text:v1.5","input":"A small test document."}' | jq '.embeddings[0] | length'
```

A positive vector length confirms the embedding endpoint responds, but does not
prove Open WebUI retrieval works. The old chat model remains on the PVC until
explicitly removed; check other clients before deleting it.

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
