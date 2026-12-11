---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-11 de84361
entity: backend/core/models/base.py:47
description: Abstract Partner and PIC, UpperCaseCharField, qty constraint helpers, CorrectionReason, JenisAlamat
---

# Partner base and model helpers

Shared building blocks for models. Code: `core/models/base.py`.

## Why this shape

Supplier and Customer share every contact field, so they share an abstract `Partner`. The qty helpers keep check-constraint names uniform, and `UpperCaseCharField` makes ids case-insensitive on input. `CorrectionReason` is shared by PE and DE; `JenisAlamat` by SO/KO/TO.

## Shape

- `UpperCaseCharField`. `backend/core/models/base.py:7`
- `money_field` (15,2), `percent_field` (5,2). `backend/core/models/base.py:20`
- `positive_qty`, `nonnegative_qty`, `nonzero_qty`, `ends_differ`. `backend/core/models/base.py:28`
- `Partner`, `PIC` abstract. `backend/core/models/base.py:47`, `backend/core/models/base.py:66`
- `CorrectionReason` (SALAH_KIRIM, BARANG_RUSAK), `JenisAlamat`. `backend/core/models/base.py:81`, `backend/core/models/base.py:86`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [supplier](supplier.md), [customer](customer.md), [penerimaan-barang-edit](../inbound/penerimaan-barang-edit.md), [delivery-edit](../outbound/delivery-edit.md), [outbound-orders](../outbound/outbound-orders.md)
- **looks-like-but-is-not:** a model; nothing here has a table

## If you change this

- **Hits:** every model using the helper (a migration per changed constraint); choices are matched as text in order CSV (`jenis_alamat`) and PE form (`keterangan`)
- **Does not hit:** documents' id scheme ([reference-document](../documents/reference-document.md))

## Surfaces

| Surface | Role |
|---|---|
| none directly | |

## See

- Source: [base.py](../../../backend/core/models/base.py)
