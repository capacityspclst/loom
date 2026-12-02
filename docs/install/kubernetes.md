# Install on AKS or another Kubernetes cluster

This is for a shared install your organisation runs: on Azure Kubernetes Service (the reference), or any conformant cluster (EKS, GKE, OpenShift, on-premises). You use Helm directly instead of the bootstrap script.

> The enterprise profile is the starting point for a production install, not a finished product. Read [Known gaps](../../deploy/README.md#known-gaps) before you plan a rollout.

**Time:** half a day, most of it preparing DNS, certificates, databases and Entra ID.

## Step 1. Gather what you need

| Item | Example | Notes |
|---|---|---|
| A Kubernetes cluster | AKS 1.31+ | 3 nodes with 8 vCPU and 32 GB each is a comfortable start |
| An ingress controller | AKS application routing add-on | Any controller works. Note its IngressClass name |
| A base domain | `posterra.example.com` | Posterra uses `auth.`, `studio.`, `console.`, `gateway.`, `traces.`, `connectors.` and `grafana.` under it |
| A wildcard DNS record | `*.posterra.example.com` → ingress IP | |
| A wildcard TLS certificate | from cert-manager | Stored as a Secret named `loom-tls` in the `loom` namespace |
| A container registry | `myorg.azurecr.io` | For the Posterra console image, which you build |
| PostgreSQL 16+ (optional) | Azure Database for PostgreSQL Flexible Server | Or keep the in-cluster one |
| Redis (optional) | Azure Cache for Redis | Or keep the in-cluster Valkey |
| S3-compatible storage (optional) | any S3 API | For trace payloads. Or keep the in-cluster SeaweedFS |
| A GPU node pool (optional) | `Standard_NC24ads_A100_v4` | For local models. Without one, connect cloud models in the console |
| An Entra ID app registration | | See [Entra ID runbook](../runbooks/entra-id.md) |

Tools on your workstation: `kubectl`, `helm`, `docker` and `git`, signed in to the cluster (`kubectl get nodes` works) and the registry (`docker login`).

## Step 2. Build and push the console image

Posterra's own image is built from the repository. Use a release tag so the image matches the chart:

```bash
git clone https://github.com/capacityspclst/posterra && cd posterra
git checkout v0.4.0
REG=myorg.azurecr.io
docker buildx build --platform linux/amd64,linux/arm64 \
  -f platform-api/Dockerfile -t $REG/loom/platform-api:0.4.0 --push .
```

(If your registry is ACR and the cluster is attached to it, nothing else is needed. Otherwise add a pull secret under `global.imagePullSecrets`.)

## Step 3. Prepare the databases (only if you use managed PostgreSQL)

Create one database and one owner for each service, all with the same names, and allow the `vector` extension:

```sql
CREATE USER keycloak      WITH PASSWORD '...'; CREATE DATABASE keycloak      OWNER keycloak;
CREATE USER langflow      WITH PASSWORD '...'; CREATE DATABASE langflow      OWNER langflow;
CREATE USER litellm       WITH PASSWORD '...'; CREATE DATABASE litellm       OWNER litellm;
CREATE USER langfuse      WITH PASSWORD '...'; CREATE DATABASE langfuse      OWNER langfuse;
CREATE USER loom_platform WITH PASSWORD '...'; CREATE DATABASE loom_platform OWNER loom_platform;
\c langflow
CREATE EXTENSION IF NOT EXISTS vector;
```

On Azure, add `VECTOR` to the server's `azure.extensions` parameter first.

## Step 4. Create the secret

On a laptop, Posterra generates every password itself. In an enterprise install you supply them, usually from Key Vault through External Secrets Operator, as one Secret called `loom-secrets` in the `loom` namespace. Its keys are listed in [`templates/secrets.yaml`](../../deploy/helm/loom/templates/secrets.yaml). The database passwords must match step 3, and `entra-client-secret` holds the Entra app's client secret.

For a first trial you can let Helm generate everything instead: add `secrets: { existingSecret: "" }` to your values file in step 5 and skip creating the Secret, then copy the generated Secret into your vault afterwards.

```bash
kubectl create namespace loom
# with ESO: apply your ExternalSecret that produces loom-secrets
kubectl -n loom get secret loom-secrets   # must exist before step 6, unless Helm generates it
```

## Step 5. Write your values file

Start from [`values-enterprise.yaml`](../../deploy/helm/loom/values-enterprise.yaml) and override every `CHANGE ME` in your own file, for example `my-org.yaml`:

```yaml
global:
  baseDomain: posterra.example.com
  tls:
    enabled: true
    secretName: loom-tls

ingress:
  className: webapprouting.kubernetes.azure.com

platform:
  image:
    repository: myorg.azurecr.io/loom/platform-api
    tag: "0.4.0"

keycloak:
  entraId:
    enabled: true
    tenantId: <directory (tenant) id>
    clientId: <application (client) id>
    groupMappings:
      - { entraGroupId: <object id>, loomGroup: loom-platform-admins }
      - { entraGroupId: <object id>, loomGroup: loom-builders }
      - { entraGroupId: <object id>, loomGroup: loom-viewers }

postgres:
  external:
    host: posterra-pg.postgres.database.azure.com
valkey:
  external:
    host: posterra-cache.redis.cache.windows.net
langfuse:
  s3:
    external:
      endpoint: https://s3.example.com

# No GPU nodes? Turn off local models and connect cloud models in the console.
models:
  vllm:
    mode: disabled
  aliases: []
```

To keep a data service in the cluster instead, set its `enabled: true` (for example `postgres.enabled: true`).

## Step 6. Install

```bash
helm upgrade --install loom deploy/helm/loom -n loom \
  -f deploy/helm/loom/values-enterprise.yaml -f my-org.yaml \
  --wait --timeout 30m
```

Then check:

```bash
kubectl -n loom get pods,ingress
helm test loom -n loom --logs
```

If you have no local model, the model call in `helm test` fails until you connect a cloud provider (see [First steps](first-steps.md#4-connect-a-cloud-model)). Run it again afterwards.

## Step 7. First sign-in

Keycloak creates a local `loom-admin` account for break-glass use. Read its password with:

```bash
kubectl -n loom get secret loom-secrets -o jsonpath='{.data.loom-admin-password}' | base64 -d; echo
```

Open `https://console.posterra.example.com`. Sign in either with Microsoft (if your Entra group is mapped to `loom-platform-admins`) or as `loom-admin`.

Continue with [First steps](first-steps.md).

## Production checklist

- [ ] TLS on every hostname, and HTTP redirected to HTTPS
- [ ] Passwords in your vault, not generated by Helm
- [ ] Managed PostgreSQL with backups and point-in-time restore
- [ ] Entra ID sign-in working, and `loom-admin` kept for break-glass only
- [ ] Console fonts: the console loads its fonts from Google Fonts. Behind a strict egress proxy it falls back to system fonts, which is harmless
- [ ] A named person in `loom-compliance-officers` if you use legal discovery
- [ ] Alerts sent somewhere people read (console **Observability**)
