---
type: process
status: verified
verified: 2026-12-13 e30efdb
universe: live
description: Karyawan id + password -> HRD -> allowlist -> mirror user + session -> forced password change
consumes: [../objects/platform/hrd-session.md]
produces: [../objects/platform/hrd-session.md]
---

# Sign-in

A karyawan signs in with HRD credentials and must change the default password before any API call goes through.

## Input → Movement → Output

The input is a karyawan id and password from the login page. Django sends them to HRD, checks it is allowed (system admin, env list, or [akses-b2b](../objects/platform/akses-b2b.md)), mirrors a local user and stores HRD's token in the session. The output is a session; while `must_change_password` is true, every API view returns 403: `master_api` (masters, Pembelian, Penjualan, Gudang) and `opname_api` both apply `HasChangedPassword`.

## Why this shape

A password check here would split the source of truth with HRD. Without the 403 gate a default password would reach data.

## Steps

1. The UI fetches `/api/auth/csrf/`, then POSTs `/api/auth/login/`. `admin-frontend/src/auth/api.ts`
2. `login_view` → `hrd.login`. `backend/core/views.py:91`, `backend/core/hrd.py:78`
3. Allowlist, `_mirror_user`, `login()`, `_store_session`. `backend/core/views.py:119`
4. `/api/auth/me/` re-reads HRD on load; an HRD 401 ends the session. `backend/core/views.py:140`
5. `change_password_view` → HRD, session stored again with `must_change_password=False`. `backend/core/views.py:165`
6. `HasChangedPassword` lets `master_api` through. `backend/core/permissions.py:8`

## If you change this

- **Hits:** `ProtectedRoute` / `AuthContext`; `dev.sh` HRD stand-in; the creator of every document
- **Does not hit:** the Opname password, which is a second, separate gate

## Surfaces

| Surface | Role |
|---|---|
| LoginPage, ChangePasswordPage | start it |
| Sidebar → Account → Settings (a page since 2026-12-13, owner): account, Change Password, Log Out (only here, not in the sidebar) | change password later; end the session |
| Settings and the first-login Change Password page | warn in Indonesian that the new password is the HRD password, so it changes the login for every platform that uses HRD (owner, 2026-12-13; `admin-frontend/src/auth/PasswordWarning.tsx`) |
| HRD | verifies |

## See

- Objects: [hrd-session](../objects/platform/hrd-session.md)
- Source: [views.py](../../backend/core/views.py)
