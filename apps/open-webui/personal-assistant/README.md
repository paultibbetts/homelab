# Personal assistant in Open WebUI

Open WebUI v0.14.0 stores models, grants and most sub-agent settings in its
database. The live personal presets and sub-agent settings were reconciled
through its API on 13 December 2026. After the old RK1 `assistant` alias was
removed by GitOps sync, Open WebUI's model list showed Personal Assistant with
the configured `strata-gaming-pc` base. Initial inference and delegation checks
are recorded below; the full acceptance suite is not yet complete.

`agents.json` is the personal registry and source for the specialist prompts,
lead prompt and descriptions. The local `reconcile.py` uses the supported API,
not direct database writes. It plans by default, backs up the entire writable
model export and all model records with mode 0600 before applying, creates four
private presets, updates the private owned `assistant`, and manages the Plane PM
base, its sort-order convention, a clearly marked pagination guidance block appended to its existing prompt,
and instance sub-agent settings. It does not alter Robin, Brain or Food
Assistant and never adds Robin as a delegation target. It aborts on name
ambiguity, unexpected lead ownership,
shared lead/managed models, or an unmanaged model occupying a managed ID. It
preserves other exported fields and does not use the destructive sync API.
Updates are sequential, not transactional; a failure can leave a partial
update. Rerun the plan and inspect the backup before continuing. The lead prompt
will be replaced, so review its current prompt and inherited tool configuration
first. `--apply` also reconciles instance sub-agent settings, but does not
change MCP connections.

## Agent and capability matrix

These are intended capabilities, not verified grants. Under native delegation,
tool IDs, skills and filters come from the parent chat. A row is not a security
boundary and does not imply the agent has its standalone integrations.

| Agent | Base | Intended capabilities | Current evidence / gap |
| --- | --- | --- | --- |
| Personal Assistant (`assistant`) | `strata-gaming-pc` | Conversation, direct search/notes/memory, delegate and synthesise | Direct short inference passed; built-in web search can be enabled per chat |
| Brain | existing `local-auto` | General reasoning and independent second opinions | Existing preset untouched |
| Researcher | `macbook-qwen` | Web search, fetch, evidence and citations | Delegation launched; search requires the parent chat's Web Search toggle and the configured built-in categories |
| Analyst | `macbook-qwen` | Attachments, knowledge, structured analysis | Pass attachments explicitly; no terminal or code execution provisioned |
| Technical Architect | `local-auto` | Documentation, read-only infrastructure and repo analysis | No infrastructure write access is provisioned |
| Code Reviewer | `macbook-qwen` | Read-only source and pull-request review | Gitea MCP exposes search, issue lists and PR lists only; no file or diff tool is currently allowed |
| Plane PM | `local-auto` | Project and work-item management | Only its base changed; its preserved development MCP can mutate Plane |
| Food Assistant | existing preset | Mealie and food workflows | Household MCP currently permits Mealie search and recipe retrieval; Grocy/Foodie tools not verified |
| Robin | existing `local-auto` | Independent family assistant; general-purpose household gateway (Mealie) and web search | Original prompt, avatar, gateway and grants verified unchanged; end-to-end family test pending |

The development MCP connection federates read-only Gitea tools and Plane tools
with write actions under one shared gateway credential. It is not a read-only
connection. Do not attach it to the lead expecting to isolate a reviewer or
researcher from Plane writes. Tool approval must be independently enforced;
prompts and model names are not permissions. A narrowly scoped Gitea read-only
connection with file/diff tools is a follow-up if supported by the adapter.
The existing household Mealie endpoint has two read-only tools; no other food
integration should be assumed. Do not attach unrestricted terminal, machine,
Python, administrative or deployment access to compensate for gaps.

## Native delegation behaviour

Native tools require a saved chat, the instance switch, user permission,
`builtin_tools`, native function calling, and an accessible target listed in
`meta.subagents.model_ids`. This release filters candidate IDs by user access.
An empty model list falls back to the instance default; an omitted `model_id`
uses the current model. Target presets can be selected, but verify their prompt,
parameters and effective tool set end to end before claiming standalone parity.
The child inherits the parent chat's tool IDs, skill IDs, filters, features and
folder context. It keeps only parent `system` and `tool_approval_mode` chat
parameters; it receives only explicitly selected attachments. Sub-agents cannot
delegate recursively. Parallel background sub-agents are supported, but over
`SUBAGENTS_MAX_ASYNC` they fail instead of waiting. Caps are per process.

The upstream default child prompt claims broad workspace access even when tools
are absent. The reconciler replaces it with the safer prompt in the registry.
Prompts do not enforce authorisation. Enabling is instance-wide; existing user
groups have sub-agent permission and the owner confirmed this is acceptable.
Robin's built-in tools are off and she is not a target, but verify her behaviour
with a family account. Effective persisted settings have been set to two
concurrent/background children, eight tool iterations and 12,000 output
characters. Persisted values take precedence over Helm environment seeds;
foreground limit changes require a restart.

## Hardware and routing

The lead's `strata-gaming-pc` route uses the gaming PC's Strata
endpoint. `macbook-qwen` currently maps to `ollama_chat/qwen3.8:27b`; it does
not map to `local-auto`'s `muse-glimmer-1.5:latest`. `local-auto` contains both
workers and selects least-busy with session affinity and native worker queues;
that does not guarantee host placement. MacBook context length and KV settings for the
configured model have not been verified. The PC is reported configured for 64K;
do not infer an effective common window. Child completion is dispatched as a
separate streaming chat; whether parent provider slots are released before a
child waits must be measured on the actual runtimes. Check cancellation,
failure handling and routing logs rather than trusting self-reported placement.
No new inference scheduler or service is supplied.

## Provision and validate

1. Use an API key belonging to the owner of `assistant`; place it
   in a local mode-0600 file. Never commit it. Set up a private mode-0700 backup
   directory outside Git; exports may contain private prompts and access grants.
2. Run a dry run: `python3 apps/open-webui/personal-assistant/reconcile.py
   --token-file /private/tmp/open-webui-api-key --backup-dir /private/tmp/open-webui-backups`.
   Review the current presets and plan, including lead prompt, Robin's existing
   Mealie connection, web-search setting and grants, tools,
   saved instance settings and Robin. Resolve any ownership or name mismatch.
3. Once the configuration and tool permissions have been reviewed, rerun with
   `--apply`. The tool creates an export before its first write. Repeat the plan
   to detect drift; changes made in the UI to registry-owned fields are replaced
   on the next apply. A private local export is not a substitute for a PVC and
   database backup. This is a manual API reconciliation, not an Argo CD Job.
4. Sync the Helm changes through GitOps. Check the old LiteLLM `assistant` ID is
   absent and refresh Open WebUI's model list; verify `assistant` appears as
   Personal Assistant with base `strata-gaming-pc`. Validate effective limits,
   which may require the Open WebUI pod restart, and tool approvals.
5. In saved Open WebUI chats test direct conversation, Brain, research,
   attached documents, code review, Plane, food workflows and parallel work.
   Confirm actual target IDs, output, tool calls, ownership and provider logs.
   Test busy and offline workers, cancellation and no recursive delegation.
   Test Robin as the family user. The owner accepts shared access to tools and
   profiles; confirm Robin's behaviour and intended access. Run a dry run twice
   and verify no drift or duplicates.

The API fixture test `python3 apps/open-webui/personal-assistant/test_reconcile.py`
checks the plan, backup, repeat apply and preservation of all Robin settings
and grants. The
installed Open WebUI v0.14.0 `ModelForm` accepted a private specialist payload
and preserved the registry marker in an isolated schema check. Neither test is
an inference integration test. The live API returned no drift on a second plan.
On 13 December, a short Open WebUI API request to `assistant` returned `4` with
response model `strata-gaming-pc`; a request to `personal-researcher` returned
`Hello!` with response model `macbook-qwen`. Direct non-streaming and streaming
synthetic tool calls to the gaming-PC LiteLLM route produced tool calls. A user
chat successfully dispatched `personal-researcher`, but that child failed after
trying unavailable web tools and reaching the eight-iteration limit. Web Search
was off in that chat and its model built-in categories were also disabled. The
lead and Researcher categories were then enabled while Web Search remains an
opt-in chat toggle. A later saved-chat research task completed without a child
error and invoked `search_web` 13 times and `fetch_url` 13 times. Its report was
delivered to the parent as an internal message, but exceeded the 12,000-character
result limit and was truncated. Confirm the final parent synthesis separately.
The eight-iteration limit counts model tool-call rounds, not individual searches
or fetches; a round can contain multiple calls. Two
synthetic API chats did not create a child, so direct API chat requests should
not be assumed to reproduce the UI's delegation behaviour. Other acceptance
tests and MCP access remain unverified.

References: [Open WebUI v0.14.0 sub-agent source](https://github.com/open-webui/open-webui/blob/v0.14.0/backend/open_webui/utils/subagents.py),
[model API source](https://github.com/open-webui/open-webui/blob/v0.14.0/backend/open_webui/routers/models.py),
[sub-agent documentation](https://docs.openwebui.com/features/chat/agent-tools/),
and the [MCP gateway guide](../../../platform/mcp-gateway/README.md).
