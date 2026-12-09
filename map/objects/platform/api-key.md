---
type: object
cluster: platform
universe: live
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/middleware.py:7
description: ApiKeyMiddleware - X-Api-Key required on /api/ when API_KEY is set; nginx injects it, so the browser never holds it
---

# API key middleware

A shared secret between the nginx proxy and Django. Every `/api/` request must carry `X-Api-Key` when `API_KEY` is set.

## Why this shape

The key is injected by nginx (`proxy_set_header`), so it is not in the frontend bundle; it only stops callers that bypass the proxy. Locally `API_KEY` is blank and nothing is checked.

## Shape

- `ApiKeyMiddleware`. `backend/core/middleware.py:7`
- Setting `API_KEY`. `backend/b2b_system/settings.py:181`
- nginx header. `docker/admin-frontend/nginx.conf.template:20`
- Generated on first build. `docker/build.sh`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** none
- **looks-like-but-is-not:** `HRD_API_KEY` in [hrd-session](hrd-session.md), which is this app's key *to* HRD

## If you change this

- **Hits:** nginx template, `docker/.env`, build/deploy scripts
- **Does not hit:** `/healthz` (not under `/api/`)

## Surfaces

| Surface | Role |
|---|---|
| nginx (docker) | sends the key |

## See

- Source: [middleware.py](../../../backend/core/middleware.py)
