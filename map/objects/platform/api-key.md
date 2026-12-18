---
type: object
cluster: platform
universe: live
status: verified
verified: 2026-12-17 PENDING
entity: backend/core/middleware.py:7
description: X-Api-Key required on /api/ when API_KEY is set; nginx injects it
---

# API key middleware

A shared secret between the nginx proxy and Django. Every `/api/` request must carry `X-Api-Key` when `API_KEY` is set.

## Why this shape

nginx adds the header, so the key is not in the frontend bundle; it only stops callers that bypass the proxy. Locally `API_KEY` is blank and nothing is checked.

## Shape

- `ApiKeyMiddleware`. `backend/core/middleware.py:7`
- `API_KEY` setting. `backend/b2b_system/settings.py:181`
- nginx header, in both frontends' proxies (admin app and warehouse app). `docker/admin-frontend/nginx.conf.template:20`, `docker/warehouse-frontend/nginx.conf.template:33`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** none
- **looks-like-but-is-not:** `HRD_API_KEY` in [hrd-session](hrd-session.md), this app's key *to* HRD

## If you change this

- **Hits:** both nginx templates, `docker/.env`, `docker/docker-compose.yml` (passes `API_KEY` to the backend and both frontends), build / deploy scripts
- **Does not hit:** `/healthz` (not under `/api/`)

## Surfaces

| Surface | Role |
|---|---|
| nginx (docker) | sends the key |

## See

- Source: [middleware.py](../../../backend/core/middleware.py)
