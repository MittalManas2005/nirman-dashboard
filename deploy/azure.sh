#!/usr/bin/env bash
# Deploy Nirmaan One to Azure: Container Registry + Container Apps + PostgreSQL Flexible Server + Azure Files.
# Usage: deploy/azure.sh            (first run creates everything; later runs rebuild and roll out a new image)
# Names and generated secrets are kept in deploy/.azure-secrets (git-ignored, chmod 600). Remove: deploy/azure-destroy.sh
set -euo pipefail
cd "$(dirname "$0")/.."
LOC=${LOC:-uaenorth}
RG=${RG:-nirmaan-rg}
STATE=deploy/.azure-secrets

rand() { python3 -c "import secrets,string; a=string.ascii_letters+string.digits; print(''.join(secrets.choice(a) for _ in range($1)))"; }
if [ ! -f "$STATE" ]; then
  umask 077
  cat > "$STATE" <<EOS
SUFFIX=$(python3 -c "import secrets; print(secrets.token_hex(3))")
PG_PASSWORD=$(rand 28)
SECRET_KEY=$(rand 48)
AADHAAR_SALT=$(rand 32)
ADMIN_PASSWORD=$(rand 14)
PM_PASSWORD=$(rand 14)
FIELD_PASSWORD=$(rand 14)
EOS
fi
# shellcheck disable=SC1090
. "$STATE"
ACR=nirmaanacr$SUFFIX; PG=nirmaan-pg-$SUFFIX; ST=nirmaanst$SUFFIX; ENVN=nirmaan-env; APP=nirmaan-one
TAG=$(git rev-parse --short HEAD)-$(date +%s)
log() { printf '\n== %s\n' "$*"; }

log "resource group $RG ($LOC)"
az group create -n "$RG" -l "$LOC" -o none

if ! az acr show -n "$ACR" -o none 2>/dev/null; then
  log "container registry $ACR"
  az acr create -g "$RG" -n "$ACR" --sku Basic --admin-enabled true -o none
fi

log "building image in Azure (nirmaan-one:$TAG)"
az acr build -r "$ACR" -t "nirmaan-one:$TAG" -f deploy/Dockerfile .
IMAGE="$ACR.azurecr.io/nirmaan-one:$TAG"

if az containerapp show -g "$RG" -n "$APP" -o none 2>/dev/null; then
  log "rolling out $IMAGE"
  az containerapp update -g "$RG" -n "$APP" --image "$IMAGE" -o none
  echo "https://$(az containerapp show -g "$RG" -n "$APP" --query properties.configuration.ingress.fqdn -o tsv)"
  exit 0
fi

if ! az postgres flexible-server show -g "$RG" -n "$PG" -o none 2>/dev/null; then
  log "PostgreSQL $PG (Burstable B1ms, 32 GB; takes ~5-10 min)"
  az postgres flexible-server create -g "$RG" -n "$PG" -l "$LOC" --tier Burstable --sku-name Standard_B1ms \
    --storage-size 32 --version 16 --admin-user nirmaan --admin-password "$PG_PASSWORD" \
    --public-access 0.0.0.0 --high-availability Disabled --yes -o none
  az postgres flexible-server db create -g "$RG" -s "$PG" -d nirmaan -o none
fi

if ! az storage account show -g "$RG" -n "$ST" -o none 2>/dev/null; then
  log "storage $ST (file share for uploads)"
  az storage account create -g "$RG" -n "$ST" -l "$LOC" --sku Standard_LRS --kind StorageV2 --min-tls-version TLS1_2 -o none
fi
STKEY=$(az storage account keys list -g "$RG" -n "$ST" --query "[0].value" -o tsv)
az storage share-rm create -g "$RG" --storage-account "$ST" -n uploads --quota 5 -o none

if ! az containerapp env show -g "$RG" -n "$ENVN" -o none 2>/dev/null; then
  log "container apps environment $ENVN"
  az containerapp env create -g "$RG" -n "$ENVN" -l "$LOC" -o none
fi
az containerapp env storage set -g "$RG" -n "$ENVN" --storage-name uploads --azure-file-account-name "$ST" \
  --azure-file-account-key "$STKEY" --azure-file-share-name uploads --access-mode ReadWrite -o none

log "container app $APP"
ENV_ID=$(az containerapp env show -g "$RG" -n "$ENVN" --query id -o tsv)
ACR_PW=$(az acr credential show -n "$ACR" --query "passwords[0].value" -o tsv)
DB_URL="postgresql+psycopg://nirmaan:$PG_PASSWORD@$PG.postgres.database.azure.com:5432/nirmaan?sslmode=require"
YAML=$(mktemp)
trap 'rm -f "$YAML"' EXIT
cat > "$YAML" <<EOY
location: $LOC
properties:
  managedEnvironmentId: $ENV_ID
  configuration:
    activeRevisionsMode: Single
    ingress: { external: true, targetPort: 8000, transport: auto, allowInsecure: false }
    registries: [{ server: $ACR.azurecr.io, username: $ACR, passwordSecretRef: acr-password }]
    secrets:
      - { name: acr-password, value: "$ACR_PW" }
      - { name: database-url, value: "$DB_URL" }
      - { name: secret-key, value: "$SECRET_KEY" }
      - { name: aadhaar-salt, value: "$AADHAAR_SALT" }
      - { name: admin-password, value: "$ADMIN_PASSWORD" }
      - { name: pm-password, value: "$PM_PASSWORD" }
      - { name: field-password, value: "$FIELD_PASSWORD" }
  template:
    containers:
      - name: app
        image: $IMAGE
        resources: { cpu: 1.0, memory: 2Gi }
        env:
          - { name: DATABASE_URL, secretRef: database-url }
          - { name: SECRET_KEY, secretRef: secret-key }
          - { name: AADHAAR_SALT, secretRef: aadhaar-salt }
          - { name: ADMIN_PASSWORD, secretRef: admin-password }
          - { name: PM_PASSWORD, secretRef: pm-password }
          - { name: FIELD_PASSWORD, secretRef: field-password }
          - { name: SEED_DEMO, value: "1" }
          - { name: CORS_ORIGINS, value: "" }
        volumeMounts: [{ volumeName: uploads, mountPath: /data/storage }]
    volumes: [{ name: uploads, storageType: AzureFile, storageName: uploads, mountOptions: "uid=10001,gid=10001,dir_mode=0750,file_mode=0640" }]
    scale: { minReplicas: 1, maxReplicas: 1 }
EOY
az containerapp create -g "$RG" -n "$APP" --yaml "$YAML" -o none
echo "https://$(az containerapp show -g "$RG" -n "$APP" --query properties.configuration.ingress.fqdn -o tsv)"
echo "Demo data loads in the background (a few minutes). Then let it sleep when idle:"
echo "  az containerapp update -g $RG -n $APP --min-replicas 0"
