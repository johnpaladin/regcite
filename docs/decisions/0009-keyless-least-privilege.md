# 0009. No API keys; least-privilege identities

- Status: Accepted; ran on Azure from 2026-12-15 to 2026-12-17 (now shut down), except the part marked *planned*
- Date: 2026-12-02 (Google Cloud), 2026-12-10 (Azure)

## Context

API keys leak through commits, logs and laptops, and they never expire on their own.
A bank's security review will ask who can call the model and how that access is revoked.

## Decision

- The code never reads a key. `DefaultAzureCredential` finds an identity: the developer's `az login` locally,
  the Container App's managed identity in Azure. Same code in both places.
- The app's identity gets one role on one resource: `Cognitive Services OpenAI User` on the Foundry resource. Nothing at subscription level.
- Sign-in uses a second identity, `id-regcite-login`, which has no Azure permissions and replaces a client secret ([0013](0013-entra-sign-in.md)).
- *Planned:* CI deploys to Azure, and signs in to Azure with OIDC federation (GitHub issues a short-lived token per run), not a stored secret.
- At most one replica runs, so a traffic spike cannot multiply model spend.

On Google Cloud the equivalent was a dedicated service account with only `roles/aiplatform.user`,
Workload Identity Federation for GitHub Actions, and a private Cloud Run service.

## Consequences

- Nothing secret is in the repo or the image; the app's only settings are the Foundry endpoint URL and which index file to load.
- Role assignments take a few minutes to apply, which can look like an outage right after a deploy.
- An exposed endpoint still costs money per call, so two checks ran before a request reached `/ask`: a list of allowed IP ranges, which
  `infra/main.bicep` requires at deploy time, and Entra ID sign-in with an assigned account, added on 2026-12-16 ([0013](0013-entra-sign-in.md)).
  Until then the IP list was the only check, and an IP is not a person: everyone behind the same shared network gets in.
  The list stayed in place and held one address at a time: the one the owner was connecting from, which on a public network is shared with others.
