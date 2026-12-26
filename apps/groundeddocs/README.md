# Grounded Docs

The apps ApplicationSet discovers this chart and creates the `groundeddocs`
namespace. Traefik serves the web UI at https://groundeddocs.lab.paultibbetts.uk
and the Streamable HTTP MCP endpoint at https://groundeddocs.lab.paultibbetts.uk/mcp.
Access relies on the lab network and VPN boundary. Anyone who can reach the
service can manage and search its documentation without signing in.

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
