---
type: object
cluster: platform
universe: live
status: verified
verified: 2026-12-18 d91e529
entity: backend/core/views.py:100
description: Sign-in through HRD: session keys (and which apps), local mirror User, per-app list, HasChangedPassword / WarehouseHasChangedPassword on every API
---

# HRD sign-in session

Who is signed in. HRD (the separate `hrd-system` service) owns credentials; this app keeps a session with HRD's token and a local `auth_user` row as a mirror.

## Why this shape

Passwords never live here: the mirror user gets an unusable password. The local row exists because sessions and every `user` FK (ReferenceDocument, StockLog, BarcodeHistori, TugasOpname, PendingMasterFile) need one, and `ReferenceDocument` puts `user.pk` in the document id. The only gate is "signed in through HRD + allowed in this app + no longer on the default password". In the admin app allowed means the system admin, the env list, or an [akses-b2b](akses-b2b.md) row; in the warehouse app the system admin or an [akses-gudang](akses-gudang.md) row. The session records which apps it signed in to (`aplikasi`), so a warehouse sign-in never opens the admin API (owner, 2026-12-17). Beyond the one system admin there are no roles, only lists on System Controls; the warehouse app list also ticks who may use Picker and Checker (owner, 2026-12-18). The Opname module adds its own password ([opname-akses](../gudang/opname-akses.md)).

**Employee names** come from HRD's server-to-server endpoint `/api/system/karyawan/` (`?ids=` or every active karyawan), sent with `HRD_SYSTEM_KEY` in `X-System-Key`. That key is HRD's `SYSTEM_API_KEY` and is separate from `HRD_API_KEY`, because HRD's nginx adds `API_KEY` to every browser request. `core/karyawan.py` caches names for 10 minutes and falls back to the local mirror. Used by System Controls and Tugas Opname. When HRD gives no name, the header and Tugas Opname show `?` (`hrd.display_name`); the mirror user keeps a name HRD gave earlier, else stores `?`.

## Shape

- HRD client `login`, `me`, `change_password` with `HRD_API_KEY`. `backend/core/hrd.py:87`, `backend/core/hrd.py:95`, `backend/core/hrd.py:99`
- Employee names: `hrd.karyawan`, `karyawan.lookup` / `options`. `backend/core/hrd.py`, `backend/core/karyawan.py`
- Who is allowed per app: `is_allowed`; `B2B_LOGIN_ALLOWLIST` (admin only). `backend/core/access.py:20`, `backend/b2b_system/settings.py:193`
- `_mirror_user`. `backend/core/views.py:67`
- Session keys, including `aplikasi` and its legacy fallback `session_apps`. `backend/core/permissions.py:3`, `backend/core/permissions.py:8`, `backend/core/permissions.py:19`
- `HasChangedPassword` (needs `admin`), `WarehouseHasChangedPassword` (needs `gudang`). `backend/core/permissions.py:27`, `backend/core/permissions.py:49`
- `warehouse_api` decorator applies the warehouse one. `backend/core/warehouse/views.py:41`
- `admin_api` decorator (`core/api.py`) applies it; reused by purchasing, sales and gudang views. Opname uses its own `opname_api`, which adds the same check plus the unlock. `backend/core/api.py:35`, `backend/core/opname/views.py:36`

## Connected to

- **owns:** the local User rows
- **owned-by:** HRD (outside this repo)
- **joins:** [reference-document](../documents/reference-document.md), [stock-log](../stock/stock-log.md), [pending-master-file](pending-master-file.md)
- **looks-like-but-is-not:** [api-key](api-key.md), which authenticates the proxy, not the person

## If you change this

- **Hits:** every `admin_api` view (masters, purchasing, sales, gudang), `opname_api` and `warehouse_api`; `admin-frontend/src/auth/`; `warehouse-frontend/src/api.ts`; `dev.sh` HRD stand-in; `check_hrd` command; document ids (user id must fit 7 digits)
- **Does not hit:** masters data; registration records no creator

## Surfaces

| Surface | Role |
|---|---|
| admin UI login / change password | writes the session |
| HRD service | owns credentials |
| `docker/deploy.sh` | reads `HRD_API_KEY` from the hrd-system repo (this repo points out) |

## See

- Source: [views.py](../../../backend/core/views.py), [access.py](../../../backend/core/access.py), [hrd.py](../../../backend/core/hrd.py), [api.py](../../../backend/core/api.py)
