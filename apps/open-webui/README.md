# Open WebUI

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
