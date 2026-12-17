# 0013. Entra ID sign-in with Easy Auth, without a client secret

- Status: Accepted; verified online on 2026-12-16 and 2026-12-17, then the deployment was shut down to stop costs
- Date: 2026-12-16

## Context

`/ask` costs money per call and was protected only by a list of IP addresses. An IP is not a person ([0009](0009-keyless-least-privilege.md)),
and v2 must know who is asking before it can filter documents by role.

## Options

| Option | For | Against |
|---|---|---|
| Container Apps built-in authentication (Easy Auth) | No sign-in code to write or patch; runs before the app | Tied to Azure; some behavior is undocumented |
| Sign-in inside FastAPI (MSAL) | Portable, works locally | Security code to maintain |
| Keep the IP list | Already works | Cannot tell people apart |

Easy Auth also needs a credential to complete sign-in: a client secret, or a managed identity that the app registration trusts.

## Decision

- Easy Auth with Entra ID, single tenant. Requests without a session go to the sign-in page and do not reach the app.
- **Assignment required** on the enterprise app: being in the tenant is not enough.
- No client secret. A user-assigned identity, `id-regcite-login`, is registered as a federated credential. It has no Azure permissions;
  the system-assigned identity still calls the models. Entra only accepts user-assigned identities for this.
- The IP list stays as a required parameter: a second layer and an emergency switch.
- The app registration is created by hand and its client ID is a deploy parameter.

## Consequences

- Nothing to rotate. But the Container Apps documentation only describes the client secret; the identity method is documented for App Service and
  shown in a Microsoft sample. Proven here on 2026-12-16: an assigned user signed in and got answers with no client secret on the app registration.
- Global Administrators bypass the assignment check, so access must be tested with an ordinary account.
- The app relies on Easy Auth to prove who is calling. See Roles for what happens if it is turned off.
- The eval calls `src/rag` directly and is not affected.
- Requests without a session probably wake an app that has scaled to zero: on 2026-12-16 the app's start time matched the first such request.
  Not documented by Microsoft. This matters for cost once the IP list is opened.

## Roles

App roles `staff` and `compliance` go on the same app registration. `src/identity.py` reads them from the `X-MS-CLIENT-PRINCIPAL` header that
Easy Auth adds, and chunks are filtered before ranking.

Tested online on 2026-12-17, one question whose answer is only in the fictional compliance document:

| Request | Result |
|---|---|
| Not signed in, forged compliance header | 401 from Easy Auth |
| Signed in as compliance | Answered, `role: compliance` |
| Signed in as staff (ordinary account) | Refused, `role: staff` |
| Signed in as staff, forged compliance header | Refused, `role: staff`, document not in the sources: the forged header had no effect |

- The header is not signed. The app trusts it only because Easy Auth sits in front: Microsoft states that external requests cannot set it.
  If someone turns Easy Auth off by hand while `EASY_AUTH=true`, the role can be forged, and only the IP list is left.
- Accepted here because the only restricted document is fictional. With real documents, the app should also verify the signed ID token itself.
- Microsoft documents this header for App Service; the Container Apps page does not list it, but it was present here. If it is missing, `/ask` returns 401;
  if it carries no role, the user is treated as `staff`.
- Assigning roles to groups needs Entra ID P1; assigning them to individual users does not appear to.

## Revisit when

The identity method stops working, non-browser clients need `/ask`, or the app moves off Container Apps.
