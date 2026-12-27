# LiteLLM metrics

The `monitoring-system` chart owns the LiteLLM `ServiceMonitor` and Grafana
dashboard, following the existing integration-specific `templates/<name>` and
`custom/<name>` layout. The monitor selects the LiteLLM ClusterIP Service in
the `litellm` namespace. It authenticates to `/metrics` using a dedicated
LiteLLM virtual key; it does not use the gateway master key.

## Prepare the scrape key

In LiteLLM at `/ui`, create a virtual key with alias `prometheus-metrics` and
the only allowed route `/metrics`. Do not grant model routes. Keep the returned
key private. Apply it as a Secret in the ServiceMonitor's namespace before
syncing the monitoring change:

```sh
read -rs 'LITELLM_METRICS_KEY?Paste the metrics-only LiteLLM key: '
echo
printf '%s' "$LITELLM_METRICS_KEY" \
  | kubectl -n monitoring-system create secret generic litellm-metrics-auth \
      --from-file=token=/dev/stdin --dry-run=client -o yaml \
  | kubectl apply -f -
unset LITELLM_METRICS_KEY
```

The secret value is passed through standard input and is not written to shell
history or printed. Never commit it or use the LiteLLM master key. If the Secret
is absent or the key cannot call `/metrics`, Prometheus reports the target as
down; inference requests continue normally.

## Check collection

After Argo CD syncs the LiteLLM and monitoring applications:

```sh
kubectl -n argocd get applications litellm monitoring-system
kubectl -n monitoring-system get servicemonitor litellm
kubectl -n monitoring-system get secret litellm-metrics-auth
```

Open Prometheus **Status → Targets** and check that the `litellm` target is
`UP`. Then open Grafana's **LiteLLM Inference Performance** dashboard. The
dashboard is supplied by a ConfigMap discovered by the existing Grafana
dashboard sidecar.

Make one non-streaming embedding request and one streaming chat request through
LiteLLM. The dashboard should show request volume and provider latency for the
embedding deployment ID, and time to first token for the streaming deployment.
Exercise a permitted fallback only with a synthetic request in a planned test;
the fallback panels should then identify the requested model and fallback.

## Read the panels

- **End-to-end latency** includes the gateway and provider. **Provider latency**
  is the time spent waiting for the upstream inference service.
- **Time to first token** measures how long a streaming caller waits for the
  first generated piece of text. It is absent for non-streaming requests.
- **Token throughput** is input and output tokens completed per second. It
  varies with request size and is not a pure benchmark of a model or machine.
- **Fallbacks** show whether a different deployment served a request. Compare
  this with deployment IDs and provider latency when investigating an outage.
- **Estimated spend** depends on LiteLLM's provider pricing data. Treat it as
  unconfigured or approximate for local models.

Prometheus histograms need enough requests to make percentiles representative.
With little traffic, p50 and p95 can jump around or be absent. Prometheus
metrics do not contain prompt or response text and do not show GPU utilization.
Use gateway and worker logs to investigate individual errors or in-flight calls.
