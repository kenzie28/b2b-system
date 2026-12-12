---
type: process
status: verified
verified: 2026-12-12 PENDING
universe: live
description: System admin only: set the Opname password, the list of karyawan allowed to sign in, and the list allowed to dismiss a Saran Purchase Order
consumes: [../objects/platform/hrd-session.md]
produces: [../objects/platform/akses-b2b.md, ../objects/gudang/opname-akses.md, ../objects/inbound/saran-purchase-order.md]
---

# System Controls

The system admin's page for the Opname password, who may sign in, and who may dismiss a Saran Purchase Order.

## Input → Movement → Output

Only the karyawan in `settings.SYSTEM_ADMIN_ID` (default `0000003`) sees the menu item and passes the API check. They set a new Opname password (6+ characters, typed twice) or edit a karyawan list (paste ids or add rows, 7-digit ids, a note each) and save. Each list save replaces every row of that list in one transaction (`_replace_rows`). Two lists: who may sign in (AksesB2B) and, since 2026-12-12 (owner), who may dismiss a [Saran Purchase Order](../objects/inbound/saran-purchase-order.md) (`SaranDismissAkses`; the system admin always may). Being on the dismiss list does not let someone sign in.

## Why this shape

One fixed admin id keeps it simple while there are no roles. The admin is always allowed to sign in, so a bad list can never lock everyone out.

## Steps

1. Sidebar shows System Controls when `/api/auth/me/` says `is_system_admin`. `admin-frontend/src/components/AdminLayout.tsx`
2. Permission: `IsSystemAdmin` on `system_api`. `backend/core/system/views.py:24`, `backend/core/system/views.py:31`
3. Allowed list: `akses`, with names from HRD (`karyawan_lookup` for ids typed before saving); shared save `_replace_rows`. `backend/core/system/views.py:91`, `backend/core/system/views.py:69`, `backend/core/system/views.py:113`
4. Saran dismiss list: `saran_dismiss_akses`. `backend/core/system/views.py:100`
5. Opname password: `opname_password` → `set_password`. `backend/core/system/views.py:153`, `backend/core/opname/service.py:36`

## If you change this

- **Hits:** `SystemControlsPage.tsx` (`KaryawanListCard` for both lists); sign-in rule; Opname gate; Saran Purchase Order dismiss (`saran.can_dismiss`)
- **Does not hit:** HRD; the `set_opname_password` command still works

## Surfaces

| Surface | Role |
|---|---|
| System → System Controls | start it (system admin only) |

## See

- Objects: [akses-b2b](../objects/platform/akses-b2b.md), [opname-akses](../objects/gudang/opname-akses.md), [saran-purchase-order](../objects/inbound/saran-purchase-order.md)
- Source: [system/views.py](../../backend/core/system/views.py)
