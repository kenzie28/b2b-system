---
type: process
status: verified
verified: 2026-12-16 PENDING
universe: live
description: manage.py seed_test_data [--reset] for sample masters; ./seed-test.py for documents in every flow and state
consumes: [../objects/platform/master-registry.md]
produces: [../objects/masters/supplier.md, ../objects/masters/customer.md, ../objects/masters/barang.md, ../objects/masters/lokasi-stock.md, ../objects/masters/online-store.md, ../objects/stock/stock.md]
---

# Seed test data

Loads fixed sample data into the local database for development and tests.

## Input → Movement → Output

The input is constants in the command. Masters go through `create_record` / `save_rows`, so they pass the same validation as the UI; existing ids are skipped. Sample stock rows are written straight to `Stock` (no StockLog, no document). `--reset` deletes those ids first.

`./seed-test.py` (repo root) always deletes the local SQLite file (owner, 2026-12-11: test data is never kept), migrates, runs `seed_test_data`, then drives every flow through the real services: POs (received, with a Penerimaan Edit, open, an open one for 0001005 to receive by hand and release the PENDING orders, cancelled), Pindah barang and Cetak Barcode, a Barang Rusak marked on RAK01 and partly back (kembali), SO, KO and TO in all six states (Pending, Batal, Proses Gudang, Ready To Send, In Delivery, Closed) and OO in its four (online orders never wait, so no Pending or Batal), allocation cases for SO, KO and TO against barang 0001007 (10 in stock when each type's file is confirmed; a receipt tops it up between types): a line below `min_qty_diminta` (OD `DI_BAWAH_MIN_QTY`), stock short of `qty_diminta` (OD `STOCK_KURANG`), no stock left so every line is rejected and the order is Closed with no WO (OD `STOCK_KOSONG`), `min_qty_ditunggu` met, and `min_qty_ditunggu` not met (Pending), plus closed SO variants (exact, agreement DE, two DEs after close, short checkout, which writes a Barang Hilang, nothing found at checkout; the later DE with Barang Rusak writes a Barang Rusak), a Saran Purchase Order per Order Ditolak line, with the SO ones on 0001007 fulfilled (on a received restock PO), the KO ones on 0001007 dalam proses on an open PO, one dismissed (the seed user is put on the System Controls dismiss list) and the rest pending, a Pending SO that holds stock (Reserve stock, posted last so it holds only the 0001001 left; its WO is Ditahan; owner, 2026-12-12: the seed makes no manual Batal Reservasi), a Konsinyasi Penjualan from the closed KO, Tugas Opname with password `opname123`, a [Denah Gudang](../objects/gudang/denah-gudang.md) (an L-shaped 30 x 20 m outline; RAK03, RAK04 and RAK05 registered by the script; RAK01 to RAK04 tied to drawn rak, four rak drawn but not tied, RAK05 left off the plan), and System Controls rows. Stock comes only from PB logs, so it adds up. It never touches MySQL.

## Why this shape

Seeding masters through the services keeps sample data valid when rules change: a broken rule fails the seed. Note the seed registers a second gudang `GDG02`, which goes against the one-gudang decision (see [lokasi-stock](../objects/masters/lokasi-stock.md)).

## Steps

1. `./dev.sh` or `./test.sh --seed` → `python3 manage.py seed_test_data`. `dev.sh:101`
2. `handle` → suppliers, customers, simple masters, konsinyasi lokasi KNS01 (Blok B). `backend/core/management/commands/seed_test_data.py:167`
3. `insert` / `insert_rows` → registration services. `backend/core/management/commands/seed_test_data.py:258`
4. `ensure_stock` → `Stock.objects.get_or_create`. `backend/core/management/commands/seed_test_data.py:243`
5. `--reset` deletes in dependency order. `backend/core/management/commands/seed_test_data.py:278`
6. `./seed-test.py` → `Seeder.run`. Kept working by `SeedTestScriptTests`, which also checks every type × state, every OD alasan, a Closed-without-WO order per customer type, every PO status, one Ditahan WO, no manual RB, and a saran per OD line in every status are present. `backend/core/test_seed.py`
7. Sample upload files (owner, 2026-12-13): after seeding, `OrderCsvWriter` writes `sample-so.csv`, `sample-ko.csv`, `sample-to.csv` and `sample-oo.csv` in the repo root (git-ignored). `--csv-rows N` sets the rows per file (default 20, 0 = none) and `--lines-per-order N` the barang lines per order (default 3). Orders cycle through allocate-in-full, a rejected line, and Pending (not OO). One stock budget covers all four in that upload order. SO/KO/TO have no customer_lokasi or jenis_alamat column; the summary says what to pick in the upload window. Each file is run through `inspect_orders`, and one that would not confirm stops the seed. `test_seed.py` checks the row count. `seed-test.py`

## If you change this

- **Hits:** `seed-test.py` (any change to a service signature or rule it drives; `test_seed.py` fails first); `test.sh` reset id list (comment at top); `test_seed.py`; the lokasi the code relies on (GDG01 LANTAI, DLV01, OUT01, PCK01 PACKING)
- **Does not hit:** the Docker MySQL database; seeding writes local SQLite only

## Surfaces

| Surface | Role |
|---|---|
| developer | runs it |

## See

- Source: [seed_test_data.py](../../backend/core/management/commands/seed_test_data.py)
