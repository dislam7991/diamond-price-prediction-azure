#!/usr/bin/env bash
# A release includes one approved MLflow model and its complete runtime.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${AZURE_SUBSCRIPTION_ID:?}" "${RESOURCE_GROUP:?}" "${AKS_CLUSTER:?}" "${ACR_NAME:?}"
[[ $(az account show --query id -o tsv) == "$AZURE_SUBSCRIPTION_ID" ]] || {
    echo "Wrong Azure subscription" >&2
    exit 1
}
[[ -z $(git status --porcelain) ]] || { echo "Release from a clean checkout" >&2; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export KUBECONFIG="$tmp/config" DOCKER_CONFIG="$tmp/docker"
mkdir "$DOCKER_CONFIG"
az aks get-credentials -g "$RESOURCE_GROUP" -n "$AKS_CLUSTER" --file "$KUBECONFIG"
if grep -q kubelogin "$KUBECONFIG"; then
    kubelogin convert-kubeconfig -l azurecli
fi
kubectl auth can-i patch deployments -n diamond
server=$(az acr show -n "$ACR_NAME" -g "$RESOURCE_GROUP" --query loginServer -o tsv)
az acr login -n "$ACR_NAME"
tag="$(git rev-parse HEAD)-${GITHUB_RUN_ID:-$(date +%s)}-${GITHUB_RUN_ATTEMPT:-1}"
image="$server/diamond-api:$tag"
make bundle BUNDLE="$tmp/bundle"
make release BUNDLE="$tmp/bundle" RELEASE="$image"
docker push "$image"
digest=$(az acr repository show -n "$ACR_NAME" --image "diamond-api:$tag" --query digest -o tsv)
ref="$server/diamond-api@$digest"
.venv/bin/python scripts/render_aks.py "$ref" > "$tmp/release.yaml"
kubectl apply -f "$tmp/release.yaml"
kubectl -n diamond rollout status deployment/diamond-api --timeout=300s
actual=$(kubectl -n diamond get deployment diamond-api -o jsonpath='{.spec.template.spec.containers[0].image}')
[[ "$actual" == "$ref" ]] || { echo "Unexpected running image" >&2; exit 1; }
echo "Deployed $ref"
