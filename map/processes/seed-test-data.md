---
type: process
status: verified
verified: 2026-12-18 PENDING
universe: live
description: manage.py seed_test_data [--reset] for sample masters; ./seed-test.py for documents in every flow and state
consumes: [../objects/platform/master-registry.md]
produces: [../objects/masters/supplier.md, ../objects/masters/customer.md, ../objects/masters/barang.md, ../objects/masters/lokasi-stock.md, ../objects/masters/online-store.md, ../objects/stock/stock.md]
---

# Seed test data

Loads fixed sample data into the local database for development and tests.

## Input → Movement → Output

The input is constants in the command. Masters go through `create_record` / `save_rows`, so they pass the same validation as the UI; existing ids are skipped. Sample stock rows are written straight to `Stock` (no StockLog, no document). `--reset` deletes those ids first.

`./seed-test.py` (repo root) always deletes the local SQLite file (owner, 2026-12-11: test data is never kept), migrates, runs `seed_test_data`, then drives every flow through the real services: POs (received, with a Penerimaan Edit, open, an open one for 0001005 to receive by hand and release the PENDING orders, cancelled), Pindah barang and Cetak Barcode, a Barang Rusak marked on RAK01 and partly back (kembali), SO, KO and TO in all six states (Pending, Batal, Proses Gudang, Ready To Send, In Delivery, Closed) and OO in its four (online orders never wait, so no Pending or Batal), plus an SO in Proses Checker, allocation cases for SO, KO and TO against barang 0001007 (10 in stock when each type's file is confirmed; a receipt tops it up between types): a line below `min_qty_diminta` (OD `DI_BAWAH_MIN_QTY`), stock short of `qty_diminta` (OD `STOCK_KURANG`), no stock left so every line is rejected and the order is Closed with no WO (OD `STOCK_KOSONG`), `min_qty_ditunggu` met, and `min_qty_ditunggu` not met (Pending), plus closed SO variants (exact, agreement DE, two DEs after close, short pick, where the picker writes a Barang Hilang, nothing found by the picker; the later DE with Barang Rusak writes a Barang Rusak), a Saran Purchase Order per Order Ditolak line, with the SO ones on 0001007 fulfilled (on a received restock PO), the KO ones on 0001007 dalam proses on an open PO, one dismissed (the seed user is put on the System Controls dismiss list) and the rest pending, a Pending SO that holds stock (Reserve stock, posted last so it holds only the 0001001 left; it has no WO until allocated; owner, 2026-12-12: the seed makes no manual cancel), a Konsinyasi Penjualan from the closed KO, retur (an SR in each state: Diajukan, Sedang Dihitung by 0000011, Selesai counted one short with Terima Hitungan, Batal; an OR and a TR Selesai; a KR Diajukan from KNS01; a Retur Pembelian to SUP2; counts go through `counting.terima` / `counting.selesai`), Tugas Opname with password `opname123`, a [Denah Gudang](../objects/gudang/denah-gudang.md) in two blok (Lantai 1, an L-shaped 30 x 20 m outline with RAK01 to RAK03 tied and five rak drawn but not tied; Lantai 2, a differently shaped floor with RAK04 tied and two rak not tied; RAK03, RAK04 and RAK05 registered by the script; RAK05 left off the plan), and System Controls rows, including the warehouse app's list (0000011 Picker and Retur, 0000012 all three ticks). Work orders go through the warehouse app's services (owner, 2026-12-17): 0000011 picks every work order past Proses Gudang (`take`, then `picking.selesai` to PCK01) and 0000012 checks it, counting what was picked (`checking.selesai`, which makes the Surat Jalan); one SO picked by 0000011 waits for Check Work Order; the Proses Gudang SO is taken by 0000012 and not finished; the rest wait for Terima Work Order. Stock comes only from PB logs, so it adds up. It never touches MySQL.

## Why this shape

Seeding masters through the services keeps sample data valid when rules change: a broken rule fails the seed. The command registers one LANTAI (`GDG01`), two RAK, one PACKING (`PCK01`), `DLV01` and `OUT01` (`seed-test.py` adds RAK03 to RAK05 for the Denah Gudang), as the one-gudang decision has it (see [lokasi-stock](../objects/masters/lokasi-stock.md)).

## Steps

1. `./dev.sh` or `./test.sh --seed` → `python3 manage.py seed_test_data`. `dev.sh:102`
2. `handle` → suppliers, customers, simple masters (barang 0001001 with kemasan PACK 10, BOX 50, KARTON 200), konsinyasi lokasi KNS01 (Blok B). `backend/core/management/commands/seed_test_data.py:171`
3. `insert` / `insert_rows` → registration services. `backend/core/management/commands/seed_test_data.py:262`
4. `ensure_stock` → `Stock.objects.get_or_create`. `backend/core/management/commands/seed_test_data.py:247`
5. `--reset` deletes in dependency order. `backend/core/management/commands/seed_test_data.py:282`
6. `./seed-test.py` → `Seeder.run`. Kept working by `SeedTestScriptTests`, which also checks every type × state, every OD alasan, a Closed-without-WO order per customer type, every PO status, a WO being picked and one waiting for the checker, finished WOs whose reservasi are closed and whose Surat Jalan lines equal the checked qty, the warehouse list, every customer retur type with SR in every state and one Retur Pembelian, and a saran per OD line in every status are present. The sample CSV writer's `_pick` returns nothing for a count of 0 (fixed 2026-12-18: it returned the whole pool, which the retur's stock changes exposed as a too-long TO file). `backend/core/tests/test_seed.py`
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
