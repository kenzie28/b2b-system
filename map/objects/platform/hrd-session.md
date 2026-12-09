---
type: object
cluster: platform
universe: live
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/views.py:77
description: Sign-in through HRD - session keys, local mirror User, allowlist, HasChangedPassword gate on every master API
---

# HRD session and local User mirror

Who is signed in. HRD (the separate `hrd-system` service) owns credentials. This app keeps a session holding HRD's token and a local `auth_user` row as a mirror.

## Why this shape

Passwords never live here: the mirror user gets `set_unusable_password()`. The local row exists because sessions, `ReferenceDocument.user`, `StockLog.user` and `PendingMasterFile.user` need a FK. The only authorization gate is "signed in through HRD + on the allowlist + no longer on the default password"; there are no roles.

## Shape

- HRD client: `login`, `me`, `change_password`, with `X-Api-Key` = `HRD_API_KEY`. `backend/core/hrd.py:76`
- `B2B_LOGIN_ALLOWLIST` env list of karyawan ids. `backend/core/views.py:27`, `backend/b2b_system/settings.py:189`
- `_mirror_user`: `get_or_create(username=karyawan_id)`. `backend/core/views.py:50`
- Session keys `hrd_token`, `hrd_karyawan`, `must_change_password`. `backend/core/permissions.py:3`
- `HasChangedPassword` permission. `backend/core/permissions.py:8`
- `master_api` decorator applies it to every master view. `backend/core/registration/views.py:41`
- CSRF-enforcing session auth. `backend/core/authentication.py`
- Routes `/api/auth/{csrf,login,logout,me,change-password}/`. `backend/b2b_system/urls.py`

## Connected to

- **owns:** the local User rows
- **owned-by:** HRD (outside this repo)
- **joins:** [reference-document](../documents/reference-document.md) (`user.pk` is in the id), [stock-log](../stock/stock-log.md), [pending-master-file](pending-master-file.md)
- **looks-like-but-is-not:** [api-key](api-key.md), which authenticates the *proxy*, not the person

## If you change this

- **Hits:** every `master_api` view; frontend `admin-frontend/src/auth/` (AuthContext, api.ts, ProtectedRoute, ChangePasswordPage); `dev.sh` HRD stand-in; `check_hrd` command; every future document flow (the creator is `request.user`)
- **Does not hit:** masters data. Registration records no creator

## Surfaces

| Surface | Role |
|---|---|
| admin UI login / change password | writes the session |
| HRD service | owns credentials |
| `docker/deploy.sh` | reads `HRD_API_KEY` from `../../hrd-system/docker/.env` (this repo points *out*) |

## See

- Source: [views.py](../../../backend/core/views.py), [hrd.py](../../../backend/core/hrd.py)
