---
type: process
status: verified
verified: 2026-12-18 d91e529
universe: live
description: Karyawan id + password -> HRD -> the app's list (admin: AksesB2B; warehouse app: AksesGudang) -> mirror user + session with its apps -> forced password change
consumes: [../objects/platform/hrd-session.md]
produces: [../objects/platform/hrd-session.md]
---

# Sign-in

A karyawan signs in with HRD credentials and must change the default password before any API call goes through.

## Input → Movement → Output

The input is a karyawan id and password from the login page of the admin app or of the warehouse app (`warehouse-frontend`, its own endpoints under `/api/warehouse/auth/`). Django sends them to HRD, checks the person is allowed in **that** app (admin: system admin, env list, or [akses-b2b](../objects/platform/akses-b2b.md); warehouse app: system admin or [akses-gudang](../objects/platform/akses-gudang.md); the warehouse answer also says which of Picker / Checker the person may use), mirrors a local user, stores HRD's token in the session and records the app in the session (`aplikasi`). The output is a session; while `must_change_password` is true, every API view returns 403: `master_api` (masters, Pembelian, Penjualan, Gudang) and `opname_api` apply `HasChangedPassword`, which also needs `admin` in the session; the warehouse API applies `WarehouseHasChangedPassword`, which needs `gudang`.

## Why this shape

A password check here would split the source of truth with HRD. Without the 403 gate a default password would reach data.

**Two apps, two lists, one session (owner, 2026-12-17).** Warehouse workers sign in like admins (HRD id and password) but through their own list, so neither list opens the other app. A session remembers which apps it signed in to; signing in to the second app as the same person adds it. `me` of one app answers 401 for a session that is only in the other. Taken off one app's list, a person loses that app only. A session from before this (HRD token, no `aplikasi`) counts as admin.

## Steps

1. The UI fetches `/api/auth/csrf/`, then POSTs `/api/auth/login/`. `admin-frontend/src/auth/api.ts`
2. `login_view` / `warehouse_login_view` → `_login` → `hrd.login`. `backend/core/views.py:146`, `backend/core/views.py:153`, `backend/core/views.py:100`, `backend/core/hrd.py:87`
3. The app's list `is_allowed`, `_mirror_user`, `login()`, the session's apps, `_store_session`. `backend/core/access.py:20`, `backend/core/views.py:67`, `backend/core/views.py:89`, `backend/core/views.py:83`
4. `/api/auth/me/` and `/api/warehouse/auth/me/` re-read HRD on load; an HRD 401 ends the session. `backend/core/views.py:165`
5. `change_password_view` / `warehouse_change_password_view` → HRD, session stored again with `must_change_password=False`. `backend/core/views.py:209`, `backend/core/views.py:242`, `backend/core/views.py:249`
6. `HasChangedPassword` (admin) and `WarehouseHasChangedPassword` (gudang) let the APIs through. `backend/core/permissions.py:27`, `backend/core/permissions.py:49`, `backend/core/permissions.py:19`

## If you change this

- **Hits:** `ProtectedRoute` / `AuthContext`; the warehouse app's `App.tsx` / `api.ts`; `dev.sh` HRD stand-in (one token per karyawan, so both apps can be signed in as different people); the creator of every document
- **Does not hit:** the Opname password, which is a second, separate gate

## Surfaces

| Surface | Role |
|---|---|
| LoginPage, ChangePasswordPage | start it |
| Warehouse app Login, Ganti Password (Indonesian, phone) | start it |
| Sidebar → Account → Settings (a page since 2026-12-13, owner): account, Change Password, Log Out (only here, not in the sidebar) | change password later; end the session |
| Settings and the first-login Change Password page | warn in Indonesian that the new password is the HRD password, so it changes the login for every platform that uses HRD (owner, 2026-12-13; `admin-frontend/src/auth/PasswordWarning.tsx`) |
| HRD | verifies |

## See

- Objects: [hrd-session](../objects/platform/hrd-session.md), [akses-gudang](../objects/platform/akses-gudang.md)
- Source: [views.py](../../backend/core/views.py), [access.py](../../backend/core/access.py)
