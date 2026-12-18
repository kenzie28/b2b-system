---
type: object
cluster: masters
universe: live
status: verified
verified: 2026-12-18 PENDING
entity: backend/core/models/masters.py:77
description: A customer store + ship-to address; SO/KO/TO point here
---

# LokasiCustomer

One store of a customer: shop address, ship-to address and the on-site contact. Code: `LokasiCustomer`. Orders pick it in the order upload window (not a CSV column since 2026-12-13, owner); the order keeps it as `customer_lokasi`.

## Why this shape

**Decision (owner, 2026-12-18): the id is a 6-char code, plus a `nama`.** It was an auto number. The code is app80's `sl_cust.id_cust` for every row the [transformer](../../processes/transformer-sync.md) copies (GLMA89; konsinyasi cabang 0001001 is 001001). Its first four chars usually name the company (Customer GLMA00), but not always: Paperclip stores `??PPCA` all sit under Customer PPCA00. Registration and CSV take `id` (6 chars A–Z / 0–9, upper-cased, immutable) and `nama`. Migration `0016_transformer_sync` gave existing rows their old number zero-padded (7 → 000007) with their customer's nama, and moved every SO, KO, TO and KonsinyasiLokasi that pointed at them.

An order needs a delivery address and a person to hand over to, which belong to a store, not to the customer company. `jenis_alamat` on the order picks which address prints (toko, kirim, or the PT's own). A [KonsinyasiLokasi](konsinyasi-lokasi.md) links back here, which is how a KO knows where consigned stock goes.

## Shape

- FK customer PROTECT `related_name='lokasi'`; alamat_toko, alamat_kirim, nama_pic, jabatan_pic, no_hp, email. `backend/core/models/masters.py:77`
- Order header FK. `backend/core/models/documents.py:157`
- Picked in the upload window: `order_lokasi` lists the choices (active customers; for KO only lokasi with one active KonsinyasiLokasi); `check_chosen` runs the pick through `parse_header` (positive integer id, customer aktif, KO rule). `backend/core/sales/views.py:184`, `backend/core/sales/csv_import.py:84`, `backend/core/sales/orders.py:176`
- KO destination: exactly one active KonsinyasiLokasi for this lokasi customer. `backend/core/stock.py:157`
- `id` CharField(6) PK (alnum), `nama` ≤ 200. `backend/core/models/masters.py:77`; id padding `pad_lokasi_customer_ids` `backend/core/migrations/0016_transformer_sync.py:22`; order intake reads the code `backend/core/sales/orders.py:192`

## Connected to

- **owns:** none
- **owned-by:** [customer](customer.md)
- **joins:** [outbound-orders](../outbound/outbound-orders.md); [konsinyasi-lokasi](konsinyasi-lokasi.md) (`customer_lokasi`)
- **looks-like-but-is-not:** [lokasi-stock](lokasi-stock.md); that is where stock sits, this is where an order ships

## If you change this

- **Hits:** `parse_header`, `check_chosen` and the upload window's lokasi list (`order_lokasi`); `resolve_address` (`backend/core/sales/orders.py:377`); KO agreement destination (`backend/core/sales/fulfillment.py:294`); print / faktur pages
- **Does not hit:** OnlineOrder

## Surfaces

| Surface | Role |
|---|---|
| admin UI Customer detail → Lokasi tab: Add, Upload CSV for that customer (only there; [master-registration](../../processes/master-registration.md)) | read / write |
| order upload window: Customer Lokasi and the address of each Jenis Alamat (Kirim = `alamat_kirim`, Toko = `alamat_toko`, PT = the customer's `alamat`) | reads |

## See

- Source: [masters.py](../../../backend/core/models/masters.py)
