---
type: object
cluster: platform
universe: live
status: verified
verified: 2026-12-11 dc30430 + HRD names
entity: backend/core/views.py:88
description: Sign-in through HRD: session keys, local mirror User, allowlist, HasChangedPassword on every API
---

# HRD sign-in session

Who is signed in. HRD (the separate `hrd-system` service) owns credentials; this app keeps a session with HRD's token and a local `auth_user` row as a mirror.

## Why this shape

Passwords never live here: the mirror user gets an unusable password. The local row exists because sessions and every `user` FK (ReferenceDocument, StockLog, BarcodeHistori, TugasOpname, PendingMasterFile) need one, and `ReferenceDocument` puts `user.pk` in the document id. The only gate is "signed in through HRD + allowed + no longer on the default password"; allowed means the system admin, the env list, or an [akses-b2b](akses-b2b.md) row. There are no roles beyond the one system admin. The Opname module adds its own password ([opname-akses](../gudang/opname-akses.md)).

**Employee names** come from HRD's server-to-server endpoint `/api/system/karyawan/` (`?ids=` or every active karyawan), sent with `HRD_SYSTEM_KEY` in `X-System-Key`. That key is HRD's `SYSTEM_API_KEY` and is separate from `HRD_API_KEY`, because HRD's nginx adds `API_KEY` to every browser request. `core/karyawan.py` caches names for 10 minutes and falls back to the local mirror. Used by System Controls and Tugas Opname. When HRD gives no name, the header and Tugas Opname show `?` (`hrd.display_name`); the mirror user keeps a name HRD gave earlier, else stores `?`.

## Shape

- HRD client `login`, `me`, `change_password` with `HRD_API_KEY`. `backend/core/hrd.py:78`
- Employee names: `hrd.karyawan`, `karyawan.lookup` / `options`. `backend/core/hrd.py`, `backend/core/karyawan.py`
- Allowlist `B2B_LOGIN_ALLOWLIST`. `backend/core/views.py:32`, `backend/b2b_system/settings.py:193`
- `_mirror_user`. `backend/core/views.py:61`
- Session keys. `backend/core/permissions.py:3`
- `HasChangedPassword`. `backend/core/permissions.py:8`
- `master_api` decorator applies it; reused by purchasing, sales and gudang views. Opname uses its own `opname_api`, which adds the same check plus the unlock. `backend/core/registration/views.py:41`, `backend/core/opname/views.py:32`

## Connected to

- **owns:** the local User rows
- **owned-by:** HRD (outside this repo)
- **joins:** [reference-document](../documents/reference-document.md), [stock-log](../stock/stock-log.md), [pending-master-file](pending-master-file.md)
- **looks-like-but-is-not:** [api-key](api-key.md), which authenticates the proxy, not the person

## If you change this

- **Hits:** every `master_api` view (masters, purchasing, sales, gudang) and `opname_api`; `admin-frontend/src/auth/`; `dev.sh` HRD stand-in; `check_hrd` command; document ids (user id must fit 7 digits)
- **Does not hit:** masters data; registration records no creator

## Surfaces

| Surface | Role |
|---|---|
| admin UI login / change password | writes the session |
| HRD service | owns credentials |
| `docker/deploy.sh` | reads `HRD_API_KEY` from the hrd-system repo (this repo points out) |

## See

- Source: [views.py](../../../backend/core/views.py), [hrd.py](../../../backend/core/hrd.py)
