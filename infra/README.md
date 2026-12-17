# Deploy to Azure

`main.bicep` creates these in `rg-aml-assistant` (Japan East): a Container Apps environment, the app, its Entra ID sign-in
settings, a managed identity used only for sign-in, and one role assignment that lets the app call the existing Foundry resource. Commands are for PowerShell; sign in first with `az login`.

## Once

1. Push to `main`. The `image` workflow builds `ghcr.io/johnpaladin/regcite:<commit SHA>`.
2. Check that the `regcite` package is public, so Azure can pull it without credentials. It was public from the first build here
   ([0011](../docs/decisions/0011-ghcr-instead-of-acr.md)).
3. Register the Container Apps provider on the subscription (free):

   ```powershell
   az provider register -n Microsoft.App --wait
   ```

4. Create the Entra app registration at <https://entra.microsoft.com> (needs an admin; reasons in [0013](../docs/decisions/0013-entra-sign-in.md)):
   1. App registrations > New registration: name `regcite`, single tenant, redirect URI type **Web**,
      `https://<app FQDN>/.auth/login/aad/callback`. On a brand-new environment the FQDN is only known after the first deploy, so add it then.
   2. Authentication: tick **ID tokens** only.
   3. API permissions: keep `User.Read` only, then **Grant admin consent**.
   4. App roles > Create app role, twice, for Users/Groups: values `staff` and `compliance`. They must match `src/rag/access.py`.
   5. Enterprise apps > `regcite` > Properties: **Assignment required = Yes**. Assign people and pick their role under Users and groups.
      A changed role applies after the person signs in again. Anyone without a role is treated as `staff`.
5. Deploy once with every real address blocked (`allowedCidrs=192.0.2.1/32`, a documentation-only range).
6. App registration > Certificates & secrets > Federated credentials > Add > **Managed Identity** > `id-regcite-login`.
   Its principal ID must match the `loginIdentityPrincipalId` output. Entra accepts a wrong value without an error; sign-in just fails.

## Deploy or update

`imageTag` is the full commit SHA from the workflow run. `authClientId` is the app registration's Application (client) ID.
`allowedCidrs` is which addresses may reach the sign-in page, comma-separated. There is no default: `any` leaves sign-in as the only
gate, and `192.0.2.1/32` blocks everyone (the emergency switch).

Preview the changes:

```powershell
az deployment group what-if -g rg-aml-assistant -f infra/main.bicep -p "imageTag=<sha>" "allowedCidrs=<your IP>/32" "authClientId=<client ID>"
```

Deploy:

```powershell
az deployment group create -g rg-aml-assistant -f infra/main.bicep -p "imageTag=<sha>" "allowedCidrs=<your IP>/32" "authClientId=<client ID>" --query properties.outputs.url.value -o tsv
```

Do not commit real IP addresses: this repo is public.

## Check

Open `<url>/health` in a browser and sign in; a command-line request without a session is sent to the sign-in page. Expect `status: ok` and `chunks: 109` (106 from the Chinese text, 3 from the fictional compliance document). The first request after idle time is slow because the app scales to zero.
Then try a question at `<url>/docs`; `role` in the response shows which role was applied. If `/ask` returns 502 right after the first deploy, wait a few minutes: the role assignment
takes time to apply. Live logs:

```powershell
az containerapp logs show -n ca-regcite -g rg-aml-assistant --follow
```

## Cost

- Hosting: Container Apps gives each subscription 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million requests free per month.
  At 0.25 vCPU and 0.5 GiB that is 200 hours of running time; scaled to zero costs nothing.
- Sign-in: no separate charge found for the built-in authentication or the managed identity; Entra ID Free is enough when people are assigned one by one.
- With `allowedCidrs=any`, scanners may keep the app awake. Awake all month is roughly NT$470 after the free grant, over the NT$350 budget,
  so watch the replica count after opening it.
- Models: about NT$0.08 per question (list price, 2026-12). The budget alert does not stop spending.

## Remove

Delete the app and its environment. Do **not** delete the resource group: it also holds the Foundry resource.

```powershell
az containerapp delete -n ca-regcite -g rg-aml-assistant
```

```powershell
az containerapp env delete -n cae-regcite -g rg-aml-assistant
```

```powershell
az identity delete -n id-regcite-login -g rg-aml-assistant
```

Then delete the `regcite` app registration in Entra. The role assignment is left behind with an unknown identity. Remove it under the Foundry resource's Access control (IAM) page,
otherwise deploying again fails with `RoleAssignmentUpdateNotPermitted`.
