---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/models/base.py:47
description: Abstract Partner and PIC, UpperCaseCharField, money/percent and qty-constraint helpers, shared choices
---

# Partner base and model helpers

The abstract bases and field helpers that every master and document reuses. Product word: none, since this is plumbing.

## Why this shape

Supplier and Customer share every field except id length and `limit_kredit`, so the fields live on one abstract `Partner`. Money is `DecimalField(15,2)` in exactly one place, so the bound the registration layer enforces (13 digits + 2) cannot drift between models. Quantity rules are named constraint builders, so every detail table spells "positive / non-negative / non-zero" the same way.

## Shape

- `UpperCaseCharField`: upper-cases on parse and on save. Used for every alphanumeric business id. `backend/core/models/base.py:7`
- `money_field()` 15,2 default 0; `percent_field()` 5,2. `backend/core/models/base.py:20`
- `positive_qty`, `nonnegative_qty`, `nonzero_qty`, `ends_differ` (dari ≠ ke). `backend/core/models/base.py:28`
- `Partner` (abstract): nama, npwp (16, validated), alamat (= Alamat PT), kota, no_telp, email, tanggal_daftar, aktif, keterangan, termin_hari. `backend/core/models/base.py:47`
- `PIC` (abstract): nama, jabatan, no_hp, email, aktif. `backend/core/models/base.py:66`
- `CorrectionReason` SALAH_KIRIM / BARANG_RUSAK (PE and DE). `JenisAlamat` KIRIM / TOKO / PT (outbound orders). `backend/core/models/base.py:81`
- Id validators `alnum_id(n)`, `numeric_id(n)`, `npwp_validator`: `backend/core/validators.py`

## Connected to

- **owns:** nothing (abstract)
- **owned-by:** none
- **joins:** inherited by [supplier](supplier.md), [customer](customer.md); helpers used across [documents](../documents/_index.md), [inbound](../inbound/_index.md), [outbound](../outbound/_index.md), [stock](../stock/_index.md)
- **looks-like-but-is-not:** `LokasiCustomer` has its own PIC columns (nama_pic …) and does not inherit `PIC`

## If you change this

- **Hits:** a migration for every concrete table that uses the field. The column kinds and bounds in `backend/core/registration/registry.py` and `parsing.py` (money bound, npwp). `docs/domain-model.md` shared conventions table
- **Does not hit:** the admin UI directly. It renders whatever `/api/masters/schema/` returns

## Surfaces

| Surface | Role |
|---|---|
| every model | inherits |
| registration parsing | mirrors the bounds |

## See

- Source: [base.py](../../../backend/core/models/base.py)
