# Hindsight pilot

The apps ApplicationSet discovers this chart in the `hindsight` namespace.
The database and API, optional control plane, LiteLLM callback and Open WebUI
identity forwarding are enabled for the pilot, except for the optional control
plane. The initial rollout is one synthetic test
account. No real household enrolments, external providers or live credentials
are included. Use the normal reviewed GitOps workflow for each stage.

## Architecture

Open WebUI 0.14.3 authenticates the account, including linked Kanidm logins.
The signed account ID travels with a dedicated LiteLLM virtual key. LiteLLM
1.114.2 uses its existing proxy pre-call hook to check both, then calls
Hindsight 1.4.1. Hindsight uses the same gateway with a separate model alias and
key for extraction, consolidation and explicit reflection. Local embeddings
and reranking in the full API image work independently of the chat workers.
One API replica includes the PostgreSQL-backed worker. Startup skips the
generative connectivity check so existing recall can work with workers offline.

The official chart supports an external database and separate workers. The
local chart uses the upstream images with repository Deployment, Secret and
Longhorn patterns. LiteLLM's dedicated PostgreSQL image lacks pgvector. A
separate pgvector PostgreSQL 17 pod avoids modifying the gateway database,
sharing its small claim or coupling migrations. The non-superuser database
owner runs migrations. The 10 GiB claim has prune and deletion protection.
The full API image bundles embedding and reranking models, so Hindsight does
not need a separate in-cluster Ollama service. These models still use CPU and
memory on the Hindsight pod.
The API requests 1 GiB and 500m CPU, with 4 GiB and two CPU limits. Measure
actual headroom before use. Model downloads and cold starts can delay readiness.
Check the initial image and model cache behaviour on ARM64.

The chart uses Hindsight's built-in API-key tenant extension. This gives a
single authenticated schema and the key can access **every bank**. Access
control lives at the LiteLLM hook. The API has no ingress route, and the
database and API have restrictive NetworkPolicies. Verify controller
enforcement and restrict namespace workload creation and port-forward access.
The optional control plane has its own login key, access to all banks and
port-forward only access. Administrators alone should have either key.
The shared MCP gateway credentials are unsuitable for private memory.

Logical policy lives in the sibling
[ai-system memory deployment](../../../ai-system/deployments/memory/README.md).
Record the reviewed ai-system revision in the rollout record. Use its policy
directly with the local reconciler, following the manual Open WebUI preset
workflow. The generated configuration contains private bindings and is kept in
a Kubernetes Secret. Git never receives the compiled policy or learned data.

## Phase 1 deployment

**Before merging the pilot**, complete step 1 and review all outbound
connections as described in step 6. For a first installation with empty
ignored Secret placeholders, run the following from the repository root.
Choose a new private directory outside Git. Supply the verified Open WebUI
account UUID and LiteLLM master key at the prompts.

```sh
pilot_dir="$HOME/.hindsight-pilot"
python3 apps/hindsight/prepare_pilot.py "$pilot_dir" --create-keys
```

The helper creates the two restricted LiteLLM keys in step 2. It saves them
as `hindsight-worker` and `hindsight-webui` in the private directory with mode
0600. It never prints or saves the master key. Use the contents of
`hindsight-webui` for the saved Open WebUI connection in step 6. If a request
fails after the first key is saved, retry using the same directory. The helper
verifies saved keys and refuses to replace an existing alias. If you already
have both keys, omit `--create-keys` and enter them at the prompts.

The helper prepares the three ignored Secret files, generates one opaque
principal and compiles its policy from the sibling ai-system checkout. It
also writes the private bindings and API key for the reconciler. It makes
no cluster changes. Keep the private directory for future updates and do
not rerun the helper against an existing database. Apply all three Secrets
before merging. Missing Secrets prevent the replacement pods from starting.
Complete the rollout and bank reconciliation before testing. For a staged
rollout, sync the database and API first, then the callback and identity
forwarding. The steps below also describe manual preparation.

1. Review the existing LiteLLM and Open WebUI settings, backups and live version
   pins. Confirm the network controller and Longhorn backup target work. Use a
   private working directory outside Git, mode 0700, with files mode 0600.
   Use synthetic data throughout. Check that the test account has private
   chats, a verified account UUID and no shared permissions. Review Kanidm
   account linking, including the current email merge setting. Use a fresh
   opaque UUID for the principal and record the mapping privately.
2. Use the existing LiteLLM admin workflow to create two distinct restricted
   virtual keys. For Hindsight use a key with alias `hindsight-worker`, models
   `["local-auto"]` and key-specific aliases `{"hindsight-local":"local-auto"}`.
   Confirm a synthetic Chat Completions request for `hindsight-local` resolves
   to the pool, and verify structured extraction with the active worker. If
   needed, point that key's alias and allowlist at a single existing local
   model. For Open WebUI use a separate server-held key with the three eligible
   local chat models. When the Vercel models are enabled, add their `vercel-*`
   names to this key for manual testing. Those direct Vercel model calls are
   not automatically memory-enriched or retained by the pilot. A `local-auto`
   request that falls back to Vercel still carries any memories retrieved
   before LiteLLM routed the request. Limit both keys to inference routes and
   check they cannot manage keys or configuration. Keep the master key out of
   both clients.
   Do not enrol the worker key, Talkback or any shared master key.
3. Fill the ignored `apps/hindsight/secret.shh.yaml` placeholder with distinct
   random values for `postgres-admin`, `postgres-password`, `api-key` and
   `control-plane-key`, plus the worker key in `litellm-key`. Use only ASCII
   letters and digits for the database password inserted into the URL.
   Create the namespace and apply the Secret before enabling the chart.
   Database credentials initialise once. Rotate roles and Secrets together.
   An interrupted first initialisation can leave a partial database. Inspect
   the logs and protect the claim before recovery.

   ```sh
   kubectl create namespace hindsight --dry-run=client -o yaml | kubectl apply -f -
   kubectl apply -f apps/hindsight/secret.shh.yaml
   ```

4. Sync the Hindsight chart. Check the PostgreSQL
   and API rollouts. Verify the application role can migrate and the API can
   recall while the inference workers are offline. A missing database, image
   pull problem or failed migration can delay startup. Inspect the logs privately.
   Start a loopback-only port forward and confirm a request to
   `/v1/default/banks` without credentials returns 401.

   ```sh
   kubectl -n hindsight rollout status deploy/hindsight-postgres
   kubectl -n hindsight rollout status deploy/hindsight
   kubectl -n hindsight port-forward svc/hindsight 8888:8888
   ```

5. In the private directory save the API key alone in `api-key`. Create
   `bindings.json` with one entry. Substitute the SHA-256 hex digest of the
   exact Open WebUI virtual key bytes without a newline, the verified account
   ID and the opaque principal UUID. Keep this mapping stable across devices.
   Do not use email, display name, role, model name or the chat ID as identity.

   ```json
   [
     {
       "source": "webui",
       "key_sha256": "<64 hex characters>",
       "subject": "<Open WebUI account UUID>",
       "role": "pilot",
       "models": ["local-auto", "macbook-qwen", "strata-gaming-pc"],
       "scopes": {"personal": "<principal UUID>"},
       "write": "personal"
     }
   ]
   ```

   From the repository root, set `pilot_dir` to that directory. Run the plan,
   inspect the reviewed inputs and repeat with `--apply`. Use a fresh output
   filename for each apply. A second plan should report the bank current.
   The reconciler creates missing banks and patches only the managed retention
   settings. It verifies the effective configuration. There is no delete or
   memory import step. A failed apply can leave partial bank updates. Replan
   before publishing a new policy.

   ```sh
   python3 apps/hindsight/reconcile.py ../ai-system/deployments/memory/policy.json \
     "$pilot_dir/bindings.json" "$pilot_dir/api-key" "$pilot_dir/policy.json"
   ```

6. Review **all** Open WebUI outbound connections first. The upstream forwarding
   switch is global. It can send a signed JWT containing user ID, name, email,
   role and timestamps, plus separate chat metadata, to other backends. The
   token has no audience and can be replayed during its 30-second lifetime.
   Only proceed with trusted endpoints. Check custom headers, tools, filters,
   tethered connections and user-managed providers. Keep forwarding disabled
   if an untrusted recipient could receive a token. Use an isolated test instance
   in that case. Review the existing saved connection and preserve its model IDs
   and grants. Use the dedicated server-side key for the trusted connection.
   Never give it to browsers, tools or individual users. Check that no other
   path can send arbitrary requests with this credential.

7. For manual preparation fill the ignored `apps/open-webui/memory.shh.yaml` and
   `apps/litellm/memory.shh.yaml` placeholders with the same fresh random JWT
   signing secret of at least 32 bytes. In the LiteLLM Secret also put the
   Hindsight API key and the compiled JSON as the string value of `policy`.
   Apply both manually. Check permissions, never log the files or use a
   command-line secret argument. Enable `memory.enabled` in LiteLLM, sync and
   check unrelated chat and radio traffic. Then enable `memory.forwardIdentity`
   in Open WebUI and sync. Both deployments use Recreate, so schedule a short
   interruption. Changing the Secrets requires restarting affected pods.

   ```sh
   kubectl apply -f apps/litellm/memory.shh.yaml
   kubectl apply -f apps/open-webui/memory.shh.yaml
   kubectl -n litellm rollout status deploy/litellm
   kubectl -n open-webui rollout status deploy/open-webui
   ```

## Behaviour and privacy

The SDK integration wraps client completions and its logging callback skips
streams. The proxy hook operates once before routing, independent of streaming,
fallback and provider retries. It verifies the authenticated key fingerprint,
the signed subject, issuer, lifetime and configured models. It never accepts a
bank from the request. An unknown key or subject bypasses memory. The same
server-side identity can use multiple assistants. Agent-specific privileges
require separate trusted credentials. The upstream model name alone cannot
distinguish two assistants. No policy is inferred from chat text.

Recall uses the configured native budget, fact types and token cap. The hook
bounds context size and elapsed time, keeps the original instructions and adds
untrusted hints. Voice uses low-budget recall without reflection. Thorough
uses higher recall budgets. Reflection is an explicit API operation only.
The latest plain user turn is the only query. Tool follow-ups, non-text turns,
excluded strings, route overrides and requests with `metadata.memory=false`
bypass memory. A leading `No memory` also bypasses it. Use an unenrolled key for
sensitive work. A single bypass does not remove earlier material from chat history.

Automatic writes use a deliberately narrow allowlist of short English statements
such as “I prefer violet notebooks.” The hook submits one statement in a
bounded background task and never submits a transcript, tool output, system
prompt, assistant reasoning or attachment. A cancellable request can still
retain its user statement. The API stores extracted facts and operational data.
Raw document and chunk text storage is disabled. Temporary queue payloads,
errors, inference traces and backups may still contain personal material.
Missions guide extraction. Pattern matching cannot reliably detect secrets or
distinguish all sensitive facts. Use synthetic data until the privacy review.
Stable operation and document IDs per bank and normalised statement deduplicate
replays. This can also suppress a later reaffirmation. An ambiguous submission
is retried once. The worker retries transient processing failures. An outage
before acceptance, queue saturation or a proxy restart can lose a write.
Check failed operations before retrying. No shared default or cross-user
fallback is used.

The API receives recall queries and eligible statements. Hindsight sends
extraction and consolidation prompts through LiteLLM. The chat provider sees
injected hints along with the normal conversation. Both in-cluster hops use
HTTP. Existing inference ingress terminates TLS before the LAN hop to the
workers. LiteLLM request metadata may contain signed headers. Restrict
logging, traces and backups. This is a local trial, not enforced local-only
privacy. Before adding external providers, enforce approved destinations for
both the worker key and memory-enabled chat keys, including all aliases,
fallbacks and overrides. Reject unapproved destinations before enrichment.

## Demonstration and monitoring

Use the [acceptance cases](../../../ai-system/evals/memory.md) and record
versions, timings and pass/fail decisions. Confirm the worker is available.
In a saved streaming Open WebUI chat, say “I prefer violet notebooks.” Wait
for the operation to complete, then ask “Which notebooks do I prefer?” in
a fresh chat with another authorised assistant. Verify the learned fact in the
bank and check the response uses it. Repeat the statement and check there is
one document. Repeat after a restart of both the API and PostgreSQL and after
an upgrade with a tested backup. With an unenrolled account, expect no hint.
Use a second synthetic account only in a separate approved isolation test.

Use the authenticated API over the port forward for explicit recall, retain,
reflect and inspection. The bank prefix is `/v1/default/banks/<bank>`.
Use `POST /memories/recall` with `{"query":"notebooks","budget":"mid","max_tokens":320}`
or `POST /memories` with `{"async":true,"items":[{"content":"I prefer violet notebooks."}]}`.
Explicit submissions bypass the hook's minimisation, so review the source.
Check `GET /operations`, `GET /documents`, `GET /stats` and `/metrics`.
For an optional administrative UI enable `controlPlane.enabled` and use
`kubectl -n hindsight port-forward deploy/hindsight-control-plane 3000:3000`.
Use the private control-plane key at the loopback address. Stop port forwards
when finished.

Check the API's readiness, worker backlog and failed operations, and LiteLLM
memory warnings. Measure cold and warm latency with the profile timings in
the gateway logs and compare request time to first token with memory disabled.
Check resources with `kubectl top pods -n hindsight` and
`kubectl top pods -n litellm` if metrics are available. Record p50, p95, timeout
rate, peak memory and CPU, disk growth and queue age under representative load.
Verify no prompts, signed headers or tokens appear in collected logs.
During a scheduled test, disable the API by scaling it down with Argo
self-heal paused for that application. Check normal streaming and non-streaming
requests and the bounded timeout. Restore the replica and reconciliation.
With one worker offline, check ordinary routing and extraction retries. With
both offline, recall can still work but chat requires an available provider.
Restore inference and inspect the queue before resubmitting anything.

## Backup and rollback

Before upgrades and regularly during the pilot, take a logical dump into a
private encrypted backup location. Confirm the backup destination, access and
retention policy. A PVC and configured Longhorn backup target alone do not
prove recoverability. Store the private bindings, keys and policy revision
separately. Verify the dump with `pg_restore --list` and restore a copy into a
fresh isolated pgvector instance with the same roles and extensions. Start
the matching API version, verify access and repeat the isolation and recall
cases before relying on it. Never restore over the running instance.

```sh
umask 077
kubectl -n hindsight exec deploy/hindsight-postgres -- \
  pg_dump -U postgres -Fc hindsight > "$pilot_dir/hindsight.dump"
```

Disable the callback first via GitOps, then disable Open WebUI forwarding and
restore the previous saved connection if needed. Confirm ordinary inference
and Talkback, revoke dedicated keys and remove access to the optional UI.
For a single user, remove their binding, reconcile a new policy and restart
LiteLLM. The stored bank remains. Stop Hindsight by disabling the chart after
checking the backup and claim protection. Keep the existing database credentials
for recovery. Do not downgrade a migrated database in place. Restore a tested
pre-upgrade copy in isolation. Disabling memory does not remove past chat
messages, backups or retained facts.

## Phase 2 and production gates

Wait for pilot evidence and explicit approval before adding household users.
Enrol each new account with a unique principal, check negative isolation cases
and review permission changes. A dedicated harness credential can use the same
principal. For OpenCode, Codex and Pi, point the OpenAI-compatible provider at
the existing LiteLLM endpoint and use a separate key per person, role and
project. Bind the key with `source: "harness"`, the same model allowlist, role,
scopes and optional write scope. Omit the WebUI subject. Use the canonical
repository ID across worktrees. For an engineering key select
`"scopes":{"project":"example"}` and `"write":"project"`. Test a short
“Project lesson: verify migration order” followed by a fresh question from
a reviewer key. A different project must miss. Use dedicated domain or household
maintainer keys for shared contributions. Never copy personal memories to shared
banks. Credentials define permissions, so keep them out of agent-controlled
configuration and restrict autonomous keys to their assigned task. Verify each
harness sends Chat Completions. Responses API traffic bypasses the hook.

The upstream coding integration supports all three harnesses and per-repo
bank routing, but it can ingest sessions and Git history automatically. Leave
it disabled on gateway-managed credentials. Avoid duplicate native memory
features in the pilot. For shared MCP, first establish tenant-specific
credentials or a server-side authorization extension and separate gateway
routes with tool allowlists. A client-supplied bank ID or a shared token
cannot enforce isolation. Keep native MCP disabled until those controls
are tested. Before production, validate model compatibility, offline recovery,
latency, disk growth, backup restores, key rotation and policy revocation.

## Local tests

Use separate temporary Python 3.12 environments. The proxy tests need
`litellm[proxy]==1.114.2` and the sibling policy checkout. The persistence
test needs `hindsight-api-slim[embedded-db]==1.4.1` and a private disposable
`PG0_HOME`. pg0 downloads a local PostgreSQL distribution and starts a fresh
test instance. No live cluster access is needed.

```sh
helm lint apps/hindsight --set enabled=true,controlPlane.enabled=true
helm lint apps/litellm --set memory.enabled=true
helm lint apps/open-webui --set memory.forwardIdentity=true
LITELLM_LOCAL_MODEL_COST_MAP=True LITELLM_TELEMETRY_DISABLED=true python3 apps/hindsight/test_memory.py
PG0_HOME="$(mktemp -d)" python3 apps/hindsight/test_persistence.py
```

The proxy tests use authenticated fixture objects, real request preparation,
an in-process proxy and a mocked provider and memory server. The persistence
test exercises the real API, authenticated access, async idempotence, separate
banks and a PostgreSQL restart with synthetic embeddings, mock extraction and
RRF ranking. Model quality, live authentication, LAN traffic, actual resource
usage and failover require the deployment checks above.

Upstream references

- [Installation and images](https://hindsight.ai/oss/developer/installation)
- [Configuration](https://hindsight.ai/oss/developer/configuration)
- [Models](https://hindsight.ai/oss/developer/models)
- [Tenant extensions](https://hindsight.ai/oss/developer/extensions)
- [Retention](https://hindsight.ai/oss/developer/retain)
- [Documents](https://hindsight.ai/oss/developer/api/documents)
- [MCP](https://hindsight.ai/oss/developer/mcp-server)
- [Coding agents](https://github.com/hindsightai/hindsight/blob/v1.4.1/hindsight-docs/docs-integrations/coding-agents.md)
- [LiteLLM integration](https://hindsight.ai/oss/sdks/integrations/litellm)
- [Proxy hooks](https://docs.litellm.ai/docs/proxy/call_hooks)
- [Virtual keys](https://docs.litellm.ai/docs/proxy/virtual_keys)
- [Open WebUI forwarding source](https://github.com/open-webui/open-webui/blob/v0.14.3/backend/open_webui/utils/headers.py)
