# Grounded Docs

The apps ApplicationSet discovers this chart and creates the `groundeddocs`
namespace. Traefik serves the web UI at https://groundeddocs.lab.paultibbetts.uk
and the Streamable HTTP MCP endpoint at https://groundeddocs.lab.paultibbetts.uk/mcp.
Access relies on the lab network and VPN boundary. Anyone who can reach the
service can manage and search its documentation without signing in.

Grounded Docs checks the request hostname and any MCP Origin header. The
[chart values](values.yaml) allow the Open WebUI origin and the internal
Grounded Docs service address alongside the public lab URL. If the gateway
reports a 403, check the Grounded Docs logs for a refused hostname.

The single replica uses the existing Ollama service and
`nomic-embed-text:v1.5` for embeddings. Ensure the model is present using the
procedure in the [Ollama guide](../ollama/README.md). The
[Ollama integration](https://github.com/arabold/docs-mcp-server/blob/v3.7.1/docs/guides/embedding-models.md#ollama)
uses the literal value `ollama` for the required API key field. Public indexing
requires no Kubernetes Secret. Telemetry is disabled.

The 10 GiB `groundeddocs-data` claim uses the default Longhorn StorageClass.
It holds the SQLite index in `/store/data` and configuration in `/store/config`.
The deployment uses Recreate to avoid concurrent writers. The claim has
retention annotations for Argo pruning and Helm uninstall. Back up both
directories together before upgrades. Changing the embedding model requires
[re-scraping libraries](https://github.com/arabold/docs-mcp-server/blob/v3.7.1/docs/guides/embedding-models.md#changing-the-model)
to restore vector search.

After GitOps sync, check the rollout and storage from the repository root.

```sh
kubectl -n groundeddocs rollout status deploy/groundeddocs
kubectl -n groundeddocs get pvc groundeddocs-data
kubectl -n groundeddocs logs deploy/groundeddocs
```

Index a small public documentation source in the UI, then use `search_docs`
from an MCP client to look for a concept using different wording. Check the
logs for embedding errors. Large crawls can delay Open WebUI embedding requests
because both services share Ollama.

## Invalid embedding model at startup

Grounded Docs sends a test embedding to Ollama on first startup. From the
trusted network, check the installed tags and test the same API it uses.

```sh
curl -fsS https://ollama.lab.paultibbetts.uk/api/tags | jq -r '.models[].name'
curl -sS https://ollama.lab.paultibbetts.uk/v1/embeddings \
  -H 'Content-Type: application/json' \
  -d '{"model":"nomic-embed-text:v1.5","input":"test","encoding_format":"float"}' \
  | jq 'if .error then .error else (.data[0].embedding | length) end'
```

If the tag is missing, run `kubectl -n ollama exec deploy/ollama -- ollama pull nomic-embed-text:v1.5`.
Repeat the test and expect 768 dimensions. Kubernetes retries a failed
Grounded Docs container automatically. If the test succeeds but startup
still fails, check the deployed endpoint and model against the chart.

```sh
kubectl -n groundeddocs get deploy groundeddocs -o json | jq -r '
  .spec.template.spec.containers[].env[]
  | select(.name == "OPENAI_API_BASE" or .name == "DOCS_MCP_EMBEDDING_MODEL")
  | "\(.name)=\(.value)"'
```
