# Deploying to Azure

One container serves both the API and the built React app (`deploy/Dockerfile`), so the deployment is one URL.

| Resource | Purpose |
|---|---|
| Container Registry (Basic) | holds the image. Built locally with Docker or Colima and pushed: Azure for Students subscriptions may not use ACR Tasks (`BUILD=acr` uses them where allowed) |
| Container Apps (1 vCPU / 2 GiB, max 1 replica) | runs the app with HTTPS; can scale to zero when idle |
| PostgreSQL Flexible Server (Burstable B1ms, 32 GB) | the database |
| Storage account + file share `uploads` | uploaded spreadsheets and scans, mounted at `/data/storage` |

All of it lives in one resource group (`nirmaan-rg`). The Azure for Students subscription allows only a few regions;
UAE North is the closest one with all of the above.

```bash
az login
brew install colima docker docker-buildx && colima start --vm-type vz --vz-rosetta   # if Docker isn't installed
deploy/azure.sh            # first run: creates everything; later runs: rebuild and roll out the current commit
deploy/azure-destroy.sh    # deletes the resource group (everything, including data)
```

- Generated secrets (database password, `SECRET_KEY`, `AADHAAR_SALT`, the three user passwords) are written to
  `deploy/.azure-secrets` (git-ignored, mode 600) and passed to the app as Container Apps secrets.
- The first start loads the synthetic demo dataset (`SEED_DEMO=1`, same as `make seed`) in the background if the
  database is empty. Follow it with `az containerapp logs show -g nirmaan-rg -n nirmaan-one --follow`.
- After the data has loaded, let the app sleep when idle: `az containerapp update -g nirmaan-rg -n nirmaan-one --min-replicas 0`.
  The first request after a quiet spell then takes 10-30 s.
- Production builds hide the login page's one-click test accounts; `VITE_SHOW_TEST_ACCOUNTS=1` brings them back.
