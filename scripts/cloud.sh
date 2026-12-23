#!/usr/bin/env bash
# Run from the repository root via make. Never export credentials to the Docker build.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
if [[ ! -f .env ]]; then
  echo "Uzupełnij .env według .env.example." >&2
  exit 1
fi
set -a
source .env
set +a
: "${TF_VAR_user_email:?}" "${TF_VAR_billing_account:?}"
if [[ -x .local/google-cloud-sdk/bin/gcloud ]]; then
  export PATH="$PWD/.local/google-cloud-sdk/bin:$PATH"
fi
export CLOUDSDK_CONFIG="$PWD/.local/gcloud"
export CLOUDSDK_CORE_DISABLE_PROMPTS=1
export CLOUDSDK_CORE_DISABLE_USAGE_REPORTING=true
mkdir -p "$CLOUDSDK_CONFIG"
if [[ "$1" == login ]]; then
  exec gcloud auth login "$TF_VAR_user_email" --brief
fi

if [[ "$(gcloud auth list --filter='status:ACTIVE' --format='value(account)')" != "$TF_VAR_user_email" ]]; then
  echo "Brak właściwego konta. Uruchom make login." >&2
  exit 1
fi

tf() {
  local token
  token="$(gcloud auth print-access-token)"
  GOOGLE_OAUTH_ACCESS_TOKEN="$token" terraform -chdir=infra "$@"
}
out() { terraform -chdir=infra output -raw "$1"; }
tf init -input=false -no-color >/dev/null
image="$(out deployed_image 2>/dev/null || true)"
[[ "$image" == *-docker.pkg.dev/* ]] || image=""
case "$1" in
  up)
    # Bootstrap project, APIs and registry before building a revision.
    account="$(gcloud billing accounts describe "$TF_VAR_billing_account" --format='value(displayName,open)')"
    printf 'Konto rozliczeniowe: %s\n' "$account"
    [[ "$account" == *True || "$account" == *true ]] || exit 1
    # Never bootstrap a new service role with an old image.
    if [[ -z "$image" ]]; then
      # A new project's IAM grants may not have reached Artifact Registry yet.
      bootstrap_log="$(mktemp "$CLOUDSDK_CONFIG/bootstrap.XXXXXX")"
      if ! tf apply -input=false -auto-approve -no-color -var="image=$image" 2>&1 | tee "$bootstrap_log"; then
        if ! grep -q 'artifactregistry.repositories.create.*denied' "$bootstrap_log"; then
          exit 1
        fi
        echo "Ponawiam przygotowanie repozytorium po propagacji uprawnień Google Cloud."
        sleep 35
        tf apply -input=false -auto-approve -var="image=$image"
      fi
    fi
    project="$(out project_id)"
    region="$(out region)"
    tag="$(out image_base):$(date -u +%Y%m%d%H%M%S)"
    gcloud builds submit . --project="$project" --region="$region" \
      --gcs-source-staging-dir="gs://$(out staging_bucket)/source" \
      --service-account="projects/$project/serviceAccounts/$(out build_sa)" \
      --substitutions="_IMAGE=$tag" --suppress-logs --config=cloudbuild.yaml
    tf apply -input=false -auto-approve -var="image=$tag"
    ;;
  down)
    tf destroy -input=false -auto-approve -var="image=$image"
    ;;
  plan) tf plan -input=false -var="image=$image" ;;
  status) terraform -chdir=infra output ;;
  proxy)
    exec gcloud run services proxy news-api --region="$(out region)" --project="$(out project_id)" --port=8081
    ;;
  cloud-test)
    project="$(out project_id)"
    url="$(out api_url)"
    [[ "$url" == https://*.run.app ]] || exit 1
    .venv313/bin/python scripts/smoke.py "$url" "$project" "$(out region)"
    ;;
  *) exit 2 ;;
esac

