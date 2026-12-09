---
type: object
cluster: outbound
universe: schema-only
status: verified
verified: 2026-12-09 df8dc4a
entity: backend/core/models/documents.py:453
description: KP monthly consignment sales report for one konsinyasi lokasi; periode must be the 1st
---

# KonsinyasiPenjualan and KonsinyasiPenjualanDetail

The monthly report of what a consignee sold from stock sent by KO. Product: KP.

## Why this shape

Consignment stock sits at a KONSINYASI `LokasiStock` until it sells, so KP is keyed on lokasi + month, not on an order. `periode` is pinned to day 1 by both a check and `save()`. "One KP per periode and lokasi" is **not** a DB constraint; the spec makes the post enforce it (a known race, listed in its Uncertainties).

## Shape

- dokumen PK, periode (day = 1), lokasi FK LokasiStock. `backend/core/models/documents.py:453`
- Detail: unique (KP, barang), qty ≥ 0, hrg_jual, diskon_persentase. `backend/core/models/documents.py:479`

## Connected to

- **owns:** its detail lines
- **owned-by:** [reference-document](../documents/reference-document.md)
- **joins:** [lokasi-stock](../masters/lokasi-stock.md), [barang](../masters/barang.md)
- **looks-like-but-is-not:** a KO. KP is not in `ORDER_DOCUMENT_TYPES` and gets no work order

## If you change this

- **Hits:** "Konsinyasi penjualan" in the spec; stock at the konsinyasi lokasi
- **Does not hit:** WorkOrder

## Surfaces

| Surface | Role |
|---|---|
| penjualan screens | not built yet |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
- Spec: [penjualan-flow.md](../../../docs/penjualan-flow.md), "Konsinyasi penjualan"
