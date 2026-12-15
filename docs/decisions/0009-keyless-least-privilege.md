# 0009. No API keys; least-privilege identities

- Status: Accepted; in effect on Azure since 2026-12-15, except the part marked *planned*
- Date: 2026-12-02 (Google Cloud), 2026-12-10 (Azure)

## Context

API keys leak through commits, logs and laptops, and they never expire on their own.
A bank's security review will ask who can call the model and how that access is revoked.

## Decision

- The code never reads a key. `DefaultAzureCredential` finds an identity: the developer's `az login` locally,
  the Container App's managed identity in Azure. Same code in both places.
- The app's identity gets one role on one resource: `Cognitive Services OpenAI User` on the Foundry resource. Nothing at subscription level.
- *Planned:* CI deploys to Azure, and signs in to Azure with OIDC federation (GitHub issues a short-lived token per run), not a stored secret.
- At most one replica runs, so a traffic spike cannot multiply model spend.

On Google Cloud the equivalent was a dedicated service account with only `roles/aiplatform.user`,
Workload Identity Federation for GitHub Actions, and a private Cloud Run service.

## Consequences

- Nothing secret is in the repo or the image; the only setting is the Foundry endpoint URL.
- Role assignments take a few minutes to apply, which can look like an outage right after a deploy.
- An exposed endpoint still costs money per call. `/ask` has no sign-in, so `infra/main.bicep` requires a list of allowed IP ranges at deploy time. An IP is not a person: everyone behind the same shared network gets in, so real users need Entra ID sign-in first.
