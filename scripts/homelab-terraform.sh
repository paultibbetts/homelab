#!/usr/bin/env bash
set -euo pipefail

case "${1:-}" in
  init|plan|apply) ;;
  *) echo 'Usage: homelab-terraform.sh {init|plan|apply}' >&2; exit 2 ;;
esac

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../external" && pwd)"
# Local backend credentials, shared with the existing Cloudflare setup.
if [[ -f "$root/secrets.sh" ]]; then
  source "$root/secrets.sh"
fi

if [[ "$1" != init && -z "${TF_VAR_gitea_token:-}" && -n "${GITEA_TOKEN_FILE:-}" ]]; then
  TF_VAR_gitea_token="$(<"$GITEA_TOKEN_FILE")"
  export TF_VAR_gitea_token
fi

exec terraform -chdir="$root" "$1"
