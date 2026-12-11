---
type: object
cluster: gudang
universe: live
status: verified
verified: 2026-12-11 dc30430 + HRD names
entity: backend/core/models/gudang.py:52
description: Who counts one lokasi in one month; past months are read only
---

# TugasOpname

An opname assignment. Code: `TugasOpname`. Screen: Opname → Tugas Opname (behind the [opname-akses](opname-akses.md) password).

## Why this shape

One row per (periode, lokasi); periode is the 1st of the month. Only the lantai (`settings.GUDANG_ID`) and active rak are eligible. `karyawan_id` is an HRD id stored as text (the picker offers every active karyawan from HRD `/api/system/karyawan/`, falling back to people who have signed in here when HRD cannot answer). A month before the current one is read only: it is the record of who was responsible. Rows can be saved from the grid, copied from last month, or uploaded as CSV.

## Shape

- periode, lokasi FK, karyawan_id, diubah_oleh, diubah; unique (periode, lokasi). `backend/core/models/gudang.py:52`
- `eligible`, `is_editable`. `backend/core/opname/service.py:126`, `backend/core/opname/service.py:121`
- Save / copy / CSV. `backend/core/opname/service.py:235`, `backend/core/opname/service.py:245`, `backend/core/opname/service.py:308`

## Connected to

- **owns:** none
- **owned-by:** [lokasi-stock](../masters/lokasi-stock.md)
- **joins:** [stock-opname](../stock/stock-opname.md) (`tugas` FK, for later counts)
- **looks-like-but-is-not:** [stock-opname](../stock/stock-opname.md)

## If you change this

- **Hits:** `TugasOpnamePage.tsx`; `TUGAS_OPNAME_EXAMPLE`; opname CSV spec (`backend/core/opname/service.py:262`)
- **Does not hit:** stock

## Surfaces

| Surface | Role |
|---|---|
| Opname → Tugas Opname | read / write |

## See

- Source: [service.py](../../../backend/core/opname/service.py)
