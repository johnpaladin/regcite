# 0011. Store images in GHCR instead of ACR

- Status: Accepted; in effect since 2026-12-15
- Date: 2026-12-14

## Context

Container Apps needs to pull the API image from a registry. The whole project runs on a NT$350/month budget alert.

## Options

| Option | Monthly cost (Japan East list price) | How Container Apps pulls |
|---|---|---|
| Azure Container Registry, Basic | about US$5 (NT$160), billed daily whether used or not | Managed identity with `AcrPull` |
| GitHub Container Registry, public package | Free | Anonymous, no credentials |
| GitHub Container Registry, private package | Free | A personal access token stored as a Container Apps secret, which expires and needs rotation |

## Decision

A public GHCR package. GitHub Actions builds the image with its per-run `GITHUB_TOKEN` and tags it with the commit SHA.
Container Apps deploys that exact tag, never `latest`.

## Why public is acceptable

The image contains only what the public repo already has: the code and public regulations (not copyrighted under Article 9 of Taiwan's Copyright Act).
No keys are in it; the Foundry endpoint URL is set at deploy time.

## Consequences

- About 47% of the monthly budget saved.
- The package was public from its first build: GitHub Actions published it from a public repo, and no manual step was needed.
- A public package cannot be made private again. If the image ever needs non-public content, publish it under a new package name.
- With scale-to-zero, every cold start pulls from ghcr.io: a GitHub outage blocks cold starts.
- A push to `main` builds a public image but does not deploy it. Deploying is a manual command by someone with rights on the Azure resource group.
- If deploys are automated later, whoever can push to `main` can change production. Add branch protection and the CI eval gate first.

## Revisit when

The image must contain non-public data (for example, internal bank documents in v2), or a client requires images to stay in their own tenant.
