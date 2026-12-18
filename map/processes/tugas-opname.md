---
type: process
status: verified
verified: 2026-12-17 PENDING
universe: live
description: Unlock the Opname module with its password -> assign a karyawan per rak for the month (grid, copy last month, or CSV); the warehouse app's Opname counts it
consumes: [../objects/gudang/opname-akses.md, ../objects/masters/lokasi-stock.md, ../objects/platform/pending-master-file.md]
produces: [../objects/gudang/tugas-opname.md]
---

# Tugas Opname

Assigns who counts each warehouse lokasi this month.

## Input → Movement → Output

The admin unlocks the module with the opname password (per session, lockout after repeated failures). For a periode, every eligible lokasi (every active rak; the lantai was dropped on 2026-12-17) shows its assigned karyawan. Rows are saved from the grid, copied from last month onto empty lokasi, or uploaded as CSV (preview then confirm). Past months are read only.

## Why this shape

Keeping past months fixed makes the table the record of who was responsible. The extra password keeps opname duties away from every signed-in admin.

## Steps

1. Gate: `akses`, `unlock`, `lock`; `opname_api` on every view. `backend/core/opname/views.py:45`, `backend/core/opname/views.py:50`, `backend/core/opname/views.py:59`, `backend/core/opname/views.py:36`
2. List and save: `tugas` → `tugas_list`, `save_tugas`. `backend/core/opname/views.py:65`, `backend/core/opname/service.py:145`, `backend/core/opname/service.py:229`
3. Copy: `tugas_salin` → `copy_previous`. `backend/core/opname/views.py:76`, `backend/core/opname/service.py:239`
4. CSV: `tugas_import` → `inspect_csv`; `tugas_import_confirm` → `confirm_csv`. `backend/core/opname/views.py:104`, `backend/core/opname/views.py:122`, `backend/core/opname/service.py:281`, `backend/core/opname/service.py:302`
5. Example sheet and the month's rows as CSV: `tugas_template` → `template_csv`; `tugas_download` → `download_csv`. `backend/core/opname/views.py:91`, `backend/core/opname/views.py:96`, `backend/core/opname/service.py:268`, `backend/core/opname/service.py:272`

## If you change this

- **Hits:** `OpnameGate.tsx`, `TugasOpnamePage.tsx`; `TUGAS_OPNAME_EXAMPLE`; the warehouse app's [opname](opname.md) count (which rak a worker sees)
- **Does not hit:** stock; no count is posted here (that is [opname](opname.md))

## Surfaces

| Surface | Role |
|---|---|
| Opname → Tugas Opname | start it |

## See

- Objects: [tugas-opname](../objects/gudang/tugas-opname.md), [opname-akses](../objects/gudang/opname-akses.md)
- Spec (removed, in git): `git show 07c6a30:docs/gudang-flow.md`
- Source: [service.py](../../backend/core/opname/service.py)
