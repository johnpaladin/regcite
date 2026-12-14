# 0009. No API keys; least-privilege identities

- Status: Accepted; the Azure deployment parts (marked *planned*) are not built yet
- Date: 2026-12-02 (Google Cloud), 2026-12-10 (Azure)

## Context

API keys leak through commits, logs and laptops, and they never expire on their own.
A bank's security review will ask who can call the model and how that access is revoked.

## Decision

- The code never reads a key. `DefaultAzureCredential` finds an identity: the developer's `az login` locally,
  the Container App's managed identity in Azure (*planned*). Same code in both places.
- The app's identity gets one role on one resource: `Cognitive Services OpenAI User` on the Foundry resource. Nothing at subscription level.
- *Planned:* CI signs in to Azure with OIDC federation (GitHub issues a short-lived token per run), not a stored secret.
- *Planned:* at most one replica runs, so a traffic spike cannot multiply model spend.

On Google Cloud the equivalent was a dedicated service account with only `roles/aiplatform.user`,
Workload Identity Federation for GitHub Actions, and a private Cloud Run service.

## Consequences

- Nothing secret is in the repo or the image; the only setting is the Foundry endpoint URL.
- Role assignments take a few minutes to apply, which can look like an outage right after a deploy.
- An exposed endpoint still costs money per call. Restricting who can reach `/ask` is a separate decision, made at deploy time.
