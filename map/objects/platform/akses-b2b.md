---
type: object
cluster: platform
universe: live
status: verified
verified: 2026-12-18 PENDING
entity: backend/core/models/system.py:8
description: Karyawan allowed to sign in, kept on System Controls; plus the env list and the system admin
---

# AksesB2B

Who may sign in, as edited on System Controls. Code: `AksesB2B`. Sidebar: System → System Controls (only the system admin sees it).

## Why this shape

The allowlist used to live only in `B2B_LOGIN_ALLOWLIST` (docker/.env), so adding a person meant a redeploy. Now sign-in accepts three sources: the system admin (`settings.SYSTEM_ADMIN_ID`, default `0000003`, always allowed so they cannot lock themselves out), the env list, and these rows. `/api/auth/me/` checks again on every page load, so removing someone signs them out at their next load. Names, and whether the id exists in HRD or has left, come from HRD `/api/system/karyawan/` via `core/karyawan.py`; when HRD cannot answer they fall back to people who have signed in here.

## Shape

- karyawan_id PK (7 digits), keterangan, ditambah_oleh, ditambah. `backend/core/models/system.py:8`
- Sign-in rule: `is_system_admin_id`, `is_allowed` (admin app). `backend/core/access.py:16`, `backend/core/access.py:20`
- Settings. `backend/b2b_system/settings.py:193`, `backend/b2b_system/settings.py:196`
- API (system admin only): `akses` GET / PUT replaces the list. `backend/core/system/views.py:99`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [hrd-session](hrd-session.md)
- **looks-like-but-is-not:** a role table; there are still no roles beyond "allowed" and "system admin"; [akses-gudang](akses-gudang.md), the warehouse app's separate list (being on this one does not open the warehouse app)

## If you change this

- **Hits:** sign-in and `/api/auth/me/`; `SystemControlsPage.tsx`; `docker-compose.yml` and `deploy.sh` (`SYSTEM_ADMIN_ID`)
- **Does not hit:** HRD credentials

## Surfaces

| Surface | Role |
|---|---|
| System Controls | read / write |
| sign-in | reads |

## See

- Source: [system/views.py](../../../backend/core/system/views.py)
