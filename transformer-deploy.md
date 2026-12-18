# Transformer: what you have to do to deploy

Written 2026-12-18 after implementing `transformer-plan.md`. Nothing has been committed or deployed. All three repos have changes waiting for you.

## 0. Review and commit (nothing is committed)

- **konsinyasi** (`/home/kenzie/konsinyasi`, was clean at `7e637a5`): 8 files.
  - `api/transformer.py`: the 4 GET endpoints.
  - `api/urls.py`: their routes.
  - `api/test_transformer.py`: 6 tests.
  - `purchase_order/models.py` and the migration `0011_purchaseorder_tanggal_delivery.py`.
  - `konsinyasi/settings.py`: `TRANSFORMER_API_KEY`.
  - `docker/docker-compose.yml` and `docker/.env.example`.
  - `TransformerEndpoint.md`.
  - Full suite: 105 tests OK.
- **b2b-system**: my changes are mixed in with your own uncommitted work (205 files before I started). Mine:
  - The `backend/core/ingest/` package: `entities.py`, `views.py`, `urls.py`.
  - The command `ingest_file`.
  - The migration `0016_transformer_sync.py`.
  - Models: `Barang.blokir`; LokasiCustomer `id` (6-char code) + `nama`; `ReferenceDocument.no_sumber` / `status_sumber` / `buat(tanggal=…)`; `MigrasiStock` / `MigrasiStockDetail` (doc type MS).
  - `sales/state.py`: the state of synced work orders.
  - `sales/picking.py`: synced work orders are left out of the picker's queue.
  - `sales/orders.py`: lokasi customer code, plus `no_sumber` on order detail.
  - Registration: registry, parsing, records, serialize.
  - Seed data and tests: `test_ingest.py` is new; registration, sales, gudang, purchasing and domain tests were updated for the code ids.
  - Admin UI: masters fields, CSV examples, the child tab id column, `OrderDetailPage` "No. Sumber".
  - Settings `TRANSFORMER_KEY`, `b2b_system/urls.py`, `docker/docker-compose.yml`, `docker/.env.example`.
  - The `.gitignore` line `/transformer/`.
  - Map cards: barang, lokasi-customer, reference-document and work-order are updated; transformer-sync and migrasi-stock are new; indexes and the AGENTS.md glossary.
  - `./test.sh --check` is green: 202 tests plus both typechecks.
- **transformer** (`b2b-system/transformer/`, its own new git repo, branch `main`, no commits yet): run `git add -A && git commit` there. `.env` and `data/` are gitignored. 13 tests: `python -m unittest discover -s tests -t .`

## What I tested

- **Konsinyasi:** 105 tests OK. Its new endpoints have **not** run against the live konsinyasi (not deployed), so the konsinyasi half of the sync has only been tested with fakes.
- **b2b:** `./test.sh --check` is green (202 tests plus both typechecks). Migration 0016 went forward and back on a copy of the dev SQLite DB.
- **End to end against real app80**, read-only, into a scratch b2b on SQLite (`SOURCES=app80`):
  - First load: 447 s, **0 errors**. Everything was created: 439 rak, 2,652 suppliers, 909 customers, 1,721 lokasi customer, 35,720 barang, 3,372 stock rows, 211 PO, 137 PB, 1,724 SO, 1,314 TO, 126 OO.
  - b2b stock equals app80 exactly: 3,372 barang, 1,035,826 units.
  - Second run: 2 s, nothing sent (nothing had changed).
- **Fixed along the way:**
  - 47 suppliers were refused for emails Django rejects. Their 700 barang and ~180 documents failed with them.
  - Refused barang were never retried.
  - Retur receipts (`no_po` = "Retur AC").
  - SOs and POs with no lines.

## 1. Konsinyasi (192.168.0.110)

1. Back up its MySQL first. The migration only adds one nullable column (`purchase_order.tanggal_delivery`), but it is production.
2. Generate a key: `openssl rand -hex 32`. Put it in konsinyasi `docker/.env` as `TRANSFORMER_API_KEY=<key>`.
3. Deploy with plain `./docker/deploy.sh`. **Not** `--full` or `--test`: those wipe the database. The backend runs `migrate` on start.
4. Check: `curl -H 'apikey: <key>' http://192.168.0.110:8080/api/transformer/customers/?page_size=1` returns 200. Without the key it returns 401.
5. POs that reached delivery before this deploy have `tanggal_delivery` empty. The transformer then uses `status_sejak` for their Surat Jalan date (agreed in the plan).

Note: `makemigrations --check` in konsinyasi already reported a missing migration for `stok_cabang` (`PerubahanStok.id_brg`) before my change. I left it alone.

## 2. b2b-system

1. **Back up the MySQL volume first.** Migration `0016_transformer_sync` changes LokasiCustomer's primary key from an auto number to a 6-char code. Existing rows keep their number zero-padded (7 → `000007`), and every SO, KO, TO and KonsinyasiLokasi pointing at them is moved. I tested it forward and backward on SQLite, but **not on MySQL**. Django's MySQL schema editor handles a primary key type change with incoming FKs, but take a `mysqldump` anyway.
2. Any LokasiCustomer you registered by hand in the deployed b2b keeps its padded number as its id (`000001`…). The transformer's rows use app80 codes (GLMA89…), so they don't collide unless app80 has an id_cust like `000001`. Check `SELECT id FROM core_lokasicustomer` after migrating.
3. Generate a key: `openssl rand -hex 32`. Put it in b2b `docker/.env` as `TRANSFORMER_KEY=<key>`. Blank keeps the ingest API off.
4. Make sure `GDG01` (LANTAI) exists in the deployed b2b. The transformer puts stock with no rak code there, and does not create it.
5. Deploy: `docker/deploy.sh --build`. The backend runs `migrate` on start.
6. If the deployed b2b holds test or sample data (seeded orders, stock), clear it before the first sync. Otherwise sample stock and orders sit next to the copied ones. The transformer never deletes masters.

## 3. Transformer

Put it on the machine that runs b2b, or anywhere that can reach 192.168.0.224:3306, 192.168.0.110:8080 and b2b's backend port (8038).

1. `cd transformer/docker && ./deploy.sh`. The first time it creates `docker/.env` and copies `B2B_API_KEY` / `B2B_TRANSFORMER_KEY` from `../../docker/.env`, then stops and lists what is still blank. Fill in:
   - `APP80_PASSWORD`: the app80 user `transformer`'s password.
   - `KONSINYASI_API_KEY`: konsinyasi's `TRANSFORMER_API_KEY`.
   - `B2B_URL`: default `http://host.docker.internal:8038` (same machine as b2b).
2. `./deploy.sh --check`: app80, konsinyasi and b2b must all say ok.
3. `./deploy.sh --dry-run`, then read what it would send (README tells how to copy the files out). `./deploy.sh --report <id>` lists what it skipped.
4. **First sync**: `./deploy.sh --run-now`. Against my local test it took about 7.5 minutes for app80 alone, most of it the 35,720 barang; on MySQL it may differ. Later runs take seconds. Then `./deploy.sh` starts the schedule.
5. The plan's step 5 says to review the first report together before pointing it at the deployed b2b. My local run's numbers are under "What I tested" above. Its report: 91 supplier emails blanked, 110 negative stocks sent as 0, 10 suppliers with 2-character ids, 7 retur receipts, 7 SO and 2 PO with no lines.

## 4. Decisions I made without you (change them if wrong)

- **Rak ids.** App80 rak codes are 4 characters (`A000`) and b2b LokasiStock ids must be 5, so rak `A000` becomes LokasiStock `RA000`, named "Rak A000". 439 rak. Codes that are not 4 characters (`A99`, `106`, `-`, HTML junk; about 75 barang) put their stock on GDG01, and the report names them.
- **Online orders.** Only `sl_struk` of customer `TPBB01` becomes an Online Order (126 in December). Change `ONLINE_CUSTOMERS` if more customers belong.
- **Customer nama.** A Customer's `nama` is the lowest id_cust's `nm_pkp` (the PT name), or `nama_cust` when that is blank. Paperclip is "Paperclip".
- **Supplier PICs.** They come from md/sm/s/acc + kontak. A supplier with none gets one PIC named after itself, because b2b requires a PIC.
- **App80 SO allocation.** An app80 SO with a faktur counts as allocated (qty_alokasi = the faktur qty), even when its own pos is still N. An open SO without a faktur stays PENDING, so b2b allocates it after cutover.
- **Synced work order state.** A synced work order reads CLOSED, or IN_DELIVERY while its KO is at delivery/revisi in konsinyasi. No picker or checker. The warehouse app never offers it.
- **Konsinyasi DE reason.** A konsinyasi selesai with qty_final ≠ qty_gudang becomes a Delivery Edit with alasan `SALAH_KIRIM` (b2b requires one of SALAH_KIRIM/BARANG_RUSAK).
- **Several sr_mc on one sr_mo.** They are merged into one Surat Jalan (b2b allows one per order), and the report notes it.
- **Supplier ids.** 10 app80 suppliers have 2-character ids (DJ, MC, OA, PG, PL, SV, TD, TF, TK, VD). They are skipped, and no barang uses them.
- **Negative stock.** 110 barang have negative `saldo_akhir`. They are sent as 0 and reported.
- **Bad emails.** 91 supplier or PIC emails are ones b2b refuses (`…@agromediagroup.c`, `…@datascrip.co.i`, `…@vip.163com`, `…@qq.com-`). They are blanked and reported, and the supplier still comes over. A PIC named `-` is dropped. Fix the emails in app80 and the next run carries them over.
- **Retur receipts.** 7 PBR receipts have `no_po` "Retur AC". They are skipped until b2b has Retur.
- **Empty documents.** 7 open SOs (e.g. 8024100164) and 2 POs have no lines in app80. They are skipped and reported each run, and come over once they have lines.

## 5. At cutover

1. Close or finish deliveries that are still out in konsinyasi first. A synced IN_DELIVERY work order never loaded stock onto DLV01 in b2b, so b2b's agreement step cannot post it.
2. Stop the transformer: `transformer/docker/deploy.sh --down`.
3. Blank `TRANSFORMER_KEY` in b2b (the API turns off), then remove `core/ingest/`, `ingest_file`, `MigrasiStock`, `no_sumber` / `status_sumber` and the synced-work-order rule in `sales/state.py` and `sales/picking.py` when convenient.
4. Remove konsinyasi's `/api/transformer/` endpoints and blank `TRANSFORMER_API_KEY`.
5. Drop the app80 user: `DROP USER 'transformer'@'192.168.0.%';`
