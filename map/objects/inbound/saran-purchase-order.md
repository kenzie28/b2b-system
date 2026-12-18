---
type: object
cluster: inbound
universe: live
status: verified
verified: 2026-12-18 d91e529
entity: backend/core/models/inbound.py:160
description: One suggestion to buy per Order Ditolak line (barang, qty = qty_ditolak; not a document; never deleted); status PENDING / DALAM_PROSES (on a PO) / FULFILLED (PO received) / DISMISSED (System Controls list only); a PB Edit that lowers qty writes a new saran; an OD line that grows raises its PENDING saran or adds one
---

# SaranPurchaseOrder

A suggestion to buy what an order did not get. Code: `SaranPurchaseOrder`, module `backend/core/purchasing/saran.py`; who may dismiss: `SaranDismissAkses`. Sidebar: Pembelian → Saran Purchase Order.

## Why this shape

**Owner, 2026-12-12:** when an [OrderDitolak](../outbound/order-ditolak.md) is created, a matching Saran Purchase Order is created too, and from these the admin makes a [Purchase Order](purchase-order.md) per supplier. It needs no [reference document](../documents/reference-document.md) (it is a suggestion, not a document), and no detail table: each row carries its own barang and qty (denormalized). There is one row per OD line, written by `create_for` in the same transaction as the OD, with `qty = qty_ditolak`; it keeps an FK to that OD line so the list can show the order and alasan (one original per OD line; saran remade after a PB Edit share it).

**Status, never deleted (owner, 2026-12-12).** A saran is never deleted: `delete()` on the row and on any queryset raises, and the OD line FK is PROTECT. A stored `status` enum separates them, and every status stays visible on the page (Pending, Fulfilled, Dismissed, All):

| Status | Meaning | Set by |
|---|---|---|
| `PENDING` | waiting; `purchase_order` NULL | `create_for`; `remake_after_edit`; `grow`; back from DALAM_PROSES when its PO is cancelled (`release_po`) or a PO edit drops its barang (`unlink_removed`) |
| `DALAM_PROSES` | a Purchase Order was made from it, not yet received; `purchase_order` set | `link` inside `create_po` |
| `FULFILLED` | the PO's [Penerimaan Barang](penerimaan-barang.md) was created; final (a received PO cannot be edited or cancelled) | `fulfil` inside `receive` |
| `DISMISSED` | set aside; `dismissed_by`, `dismissed_at`, `alasan_dismiss` (required, ≤ 200) | `dismiss`, only from PENDING |

Check constraints keep `purchase_order` set exactly when DALAM_PROSES or FULFILLED and `dismissed_by` / `dismissed_at` set exactly when DISMISSED. **Owner, 2026-12-12:** a PO made → Dalam Proses; its PB created → Fulfilled (the whole PO's saran, whatever qty the PB took; short receipts are handled by a PB Edit). A dismissed saran is final: it cannot be dismissed again, put on a PO, or brought back (no un-dismiss was asked for).

**PB Edit makes a new saran, never undoes the old one (owner, 2026-12-12).** When a [Penerimaan Barang Edit](penerimaan-barang-edit.md) lowers a received qty, the FULFILLED saran stays FULFILLED and `remake_after_edit` writes a NEW PENDING saran for the shortfall, on the same OD line, with `asal` = the fulfilled saran and `penerimaan_barang_edit` = the PE. How much (Claude's reading, not yet confirmed): per barang, S = the PO's fulfilled saran qty; only the growth of max(0, S − received qty) is remade, so a PO that bought more than the saran asked remakes nothing until the received qty drops below S; split over the fulfilled saran newest first, each capped at what was not yet remade from it. A later PE that raises the qty again does not cancel a remade saran (it can be dismissed).

**An OD line that grows (owner, 2026-12-17).** An [opname](../../processes/opname.md) count can decide an order again and make an OD line refuse more. Its newest PENDING saran is then raised by the growth; when the line has no PENDING saran (each is on a PO, fulfilled or dismissed), `grow` adds a NEW PENDING saran for the growth, with `asal` = the line's original saran and no PE. A line refused for the first time gets its own saran from `create_for`. So the PENDING and later saran of a line, PE remakes aside, always add up to its `qty_ditolak`. `remake_after_edit` counts only remakes with a PE, so a growth saran never shrinks a PE remake.

**Who may dismiss (owner, 2026-12-12):** only karyawan on the System Controls list "Employees Allowed To Dismiss Saran Purchase Order" (`SaranDismissAkses`, edited by the system admin like the sign-in list), plus the system admin, who always may. The API answers 403 for anyone else; the page hides the Dismiss button using `can_dismiss`.

The supplier is the barang's `supplier_default` at the time the PO is made, not stored, so a changed default moves pending saran to the new supplier. Making the PO goes through the normal PO form (prefilled: one line per barang with the saran qty summed and the last buy price), so the admin can still change qty and prices; `create_po` takes the saran ids and `link` checks, under row locks, that each is PENDING, belongs to the PO's supplier and has its barang on a PO line, else nothing is written (409). Choices made by Claude, not yet confirmed by the owner: one saran per OD line (not per OD), and inactive barang or suppliers are shown but cannot go on a PO.

## Shape

- Row: order_ditolak_detail FK (PROTECT; unique where `asal` is NULL), asal (self FK), penerimaan_barang_edit (only with `asal`; `asal` alone is a growth saran), barang FK, qty > 0, dibuat, `status` (PENDING / DALAM_PROSES / FULFILLED / DISMISSED, indexed), purchase_order FK nullable, dismissed_by, dismissed_at, alasan_dismiss; never-deleted queryset. `backend/core/models/inbound.py:160`
- Who may dismiss: `SaranDismissAkses` (karyawan_id PK, keterangan, ditambah_oleh, ditambah). `backend/core/models/system.py:56`
- Migration, with one PENDING saran per existing OD line. `backend/core/migrations/0006_saran_purchase_order.py`
- Written with the OD: `create_for`, called from `_write_order_ditolak` in `allocate`; grown: `grow`. `backend/core/purchasing/saran.py:39`, `backend/core/sales/reserve.py:229`, `backend/core/purchasing/saran.py:50`
- List, counts, supplier summary: `queryset` (`status` PENDING default, DALAM_PROSES, FULFILLED, DISMISSED, ALL), `counts`, `suppliers`. `backend/core/purchasing/saran.py:72`, `backend/core/purchasing/saran.py:97`, `backend/core/purchasing/saran.py:134`
- Into a PO and back: `link` in `create_po`, `unlink_removed` in `edit_po`, `release_po` in `cancel_po`; `serialize_po` returns `saran`. `backend/core/purchasing/saran.py:173`, `backend/core/purchasing/saran.py:205`, `backend/core/purchasing/saran.py:212`, `backend/core/purchasing/service.py:231`, `backend/core/purchasing/service.py:252`, `backend/core/purchasing/service.py:269`, `backend/core/purchasing/service.py:728`
- Fulfilled on the PB: `fulfil` in `receive`. `backend/core/purchasing/saran.py:217`, `backend/core/purchasing/service.py:562`
- Remade on a PB Edit: `remake_after_edit` in `correct`. `backend/core/purchasing/saran.py:222`, `backend/core/purchasing/service.py:687`
- Dismiss: `can_dismiss`, `dismiss`. `backend/core/purchasing/saran.py:266`, `backend/core/purchasing/saran.py:273`
- API: `saran/` (+ `counts`, `can_dismiss`), `saran/suppliers/`, `saran/suppliers/<id>/`, `saran/dismiss/`; System Controls `system/saran-dismiss/`; `/api/auth/me/` gives `can_dismiss_saran`. `backend/core/purchasing/views.py:138`, `backend/core/purchasing/views.py:149`, `backend/core/purchasing/views.py:155`, `backend/core/purchasing/views.py:162`, `backend/core/system/views.py:108`, `backend/core/views.py:53`, `backend/core/access.py:43`
- Tests: `backend/core/tests/test_saran.py`; seed has every status (the SO saran on 0001007 go on the first received restock PO, the KO ones on an open PO) and puts the seed user on the dismiss list (`seed-test.py`, `restock_alloc`, `po_from_saran`)

## Connected to

- **owns:** none
- **owned-by:** one [OrderDitolak](../outbound/order-ditolak.md) line
- **joins:** [purchase-order](purchase-order.md), [penerimaan-barang](penerimaan-barang.md) (Fulfilled), [penerimaan-barang-edit](penerimaan-barang-edit.md) (remade), [barang](../masters/barang.md) (`supplier_default`), [supplier](../masters/supplier.md); [System Controls](../../processes/system-controls.md) (dismiss list)
- **looks-like-but-is-not:** a PO line; a saran orders nothing until a PO is made from it. The old PO-for-shortage plan of the stock check (gone since `docs/design/order-ditolak.md`) made POs by itself; this only suggests

## If you change this

- **Hits:** `allocate` (every OD writes saran; an opname reprocess grows them); `create_po` / `edit_po` / `cancel_po` / `serialize_po`; `receive` and `correct`; System Controls; `SaranPage.tsx`, `PurchaseFormPage.tsx` (router-state prefill), `PurchaseDetailPage.tsx`, `SystemControlsPage.tsx`; sidebar Pembelian; seed and `test_seed.py`
- **Does not hit:** stock, allocation, the OD itself

## Surfaces

| Surface | Role |
|---|---|
| Pembelian → Saran Purchase Order: Pending (per supplier, tick saran, Make Purchase Order or Dismiss), Dalam Proses, Fulfilled, Dismissed, All | read, start a PO, dismiss |
| Purchase Order form (prefilled from saran) | write (DALAM_PROSES on save) |
| Penerimaan Barang / PB Edit | write (FULFILLED; new PENDING saran on a lowered qty) |
| Purchase Order detail ("From Saran") | read |
| System Controls → Employees Allowed To Dismiss Saran Purchase Order | who may dismiss (system admin only) |

## See

- Objects: [order-ditolak](../outbound/order-ditolak.md), [purchase-order](purchase-order.md)
- Process: [system-controls](../../processes/system-controls.md)
- Source: [saran.py](../../../backend/core/purchasing/saran.py)
