# Azure Kubernetes Service deployment

[The release script](../scripts/deploy_aks.sh) publishes the approved model and API together. AKS pulls a digest from Azure Container Registry (ACR). Each pod reads its model from the image, so the cluster needs no connection to the training registry.

## Prerequisites

Use a dedicated namespace named `diamond` in an existing AKS cluster with Linux amd64 nodes. Use an existing ACR in the same resource group and subscription. Configure [AKS registry integration](https://learn.microsoft.com/azure/aks/cluster-container-registry-integration) for image pulls. The publisher needs registry read and push permissions, permission to obtain user credentials for this cluster, and Kubernetes permissions to read, create, watch and patch Deployments and Services in that namespace. An administrator creates the namespace once.

Install Docker, the Azure CLI and kubectl. Entra-integrated clusters also need kubelogin. Verify the target subscription, cluster connectivity, available rollout capacity and Azure costs before deploying. The script does not provision infrastructure.

## Verify a release locally

```bash
make aks-check > models/preview.yaml
make bundle
make release
docker run --rm -p 127.0.0.1:8010:8000 \
  -e DIAMOND_MODEL_BUNDLE=/models/champion diamond-api:release
```

The preview uses a fictitious digest. Check the container’s /health and compare /model-info with models/release/model.json. Stop the container after inspection. Exports refuse to overwrite existing directories. Use the same new `BUNDLE=models/release-2` argument for both bundle and release targets for a subsequent export.

## Publish and roll out

Run the following from a clean Git checkout after a passing pipeline and serving check. Set each value for the intended environment.

```bash
az login
export AZURE_SUBSCRIPTION_ID='your-subscription-id'
export RESOURCE_GROUP='your-resource-group'
export AKS_CLUSTER='your-cluster'
export ACR_NAME='your-registry'
az account set --subscription "$AZURE_SUBSCRIPTION_ID"
az account show -o table
make deploy
```

The script uses temporary Docker and Kubernetes configuration, exports the current champion, builds an image, pushes it to ACR and resolves the digest. It applies the [Deployment and internal Service](../k8s/api.yaml) and waits up to five minutes for readiness. Keep the release digest, model run ID and Git revision together.

Use an isolated kubeconfig for inspection. Verify the context before making changes.

```bash
export KUBECONFIG="$(mktemp -d)/config"
az aks get-credentials -g "$RESOURCE_GROUP" -n "$AKS_CLUSTER" --file "$KUBECONFIG"
kubectl config current-context
kubectl -n diamond get deployment,service,pods
kubectl -n diamond port-forward service/diamond-api 8010:8000
```

In another terminal check `curl -fsS http://127.0.0.1:8010/model-info` and submit a sample prediction. The Service is ClusterIP only. The API has no built-in authentication. Restrict in-cluster access and add authenticated ingress before exposing it externally.

## Recovery

Inspect pod events for image pull problems and container logs for model load errors. If a release stalls, confirm the previous healthy revision is available in ACR. Run the following with the verified context.

```bash
kubectl -n diamond rollout history deployment/diamond-api
kubectl -n diamond rollout undo deployment/diamond-api
kubectl -n diamond rollout status deployment/diamond-api --timeout=300s
kubectl -n diamond get deployment diamond-api -o jsonpath='{.spec.template.spec.containers[0].image}'
```

Reconnect port forwarding. Confirm the expected digest, run ID, readiness and prediction. Moving the MLflow alias alone leaves running pods unchanged.

## GitHub Actions

Pushes to main and pull requests run verification. Deployment requires a manual **Diamond** workflow dispatch on main with **deploy** selected. Configure the production environment with required reviewers, an [Azure federated credential](https://github.com/Azure/login) bound to that environment, and variables AZURE_CLIENT_ID, AZURE_TENANT_ID, AZURE_SUBSCRIPTION_ID, RESOURCE_GROUP, AKS_CLUSTER and ACR_NAME. The runner needs network access to the cluster and registry.

The deployment job trains and checks the selected revision in a fresh registry. Its run ID differs from the verification run. For a private cluster, use a runner with suitable network access. No subscription credentials or kubeconfig belong in Git.
