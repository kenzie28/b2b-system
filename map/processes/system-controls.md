---
type: process
status: verified
verified: 2026-12-11 dc30430 + HRD names
universe: live
description: System admin only: set the Opname password and the list of karyawan allowed to sign in
consumes: [../objects/platform/hrd-session.md]
produces: [../objects/platform/akses-b2b.md, ../objects/gudang/opname-akses.md]
---

# System Controls

The system admin's page for the two settings that used to need a shell: the Opname password and who may sign in.

## Input → Movement → Output

Only the karyawan in `settings.SYSTEM_ADMIN_ID` (default `0000003`) sees the menu item and passes the API check. They set a new Opname password (6+ characters, typed twice) or edit the allowed list (paste ids or add rows, 7-digit ids, a note each) and save. The list save replaces every AksesB2B row in one transaction.

## Why this shape

One fixed admin id keeps it simple while there are no roles. The admin is always allowed to sign in, so a bad list can never lock everyone out.

## Steps

1. Sidebar shows System Controls when `/api/auth/me/` says `is_system_admin`. `admin-frontend/src/components/AdminLayout.tsx`
2. Permission: `IsSystemAdmin` on `system_api`. `backend/core/system/views.py:24`, `backend/core/system/views.py:31`
3. Allowed list: `akses`, with names from HRD (`karyawan_lookup` for ids typed before saving). `backend/core/system/views.py:77`
4. Opname password: `opname_password` → `set_password`. `backend/core/system/views.py:120`, `backend/core/opname/service.py:36`

## If you change this

- **Hits:** `SystemControlsPage.tsx`; sign-in rule; Opname gate
- **Does not hit:** HRD; the `set_opname_password` command still works

## Surfaces

| Surface | Role |
|---|---|
| System → System Controls | start it (system admin only) |

## See

- Objects: [akses-b2b](../objects/platform/akses-b2b.md), [opname-akses](../objects/gudang/opname-akses.md)
- Source: [system/views.py](../../backend/core/system/views.py)
