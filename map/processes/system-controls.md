---
type: process
status: verified
verified: 2026-12-18 d91e529
universe: live
description: System admin only: set the Opname password, the lists of karyawan allowed to sign in to the admin app and to the warehouse app (with who may use Picker / Checker / Retur), and the list allowed to dismiss a Saran Purchase Order
consumes: [../objects/platform/hrd-session.md]
produces: [../objects/platform/akses-b2b.md, ../objects/platform/akses-gudang.md, ../objects/gudang/opname-akses.md, ../objects/inbound/saran-purchase-order.md]
---

# System Controls

The system admin's page for the Opname password, who may sign in (admin app; warehouse app, and which of its Picker, Checker and Retur each person may use), and who may dismiss a Saran Purchase Order.

## Input → Movement → Output

Only the karyawan in `settings.SYSTEM_ADMIN_ID` (default `0000003`) sees the menu item and passes the API check. They set a new Opname password (any length, not empty, typed twice; owner, 2026-12-18: no minimum) or edit a karyawan list (paste ids or add rows, 7-digit ids, a note each) and save. The warehouse app list can also be filled from a CSV (`id_karyawan`, `picker`, `checker` as TRUE / FALSE; owner, 2026-12-18; an optional `retur` column, blank or missing = FALSE): the file's people go into the list on the page, and Save List saves them. Each list save replaces every row of that list in one transaction (`_replace_rows`). Three lists: who may sign in to the admin app ([AksesB2B](../objects/platform/akses-b2b.md)); who may sign in to the warehouse app ([AksesGudang](../objects/platform/akses-gudang.md)), with a Picker, a Checker and a Retur tick per row (owner, 2026-12-18; a new row starts with none; Retur opens the warehouse app's [Retur](retur-customer.md) count); and, since 2026-12-12 (owner), who may dismiss a [Saran Purchase Order](../objects/inbound/saran-purchase-order.md) (`SaranDismissAkses`; the system admin always may). Being on the dismiss list does not let someone sign in.

## Why this shape

One fixed admin id keeps it simple while the only per-person rights are these lists and the warehouse app's Picker / Checker / Retur ticks. The admin is always allowed to sign in, so a bad list can never lock everyone out.

## Steps

1. Sidebar shows System Controls when `/api/auth/me/` says `is_system_admin`. `admin-frontend/src/components/AdminLayout.tsx`
2. Permission: `IsSystemAdmin` on `system_api`. `backend/core/system/views.py:40`, `backend/core/system/views.py:47`
3. Allowed list: `akses`, with names from HRD (`karyawan_lookup` for ids typed before saving); shared save `_replace_rows`. `backend/core/system/views.py:99`, `backend/core/system/views.py:76`, `backend/core/system/views.py:184`
4. Saran dismiss list: `saran_dismiss_akses`. `backend/core/system/views.py:108`
5. Warehouse app list (owner, 2026-12-17: only the system admin, 0000003, may edit it), with the Picker, Checker and Retur ticks (owner, 2026-12-18; `_replace_rows` with `flags`): `akses_gudang`, card "Employees Allowed To Use The Warehouse App". `backend/core/system/views.py:126`, `backend/core/system/views.py:191`
6. Warehouse app list from a CSV: `akses_gudang_csv` reads it (writes nothing), `akses_gudang_template`; the page adds the rows to the list (`addFromCsv`). `backend/core/system/views.py:147`, `backend/core/system/views.py:142`, `admin-frontend/src/system/SystemControlsPage.tsx:171`
7. Opname password: `opname_password` (not empty, the two the same) → `set_password`. `backend/core/system/views.py:232`, `backend/core/system/views.py:241`, `backend/core/opname/service.py:39`

## If you change this

- **Hits:** `SystemControlsPage.tsx` (`KaryawanListCard` for the three lists; its `flags` columns and Upload CSV on the warehouse list); `ListCsvModal.tsx`; the warehouse app's Picker, Checker and Retur; sign-in rule of both apps; Opname gate; Saran Purchase Order dismiss (`saran.can_dismiss`)
- **Does not hit:** HRD; the `set_opname_password` command still works

## Surfaces

| Surface | Role |
|---|---|
| System → System Controls | start it (system admin only) |

## See

- Objects: [akses-b2b](../objects/platform/akses-b2b.md), [akses-gudang](../objects/platform/akses-gudang.md), [opname-akses](../objects/gudang/opname-akses.md), [saran-purchase-order](../objects/inbound/saran-purchase-order.md)
- Source: [system/views.py](../../backend/core/system/views.py)
