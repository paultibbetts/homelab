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

The single replica uses LiteLLM's `embed-auto` group. It prefers the MacBook
and falls back to the HomeOps NUC, then the RK1. The virtual key maps the
existing model name to the group, so the stored model specification stays
`nomic-embed-text:v1.5`.
Telemetry is disabled.

The [chart values](values.yaml) limit each embedding request by both chunk
count and character count. A single crawl worker keeps large jobs from
queuing concurrent batches on the NUC. The client timeout allows for a
MacBook retry and a NUC attempt. It can still expire during RK1 fallback.
After changing these settings, check the LiteLLM deployment ID and compare
the time for a short search during a crawl with the time between crawls.
See the [server configuration reference](https://github.com/arabold/docs-mcp-server/blob/v3.7.1/docs/setup/configuration.md#embeddings-embeddings).

## Before merging

1. Check that the MacBook, NUC and RK1 have the same `nomic-embed-text:v1.5` model
   digest and produce compatible 768-dimensional vectors. Check the NUC with
   `curl -fsS https://ollama.cloud.paultibbetts.uk/api/tags`. Use the
   [Ollama guide](../ollama/README.md) for the RK1. On the MacBook, check
   `ollama list` and pull the tag if needed. Verify ai-share allows authenticated
   `POST /api/embed` requests. Use public test content.
2. As a LiteLLM administrator, create a dedicated virtual key via
   `POST /key/generate` with this body. Keep the returned key private.

   ```json
   {
     "key_alias": "groundeddocs-embeddings",
     "models": ["embed-auto"],
     "aliases": {"nomic-embed-text:v1.5": "embed-auto"},
     "allowed_routes": ["/v1/embeddings"]
   }
   ```

3. Fill in the ignored `apps/groundeddocs/secret.shh.yaml` with the virtual
   key and apply it before syncing. Never use the master key here. A missing
   Secret prevents the replacement pod starting. If the gateway refuses to
   create a key for a group that has yet to sync, deploy the LiteLLM change
   first, then create the key and deploy Grounded Docs.

   ```sh
   kubectl apply -f apps/groundeddocs/secret.shh.yaml
   ```

4. Back up the index and sync LiteLLM before Grounded Docs. Both deployments
   use Recreate. The independent applications may sync concurrently, so check
   both rollouts. A temporary gateway outage can interrupt a crawl or delay
   Grounded Docs startup. Recheck the model alias after restoring LiteLLM's
   database or replacing the key.

The 10 GiB `groundeddocs-data` claim uses the default Longhorn StorageClass.
It holds the SQLite index in `/store/data` and configuration in `/store/config`.
The deployment uses Recreate to avoid concurrent writers. The claim has
retention annotations for Argo pruning and Helm uninstall. Back up both
directories together before upgrades. Changing the embedding model requires
[re-scraping libraries](https://github.com/arabold/docs-mcp-server/blob/v3.7.1/docs/guides/embedding-models.md#changing-the-model)
to restore vector search.

After GitOps sync, check the rollouts and storage from the repository root.

```sh
kubectl -n litellm rollout status deploy/litellm
kubectl -n groundeddocs rollout status deploy/groundeddocs
kubectl -n groundeddocs get pvc groundeddocs-data
kubectl -n groundeddocs logs deploy/groundeddocs
```

Index a small public documentation source in the UI, then use `search_docs`
from an MCP client to look for a concept using different wording. Check the
logs for embedding errors. Repeat with ai-share off, then on. With ai-share
off and the NUC available, expect `embed-auto-nuc`. Check the
deployment ID in LiteLLM's request details and measure search and crawl
latency. Confirm a semantic match on an existing library and verify that
an ordinary chat still works. Large crawls on the RK1 can delay Open WebUI
embedding requests. A failed query embedding falls back to full-text search,
so a successful search alone does not prove vector retrieval.

To roll back, revert the Grounded Docs endpoint and key changes first and
verify direct RK1 embeddings. Then remove the LiteLLM group and revoke the
dedicated virtual key. Keep the claim and the existing model name.

## Invalid embedding model at startup

Grounded Docs can send a test embedding during startup. From the trusted
network, check the RK1 tags and test the direct fallback provider.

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
