# Open WebUI

## Kanidm SSO

The chart configures the generic OpenID Connect provider in Open WebUI v0.14.0.
The callback is `https://open-webui.lab.paultibbetts.uk/oauth/oidc/callback`;
discovery is `https://auth.cloud.paultibbetts.uk/oauth2/openid/openwebui/.well-known/openid-configuration`.
It uses the confidential `openwebui` client, HTTP Basic client authentication,
S256 PKCE, and `openid profile email groups`. Kanidm grants these scopes only to
`openwebui_users`. Its custom `openwebui_groups` array contains only the four
Open WebUI group names. Open WebUI uses that claim both for roles and group sync,
instead of creating groups for every group in Kanidm's standard `groups` claim.

`openwebui_users` is required for access; `openwebui_admins` confers the admin
role. The `openwebui_family` and `openwebui_developers` groups do not themselves
grant login: add users to `openwebui_users` as well. The script adds the existing
`paul` account to users, admins and developers, and `steve` and `wendy` to users
and family. It creates no person accounts; all three must already exist.
The groups are created in Open WebUI when their first member signs in; create
them manually first if needed to configure access grants before onboarding.
Role and group synchronisation occurs on sign-in; do not assume revoking a
Kanidm membership immediately terminates already-issued Open WebUI sessions.

### Provision and deploy

1. Before sync, ensure local password login works and back up the Open WebUI PVC,
   including the database and `.webui_secret_key`. Record the existing account
   email, role, group memberships, assistant access grants and OAuth settings.
   `ENABLE_OAUTH_PERSISTENT_CONFIG=false` makes OAuth settings come from these
   environment values; any existing database-stored OAuth provider settings
   will no longer be effective while enabled. Other persistent configuration is
   left enabled. Do not reset it.
2. Authenticate with the Kanidm CLI and run the script from the repo root:

   ```sh
   kanidm login -D idm_admin
   KANIDM_ADMIN=idm_admin ./kanidm-open-webui.sh
   ```

   It inspects existing objects, adds only missing direct membership and never
   resets the client secret. It stops if it cannot distinguish a missing object
   from a lookup error or finds an unexpected client. If you customise
   `OPEN_WEBUI_URL`, also update the chart's redirect URL and ingress.
3. Retrieve the client secret privately with
   `kanidm system oauth2 show-basic-secret openwebui -D idm_admin`. Put it in
   the ignored `apps/open-webui/oidc-secret.shh.yaml` placeholder and apply it
   with `kubectl apply -f apps/open-webui/oidc-secret.shh.yaml`. Do this before
   the GitOps sync: a missing Secret prevents the replacement pod starting.
   Do not overwrite `secret.shh.yaml`, which holds the Realtime audio Secret.
   Never commit either file, paste the secret into chat, or run the provisioning
   script with shell tracing enabled.
4. Verify the new discovery document exists and advertises S256, `ES256`, and
   `client_secret_basic`, then commit, merge and sync through the usual workflow.
   Check the Open WebUI Deployment rollout and that password login still works.
   The client-specific discovery document is created by step 2; it cannot be
   checked against the real client before provisioning.

### Link the existing account safely

Email merging is deliberately disabled (`oidc.mergeAccountsByEmail: false`).
Do not sign in with a different Kanidm email first: that would create a separate
account. With the same email, Open WebUI rejects a duplicate while merging is
off. Open WebUI v0.14.0 matches the provider email to the existing account but
does **not** itself check `email_verified`. Before temporarily enabling merging,
verify that the current Open WebUI account's email exactly matches Paul's
Kanidm email, and that untrusted Kanidm users cannot claim or change their email
to another user's address. Inspect the actual Kanidm access controls and claims;
`email_verified` alone is not a substitute for controlling who can set it.

Group sync can remove existing Open WebUI group memberships that are absent
from the IdP claim. Audit existing groups and permissions before the first SSO
login; preserve any intentionally local groups using the supported
`OAUTH_BLOCKED_GROUPS` setting if needed, and test the result. On a successful
login role sync can also change the account's Open WebUI role. Confirm Paul is
in both `openwebui_users` and `openwebui_admins` before signing in.

Only after those checks, set `oidc.mergeAccountsByEmail: true` in Git and sync.
In a separate browser session, use Kanidm sign-in and confirm that the original
account, conversations, models and admin access are present. Then set the
value back to `false` and sync again. The linked provider subject persists;
future SSO logins should use that subject, while local password login remains
available. If email trust cannot be established, leave merging disabled and do
not use SSO for the existing account until a safe supported linking approach is
available. No automatic database edits or account deletion are involved.

### Manual access control and verification

Open WebUI models, assistants, MCP connections and access grants are stored in
its database. This chart does not reset or manage them. Before granting family
access, inspect each item for public/everyone grants and remove those where
inappropriate. Give `openwebui_developers` access to software factory assistants,
development models and the Development Gateway; give `openwebui_family` access
to the intended general, household and Mealie resources. Review inherited
model/provider access, direct connections, workspace tool creation and sharing
permissions as well as tool-server access. Avoid granting users the ability to
create executable tools or make direct connections unless explicitly intended.
Leave unrelated existing assistant settings intact.

The gateway currently uses the same bearer key for household and development
routes; it does not enforce a per-user or per-group boundary. Open WebUI access
grants are therefore essential, and anyone who obtains the shared key and can
reach the gateway can access both routes. Do not distribute that key to family
members; consider separate gateway identities as a follow-up.

Test using distinct permitted developer and family accounts and a Kanidm user
outside `openwebui_users`. Verify the latter cannot authorise the client, family
cannot use or invoke the Development Gateway or development models through UI
or API, and family cannot read another user's private chat. Verify a developer
can access the intended tools, and that only an administrator has admin access.
Do not rely on system prompts or merely hiding a tool in an assistant.

To roll back SSO, set `oidc.enabled: false`, sync and use the existing password
login. The PVC, user accounts, OAuth links, groups and stored settings remain;
disabling SSO does not reverse synchronised group or role changes. The manually
applied Secret is not chart-managed and can be removed separately once no longer
needed. Re-enable any previously used OAuth provider settings deliberately.

## Web search defaults

`webSearch` values seed SearXNG as the provider for a fresh Open WebUI database,
using the internal service URL, language, result count, concurrency and proxy
environment trust specified in the chart. SearXNG's chart enables HTML and JSON.
No Open WebUI administrator key or configuration Job is required.

Open WebUI stores these settings in its database. Once saved, its persistent
values take precedence over subsequent Helm changes; existing installations and
UI changes are not reconciled back to Git. Change saved settings in the admin UI
when needed. Rolling back the chart does not reset saved database settings.

## Realtime speech trial

The chart has an opt-in `realtimeAudio` configuration for the speech-to-speech
Realtime API. It is enabled in the chart for an initial integration test.
The default model query value is `strata-gaming-pc`, configurable in values;
the speech server selects its underlying LLM separately using its own
`--model_name` configuration. Open WebUI will connect to
`wss://speech.cloud.paultibbetts.uk/v1/realtime?model=strata-gaming-pc`.
The ignored `secret.shh.yaml` contains a placeholder:
replace it locally with the Caddy bearer token and apply it with
`kubectl apply -f apps/open-webui/secret.shh.yaml`; never commit it. Set
`realtimeAudio.enabled` to true before deploying. The Secret must exist before
the pod starts. Verify the WebSocket handshake and model parameter acceptance
once the speech server is deployed.

Open WebUI persists audio settings in its database; the environment variables
are initial defaults and do not override existing persisted values. After the
chart is deployed, configure the Realtime provider, base URL, model and token
in the Open WebUI administrator audio settings, or use its supported settings
API. The secret is therefore also stored in the Open WebUI database; protect
its PVC and backups. Do not disable persistent configuration or reset the
database. Confirm the effective settings and test a voice call. The Caddy-to-PC
hop uses unencrypted HTTP on the LAN and requires Windows firewall restrictions.
On rollback set `realtimeAudio.enabled` false and restore the audio settings in
Open WebUI; remove the Secret only when no longer needed.

A single trial instance connects to the existing Ollama service. Argo CD's apps
ApplicationSet discovers this chart and creates the `open-webui` namespace.
After merging, check `kubectl -n open-webui rollout status deploy/open-webui`
and open https://open-webui.lab.paultibbetts.uk. The first account becomes the
administrator, so create it promptly on the trusted LAN. Manage additional
signups in the admin settings.

In admin settings, the initial Ollama connection is
`http://ollama.ollama.svc.cluster.local:11434`. Connection settings are stored
in Open WebUI's database and can be changed in the UI; environment values seed
initial configuration. In admin Settings > Models, open the connection's
Manage dialog and pull `qwen3.5:0.8b`, then select it for a chat. Models are
stored in Ollama's PVC, not this PVC.
Ollama permits one loaded model and one parallel request, so changing models can
cause a cold load and requests can queue.

This uses the pinned slim image: chat and external model connections work, but
local embeddings, speech and document extraction are omitted. Add those only if
needed later. A single instance uses the default Longhorn StorageClass for its
10 GiB database and settings volume. The generated session/encryption key is
stored on that volume; preserve and back it up with the database. PVC retention
annotations protect it from Argo pruning, but deleting the PVC can delete data.

The pod targets the 32 GB RK1 to avoid overloading the two 8 GB nodes. If it is
offline Open WebUI is unavailable. To roll back, revert the chart in Git and
sync; the PVC is retained. Delete the PVC only if its data is no longer needed.

## Trial capability profiles

LiteLLM exposes `minimal` and `assistant`; both currently use the same 4,096
context RK1 model and default to no thinking. They are not separate compute
capacity. The RK1 is a lightweight fallback; `assistant` is provisional and
must not be presented as a capable tool agent until an appropriate provider is
added and tested. A future MacBook backend can be added behind LiteLLM without
changing the Open WebUI connection.

The Open WebUI model profiles and background task switches are stored in its
existing database, not in this chart. In admin Settings > Models, edit both
aliases and save the settings:

- Description for `minimal`: "Restricted always-on RK1 CPU model for short
  conversations and simple tasks. Tools and advanced features are disabled."
- Description for `assistant`: "Provisional assistant using the RK1 fallback;
  advanced tools await a qualified provider with sufficient context."
- Under Features disable vision, file upload, web search, image/video generation,
  code interpreter, terminal and memory. Under Builtin Tools switch off every
  category; ensure Tools, Knowledge, Skills and subagents are empty. Check the
  inherited Model Defaults as well as each saved profile. Leave status updates
  and citations according to preference; they are not guarantees of capability.
- In Advanced Params set max output tokens to 256; leave context at 4096. This
  is an adjustable default, not a guarantee that per-request overrides are
  blocked. Keep system prompts blank or short. LiteLLM sets `think: false` for
  both aliases; verify client parameters do not override it.
- In admin Settings > System Model, turn off title, tag, follow-up and
  autocomplete generation. Disable search/retrieval query generation if not
  using those features. These are instance-wide settings and can be re-enabled
  when stronger providers are available.

The 4,096-token budget includes formatted messages, tool schemas and output;
256 output tokens leaves at most 3,840 for input, with practical overhead.
Open WebUI, LiteLLM and Ollama can each affect context handling. Do not assume
this configuration enforces a 3,840-token preflight or prevents every form of
truncation: those behaviours need explicit end-to-end verification. Begin a
new chat or shorten content when the context limit is reached.

### RK1 calculator qualification (11 December 2026)

Synthetic calls went directly through LiteLLM, without Open WebUI. A small
`add_numbers(a: integer, b: integer)` mock used 299 prompt tokens reported by
Ollama/LiteLLM, including the message, schema and chat template. Three calls
selected the tool with 17 and 23; one returned tool result 40 and the model's
final answer contained 40. Latencies for tool selection were 13.32, 9.12 and
9.31 seconds; the tool-result turn took 5.24 seconds. A no-tool greeting made no
call; an ambiguous request asked for the missing number. However, two invalid
requests called the integer-only function with string arguments (`banana` and
`3.5`). No real tool was executed. A tool executor must validate independently;
this model does not qualify for unattended tool use. Leave both profiles' tools
off until a capable backend is qualified.

The same synthetic addition prompt without the schema reported 27 input tokens;
the observed difference was 272 tokens. This is a whole-request comparison, not
an isolated count of the schema alone. Open WebUI's additional instructions and
tool selection may differ.

A synthetic two-turn memory-in-chat test succeeded with 41 reported prompt
tokens and no reasoning content; a streaming request emitted SSE and a done
marker. This does not establish Open WebUI end-to-end behaviour. The earlier
Open WebUI context error is confirmed as an Ollama HTTP 400, but the original
request was not captured and its cause cannot be proved. Enabled built-in tool
schemas were a plausible contributor. No private conversations or request
bodies were recorded during this investigation.
