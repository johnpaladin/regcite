# Deploy to Azure

`main.bicep` creates three things in `rg-aml-assistant` (Japan East): a Container Apps environment, the app, and one role
assignment that lets the app call the existing Foundry resource. Commands are for PowerShell; sign in first with `az login`.

## Once

1. Push to `main`. The `image` workflow builds `ghcr.io/johnpaladin/regcite:<commit SHA>`.
2. Check that the `regcite` package is public, so Azure can pull it without credentials. It was public from the first build here
   ([0011](../docs/decisions/0011-ghcr-instead-of-acr.md)).
3. Register the Container Apps provider on the subscription (free):

   ```powershell
   az provider register -n Microsoft.App --wait
   ```

## Deploy or update

`imageTag` is the full commit SHA from the workflow run. `allowedCidrs` is who may connect, comma-separated.
`/ask` has no sign-in and every question costs money, so there is no default: `any` opens it to everyone.

Preview the changes:

```powershell
az deployment group what-if -g rg-aml-assistant -f infra/main.bicep -p "imageTag=<sha>" "allowedCidrs=<your IP>/32"
```

Deploy:

```powershell
az deployment group create -g rg-aml-assistant -f infra/main.bicep -p "imageTag=<sha>" "allowedCidrs=<your IP>/32" --query properties.outputs.url.value -o tsv
```

Do not commit real IP addresses: this repo is public.

## Check

```powershell
Invoke-RestMethod "<url>/health"
```

Expect `status: ok` and `chunks: 106` (the Chinese text). The first request after idle time is slow because the app scales to zero.
Then try a question at `<url>/docs`. If `/ask` returns 502 right after the first deploy, wait a few minutes: the role assignment
takes time to apply. Live logs:

```powershell
az containerapp logs show -n ca-regcite -g rg-aml-assistant --follow
```

## Cost

- Hosting: Container Apps gives each subscription 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million requests free per month.
  At 0.25 vCPU and 0.5 GiB that is 200 hours of running time; scaled to zero costs nothing.
- Models: about NT$0.08 per question (list price, 2026-12). The budget alert does not stop spending.

## Remove

Delete the app and its environment. Do **not** delete the resource group: it also holds the Foundry resource.

```powershell
az containerapp delete -n ca-regcite -g rg-aml-assistant
```

```powershell
az containerapp env delete -n cae-regcite -g rg-aml-assistant
```

The role assignment is left behind with an unknown identity. Remove it under the Foundry resource's Access control (IAM) page,
otherwise deploying again fails with `RoleAssignmentUpdateNotPermitted`.
