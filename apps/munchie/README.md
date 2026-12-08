# Munchie

One replica uses `munchie-data` for the SQLite database and integration state.
Keep the claim across redeployments; Argo CD pruning and application deletion
are disabled for the claim. Namespace deletion or manual PVC deletion can still
remove it. Back up the database regularly and verify restore procedures.

## Before deployment

1. In the Munchie repository, configure Gitea's `PACKAGE_TOKEN`, commit and
   push its image workflow to `main`, and verify the AMD64 image is published.
   The `main` tag is mutable; use a published SHA tag for a fixed version.
   If the package is private, create a registry pull Secret in `munchie` and
   add its name to `spec.template.spec.imagePullSecrets` in the Deployment.
2. Configure the Kanidm `munchie` OAuth client and redirect URI, including the
   `munchie_roles` claim and `family_member` / `administrator` values. Obtain
   its client secret. Verify issuer and discovery URLs against Kanidm.
3. Create the namespace and the `munchie-env` Kubernetes Secret before the
   chart is synced. An ignored local file `munchie-keys.shh.yaml` was generated
   with independent `APP_SECRET_KEY` and `SPARKYFITNESS_CREDENTIAL_KEY` values.
   Securely back up the latter separately from the database, and retain the app
   key securely too. Never regenerate these on redeployment. Add these keys to
   that file's `stringData` without committing it:

   - `OIDC_CLIENT_SECRET`: Kanidm client secret.
   - `GROCY_API_KEY` and `MEALIE_API_TOKEN`: dedicated integration credentials.
   - `GROCY_MEALIE_SYNC_API_KEY`: the sync service's `AUTH_SECRET`.
   - `FOODIE_NUTRITION_API_TOKEN`: exactly Foodie's
     `MEALIE_ENRICHER_NUTRITION_API_TOKEN`.
   - `NTFY_TOKEN`: if the configured topic requires authentication.
   - `SCHEDULED_REMINDER_TOKEN`: a random secret of at least 24 characters if
     configuring an external scheduler; no CronJob is included here.

   Apply it with `kubectl create namespace munchie` (if needed), then
   `kubectl apply -f apps/munchie/munchie-keys.shh.yaml`. Restrict access to
   the local file and the Kubernetes Secret. The ignored file is not deployed
   by Argo CD; securely retain it for recovery. Personal SparkyFitness API keys
   are entered by individual users, not in this Secret.
4. Commit and push the homelab chart for Argo CD to discover. Confirm DNS,
   Traefik TLS, persistent-volume ownership and image pull access.

`/healthz` is used for liveness and readiness: `/readyz` also depends on the
sync service, so using it would remove the entire UI during a sync outage.
Monitor the sync dependency separately. Changing the mutable `main` tag alone
does not restart an existing pod; trigger a rollout or update to a SHA tag.

After deployment, test Kanidm login and role claims, a small product import,
and a low-risk consumption. Verify Grocy, Mealie, sync, Foodie and each user's
SparkyFitness connection and resulting state. These integrations need live
validation before reliance.
