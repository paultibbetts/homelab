#!/usr/bin/env bash

set -euo pipefail

CLIENT_ID="oauth2-proxy"
DISPLAY_NAME="OAuth2 Proxy"
OAUTH2_PROXY_URL="${OAUTH2_PROXY_URL:-https://oauth2-proxy.lab.paultibbetts.uk}"
REDIRECT_URL="${OAUTH2_PROXY_URL}/oauth2/callback"
ACCESS_GROUP="oauth2_proxy_users"
KANIDM_ADMIN="${KANIDM_ADMIN:-}"

admin_args=()
if [[ -n "${KANIDM_ADMIN}" ]]; then
  admin_args=(-D "${KANIDM_ADMIN}")
fi

run_kanidm() {
  if [[ ${#admin_args[@]} -gt 0 ]]; then
    kanidm "$@" "${admin_args[@]}"
  else
    kanidm "$@"
  fi
}

run_kanidm system oauth2 create "${CLIENT_ID}" "${DISPLAY_NAME}" "${OAUTH2_PROXY_URL}"
run_kanidm system oauth2 add-redirect-url "${CLIENT_ID}" "${REDIRECT_URL}"
run_kanidm system oauth2 prefer-short-username "${CLIENT_ID}"

run_kanidm group create "${ACCESS_GROUP}"
run_kanidm system oauth2 update-scope-map "${CLIENT_ID}" "${ACCESS_GROUP}" openid profile email groups

run_kanidm system oauth2 get "${CLIENT_ID}"
run_kanidm system oauth2 show-basic-secret "${CLIENT_ID}"

cat <<EOF

Apply the client secret printed above in:

  platform/oauth2-proxy/templates/secret.shh.yaml

Generate the cookie secret with:

  openssl rand -base64 32 | tr '+/' '-_' | tr -d '=\\n'

Only members of ${ACCESS_GROUP} can use this shared proxy. Add a user with:

  kanidm group add-members ${ACCESS_GROUP} <username>

Add the Kanidm admin option when needed, for example: -D idm_admin.
EOF
