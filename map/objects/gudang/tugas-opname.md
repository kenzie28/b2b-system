---
type: object
cluster: gudang
universe: live
status: verified
verified: 2026-12-17 d91e529
entity: backend/core/models/gudang.py:52
description: Who counts one rak in one month (rak only since 2026-12-17); the warehouse app's Opname counts it; past months are read only
---

# TugasOpname

An opname assignment. Code: `TugasOpname`. Screen: Opname → Tugas Opname (behind the [opname-akses](opname-akses.md) password).

## Why this shape

One row per (periode, lokasi); periode is the 1st of the month. **Rak only (owner, 2026-12-17):** only an active rak is eligible; the lantai was dropped when the count moved to the warehouse app, which shows each worker their rak by code. An older month may still list the lantai (read only). `karyawan_id` is an HRD id stored as text (the picker offers every active karyawan from HRD `/api/system/karyawan/`, falling back to people who have signed in here when HRD cannot answer). A month before the current one is read only: it is the record of who was responsible. Rows can be saved from the grid, copied from last month, or uploaded as CSV.

The row is also the gate of the count: the [opname](../../processes/opname.md) screen on the warehouse app lists this month's rows whose `karyawan_id` is the signed-in worker's, with no Opname password (owner, 2026-12-17). Each count of a barang on the rak is a [stock-opname](../stock/stock-opname.md) with `tugas` set, and each try an [opname-percobaan](opname-percobaan.md).

## Shape

- periode, lokasi FK, karyawan_id, diubah_oleh, diubah; unique (periode, lokasi). `backend/core/models/gudang.py:52`
- `eligible`, `is_editable`. `backend/core/opname/service.py:129`, `backend/core/opname/service.py:124`
- Save / copy / CSV. `backend/core/opname/service.py:229`, `backend/core/opname/service.py:239`, `backend/core/opname/service.py:302`

## Connected to

- **owned-by:** [lokasi-stock](../masters/lokasi-stock.md)
- **owns:** [opname-percobaan](opname-percobaan.md)
- **joins:** [stock-opname](../stock/stock-opname.md) (`tugas` FK)
- **looks-like-but-is-not:** [stock-opname](../stock/stock-opname.md)

## If you change this

- **Hits:** `TugasOpnamePage.tsx`; `TUGAS_OPNAME_EXAMPLE`; opname CSV spec (`backend/core/opname/service.py:254`); the warehouse app's Opname (`counting.my_rak`)
- **Does not hit:** stock

## Surfaces

| Surface | Role |
|---|---|
| Opname → Tugas Opname | read / write |
| Warehouse app → Opname | read (the worker's rak) |

## See

- Source: [service.py](../../../backend/core/opname/service.py)
