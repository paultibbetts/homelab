#!/usr/bin/env bash

set -euo pipefail

CLIENT_ID="openwebui"
DISPLAY_NAME="Open WebUI"
OPEN_WEBUI_URL="${OPEN_WEBUI_URL:-https://open-webui.lab.paultibbetts.uk}"
REDIRECT_URL="${OPEN_WEBUI_URL}/oauth/oidc/callback"
KANIDM_ADMIN="${KANIDM_ADMIN:-}"
BOOTSTRAP_USER="${BOOTSTRAP_USER:-paul}"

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

# Some Kanidm CLI versions report missing entries with exit code zero. Only
# create on an explicit not-found response; authentication and other errors
# must stop the script rather than be treated as missing objects.
get_group() {
  local output
  if ! output=$(run_kanidm group get "$1" 2>&1); then
    printf 'Unable to inspect group %s: %s\n' "$1" "${output}" >&2
    return 2
  fi
  case "${output}" in
    *"No matching group"*|*"No matching entries"*) return 1 ;;
    *"name: $1"*) printf '%s\n' "${output}" ;;
    *) printf 'Unexpected group lookup output for %s; stopping.\n' "$1" >&2; return 2 ;;
  esac
}

for group in openwebui_users openwebui_admins openwebui_family openwebui_developers; do
  if group_info=$(get_group "${group}"); then
    printf 'Group %s already exists.\n' "${group}"
  else
    status=$?
    if [[ ${status} -ne 1 ]]; then exit "${status}"; fi
    run_kanidm group create "${group}"
  fi
done

if ! client_info=$(run_kanidm system oauth2 get "${CLIENT_ID}" 2>&1); then
  printf 'Unable to inspect OAuth client: %s\n' "${client_info}" >&2
  exit 1
fi
case "${client_info}" in
  *"No matching entries"*)
    run_kanidm system oauth2 create "${CLIENT_ID}" "${DISPLAY_NAME}" "${OPEN_WEBUI_URL}"
    client_info=$(run_kanidm system oauth2 get "${CLIENT_ID}")
    ;;
  *"class: oauth2_resource_server_basic"*) ;;
  *) printf 'Unexpected or non-confidential OAuth client; stopping.\n' >&2; exit 1 ;;
esac
case "${client_info}" in
  *"oauth2_rs_origin_landing: ${OPEN_WEBUI_URL}"*) ;;
  *) printf 'Existing client has a different landing URL; inspect it before continuing.\n' >&2; exit 1 ;;
esac
case "${client_info}" in
  *"oauth2_rs_origin: ${REDIRECT_URL}"*) ;;
  *) run_kanidm system oauth2 add-redirect-url "${CLIENT_ID}" "${REDIRECT_URL}" ;;
esac
run_kanidm system oauth2 enable-strict-redirect-url "${CLIENT_ID}"
run_kanidm system oauth2 enable-pkce "${CLIENT_ID}"
run_kanidm system oauth2 update-scope-map "${CLIENT_ID}" openwebui_users openid profile email groups

# A dedicated array claim avoids syncing every Kanidm group into Open WebUI.
run_kanidm system oauth2 update-claim-map-join "${CLIENT_ID}" openwebui_groups array
for group in openwebui_users openwebui_admins openwebui_family openwebui_developers; do
  run_kanidm system oauth2 update-claim-map "${CLIENT_ID}" openwebui_groups "${group}" "${group}"
done

# Add existing accounts without creating people or replacing group membership.
ensure_member() {
  local group="$1" user="$2" group_info field member member_found=false
  group_info=$(get_group "${group}")
  while read -r field member; do
    if [[ "${field}" == "member:" && "${member%%@*}" == "${user}" ]]; then
      member_found=true
    fi
  done <<< "${group_info}"
  if [[ "${member_found}" == true ]]; then
    printf '%s is already a direct member of %s.\n' "${user}" "${group}"
  else
    run_kanidm group add-members "${group}" "${user}"
  fi
}

for group in openwebui_users openwebui_admins openwebui_developers; do
  ensure_member "${group}" "${BOOTSTRAP_USER}"
done
for user in steve wendy; do
  ensure_member openwebui_users "${user}"
  ensure_member openwebui_family "${user}"
done

cat <<EOF
Open WebUI client and groups configured. The client secret was not printed.
Retrieve the existing secret privately when ready (this does not rotate it):
  kanidm system oauth2 show-basic-secret ${CLIENT_ID}${KANIDM_ADMIN:+ -D ${KANIDM_ADMIN}}
Put it in apps/open-webui/oidc-secret.shh.yaml and apply that Secret before sync.
Add family and other developers to openwebui_users as well as their role group.
EOF
