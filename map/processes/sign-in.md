---
type: process
status: verified
verified: 2026-12-09 df8dc4a
universe: live
description: Karyawan id + password -> HRD -> allowlist -> mirror user + session -> forced password change
consumes: [../objects/platform/hrd-session.md]
produces: [../objects/platform/hrd-session.md]
---

# Sign-in

A karyawan signs in with HRD credentials and is forced to change the default password before reaching any master screen.

## Input → Movement → Output

The input is a karyawan id and password from the login page. Django sends them to HRD, checks the allowlist, mirrors a local user and stores HRD's token in the session. The output is a session; while `must_change_password` is true, every `master_api` call returns 403 until the change-password step rotates the token.

## Why this shape

If the password check lived here it would split the source of truth with HRD. If the 403 gate were skipped, a default password would reach data.

## Steps

1. The UI fetches `/api/auth/csrf/`, then POSTs `/api/auth/login/`. `admin-frontend/src/auth/api.ts`
2. `login_view` enforces CSRF, then `hrd.login`. `backend/core/views.py:77`
3. Allowlist check, then `_mirror_user`, `login()`, `_store_session`. `backend/core/views.py:105`
4. `/api/auth/me/` re-reads HRD on load; an HRD 401 ends the session. `backend/core/views.py:126`
5. `change_password_view` → HRD, then the session is stored again with the new token and `must_change_password=False`. `backend/core/views.py:151`
6. `HasChangedPassword` lets `master_api` through. `backend/core/permissions.py:8`

## If you change this

- **Hits:** `ProtectedRoute` / `AuthContext` redirects; `dev.sh` HRD stand-in (port 8029); every document flow's creator
- **Does not hit:** registration logic

## Surfaces

| Surface | Role |
|---|---|
| admin UI LoginPage, ChangePasswordPage | start it |
| HRD | verifies |

## See

- Objects: [hrd-session](../objects/platform/hrd-session.md)
- Source: [views.py](../../backend/core/views.py)
