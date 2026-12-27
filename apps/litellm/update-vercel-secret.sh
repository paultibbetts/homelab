#!/usr/bin/env bash
set -euo pipefail

namespace="litellm"
secret="litellm-vercel-ai-gateway"

if ! command -v kubectl >/dev/null 2>&1; then
  printf 'kubectl is not installed or is not on PATH.\n' >&2
  exit 127
fi

context=$(kubectl config current-context)
if [[ -z "$context" ]]; then
  printf 'No current Kubernetes context is selected.\n' >&2
  exit 1
fi

printf 'Current Kubernetes context: %s\n' "$context"
read -r -p "Replace Secret ${namespace}/${secret} in this context? [y/N] " confirm
case "$confirm" in
  y|Y|yes|Yes|YES) ;;
  *) printf 'Cancelled; Secret was not changed.\n'; exit 0 ;;
esac

printf 'Paste the new Token Pass-only Vercel key (input hidden): ' >&2
IFS= read -r -s VERCEL_AI_GATEWAY_API_KEY
printf '\n' >&2
trap 'unset VERCEL_AI_GATEWAY_API_KEY' EXIT HUP INT TERM

if [[ -z "$VERCEL_AI_GATEWAY_API_KEY" ]]; then
  printf 'The key was empty; Secret was not changed.\n' >&2
  exit 1
fi

printf '%s' "$VERCEL_AI_GATEWAY_API_KEY" \
  | kubectl -n "$namespace" create secret generic "$secret" \
      --from-file=api-key=/dev/stdin --dry-run=client -o yaml \
  | kubectl apply -f -

printf 'Updated Secret %s/%s.\n' "$namespace" "$secret"
