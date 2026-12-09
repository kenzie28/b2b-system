---
type: object
cluster: inbound
universe: schema-only
status: verified
verified: 2026-12-09 working tree on df8dc4a (uncommitted)
entity: backend/core/models/documents.py:271
description: PE receipt correction (Salah Kirim / Barang Rusak) on a received PO; qty_delta lines, may be negative
---

# PenerimaanBarangEdit and PenerimaanBarangEditDetail

A correction to a received PO. Product: PE. The reason is `keterangan`: Salah Kirim or Barang Rusak.

## Why this shape

Corrections are new documents, never edits of the PB, so the receipt stays as posted and the current amounts are PB + Σ PE. Lines carry a signed `qty_delta` (non-zero) and the new money. PE is one of only two types allowed a negative `StockLog.qty`.

## Shape

- dokumen PK, purchase_order FK PROTECT (`edits`), tanggal_edit, keterangan `CorrectionReason`. `backend/core/models/documents.py:271`
- Detail: unique (PE, barang), qty_delta ≠ 0, dpp_terbaru, ppn_terbaru. `backend/core/models/documents.py:291`

## Connected to

- **owns:** PenerimaanBarangEditDetail
- **owned-by:** [purchase-order](purchase-order.md)
- **joins:** [stock](../stock/stock.md) at the gudang, [barang](../masters/barang.md)
- **looks-like-but-is-not:** [delivery-edit](../outbound/delivery-edit.md), the outbound correction with the same reasons

## If you change this

- **Hits:** `EDIT_DOCUMENT_TYPES` (negative-log rule in [stock-log](../stock/stock-log.md)); "Current receipt amounts" in the spec; the qty_sisa floor check against [reservasi](../stock/reservasi.md)
- **Does not hit:** the PB rows

## Surfaces

| Surface | Role |
|---|---|
| pembelian screens | not built yet |

## See

- Source: [documents.py](../../../backend/core/models/documents.py)
- Spec: [pembelian-flow.md](../../../docs/pembelian-flow.md), "Correct the receipt"
