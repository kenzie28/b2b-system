# Transformer plan: app80 + konsinyasi → b2b-system

## How it runs
- `transformer/` is its own git repo inside b2b-system, listed in b2b-system's .gitignore. It copies one way, every day at 05:00, 12:00 and 17:00 Asia/Jakarta.
- app80 and konsinyasi stay the masters until cutover. One person uses b2b read-only meanwhile, with no edit lock.
- At cutover: stop the transformer, remove it and b2b's ingest API, and start writing in b2b.
- Documents come over if they are dated 2026-12-01 or later, or still open (any date). Masters are copied in full.
- `pos` is the posting flag: N = open, Y = posted, B = batal. A doc that is already B never comes over.
- If a synced doc becomes B later: SO/KO/TO/PO get batal = true. PB, SJ (with its WO), OnlineOrder and KP are deleted from b2b.
- Synced docs are records only and never post stock. Stock is matched separately (see Stock).
- Every synced row keeps its source key. Auto-id rows (PICs, documents) are tracked in an id map in the transformer's state DB.

## Sources
- app80: MariaDB 192.168.0.224, database app80, user `transformer`@`192.168.0.%` (SELECT on app80 only, 2 connections, 120 s statement cap). Credentials in transformer/.env.
- konsinyasi: http://192.168.0.110:8080/api/transformer/, header `apikey` = TRANSFORMER_API_KEY. Repo /home/kenzie/konsinyasi; check the deployed version before changing it.

## Masters (app80)
- sr_brg → Barang, every row: id_brg, barcode, nama_brg, id_supp → supplier_default, tgl_brg → tanggal_didaftar, tgl_beli → tanggal_terakhir_datang, keterangan, blokir.
- Barang.blokir = app80's exact code (0 = not blocked; 1–10 are reasons, see sr_brgblokirket). aktif = (blokir == 0). Both follow app80 on every run.
- satuan is ignored: no satuan change, no BarangKemasan.
- sr_brg.lokasi → LokasiStock RAK (ids like A000, C117, P024). Barang with no lokasi go to LANTAI.
- sr_supp → Supplier (every row): nama_pt, or else nama_supp; alamat1+2; kota; telp; email1; npwp cut to 16 digits; top → termin_hari; blokir Y → aktif = false.
- SupplierPIC from md_/sm_/s_/acc_ name+wa+email, and from kontak.
- sl_cust → Customer + LokasiCustomer. The first 4 chars of id_cust are the company: Customer.id = those 4 chars + '00' (GLMA89 → GLMA00, 001001 → 001000).
- Each sl_cust row becomes a LokasiCustomer: id = id_cust, nama = nama_cust, alm_outl → alamat_toko, alm_kirim → alamat_kirim, con_outl/jab_outl/hp_outl → PIC.
- If nama_pic or an alamat is blank, fall back to nama_cust and alamat_toko.
- Customer fields (nama, npwp, alamat, kota, telp, term → termin_hari, plafon → limit_kredit, blokir) come from the company's lowest id_cust.
- Paperclip stores: PPCA## and ??PPCA (AA–AG are store codes) all go under Customer PPCA00 "Paperclip", one LokasiCustomer each.
- PPCB## and ??PPCB are skipped. If one shows up on a synced doc, it goes in the run report.
- Store link: sl_cust.id_supp = the store's sr_supp code (PPCA26 ↔ PC26, AEPPCA ↔ PEAE). sr_mo.id_supp finds its LokasiCustomer through it.

## Stock (app80)
- sr_brg.saldo_akhir is the book stock. The `stock` table is ignored.
- First run: an opening balance per barang at its lokasi, by the MIGRASI user.
- Every run after that: one MIGRASI adjustment per barang whose saldo_akhir changed.
- KonsinyasiStock is matched to konsinyasi's StokCabang in the same way.

## Documents (app80)
- sl_sorder/_ → SalesOrder: kuantum → qty_diminta. Open = pos N.
- sl_jual/_ → SuratJalan of that SO (sl_jual.no_so = sl_sorder.no_so, at most one per SO). If sl_jual.revisi > 0, the lines come from sl_revjl_ (sl_revjl.no_faktur = sl_jual.no_faktur).
- A short SJ is kept as it is (we are often out of stock), and no OrderDitolak is created.
- sl_struk/_ → OnlineOrder: key (tanggal, no_struk). Lines join on id_counter + tanggal + no_struk, and qty → qty_diminta.
- Online store: one OnlineStore "TOKOPEDIA B2B", platform TIKTOK (customer TPBB01).
- sr_po/_ → PurchaseOrder. sr_pb/_ → PenerimaanBarang, kt_pb = PBR only.
- sr_mo/_ → TransferOrder to the store's LokasiCustomer. sr_mc/_ → its SuratJalan.
- Every synced SJ comes with a finished WorkOrder holding the same lines.

## Konsinyasi (source for all consignment)
- New in konsinyasi: four GET-only, paged endpoints using the GudangApiKeyAuthentication pattern with TRANSFORMER_API_KEY, with tests and a doc like ProsesGudangEndpoint.md:
- `customers/`: Customer + CabangCustomer.
- `purchase-orders/?changed_since=`: PO + details, status, status_sejak, tanggal_delivery.
- `penjualan/?periode_from=`: Penjualan rows.
- `stok-cabang/`: StokCabang rows.
- PurchaseOrder gets a new `tanggal_delivery` field (with a migration), set when the PO moves to delivery.
- Cabang 0001001 → LokasiCustomer 001001 under Customer 001000. Konsinyasi's fields win over sl_cust for these rows. Each cabang also gets a KonsinyasiLokasi with id = last 5 digits (01001).
- PurchaseOrder → KonsinyasiOrder: no_po as the source number, tanggal, cabang → customer_lokasi, jenis_alamat kirim/toko/pt → ALAMAT_KIRIM/TOKO/PT, min_qty_ditunggu.
- KO lines: qty_order → qty_diminta, min_qty → min_qty_diminta, qty_gudang → qty_alokasi.
- KO open = proses_gudang … revisi. selesai = closed. dibatalkan follows the cancel rule.
- A PO at delivery, revisi or selesai → one SJ (+ finished WO), lines = qty_gudang, date = tanggal_delivery (or status_sejak for older POs).
- At selesai, if qty_final ≠ qty_gudang → DeliveryEdit with qty_asli = qty_gudang and qty_selisih = qty_final − qty_gudang.
- Penjualan → KonsinyasiPenjualan: one per (cabang, periode), lines id_brg/qty. periode must be the 1st of the month. batal follows the cancel rule.

## Not migrated
- app80 consignment: sl_b2border/_, sl_sorder with kt_faktur FPC, and sl_jual FPC/FTC/FAC.
- Waiting for Retur in b2b: every rm_* table (including sr_brg.rm_lokasi/rm_saldo_akhir), sl_retjl, sr_retbeli, sr_retmc.
- No b2b equivalent: sr_spk, sr_mutasi. Receipts with kt_pb PTC or blank.
- Unused or out of scope: tmp_struk_, the `stock` table, sl_member, ac_*, django/kombu, sr_users/modules, brand/group/divisi/dept, and outdated tables (sl_kwfak, sr_hrgproc, sr_brgpus, sr_brgapi*, *_copy1/backup/a_old_*).
- sl_sale is used only as a month-end check against our totals.

## b2b-system changes (each with tests and its map card)
- Ingest API: POST /api/ingest/<entity>/, behind X-Api-Key plus TRANSFORMER_KEY (off when blank). Accepts gzip, upserts by source key, returns a result per row. Removed at cutover.
- Barang: `blokir` field (small int, default 0), shown in the screens and taken by registration and CSV.
- LokasiCustomer: `id` becomes a 6-char code (replacing the auto id) plus `nama`. FKs from orders and KonsinyasiLokasi move over, and registration and CSV take the code.
- Synced documents store their source doc number.
- A MIGRASI user and the stock adjustment it posts.
- A synced SJ creates its finished WorkOrder (no picker or checker).

## Sync mechanics (move as little as possible)
- New rows: read by key range from the last watermark. Doc numbers are sequential (80+yymm+serial), and line tables have an indexed auto-increment `id`.
- sr_brg is read by updated_at, and konsinyasi POs by changed_since.
- Changes to old rows: re-read the headers of open docs and docs from the last 14 days (status flips, revisions), then fetch lines only for headers that changed.
- The state DB keeps a hash per row (header + lines), and only rows whose hash changed are sent. Small masters (sr_supp, sl_cust, StokCabang) are read whole but diffed the same way.
- Stock: send only barang whose saldo_akhir changed.
- Payloads: only fields b2b stores, as gzip JSON in batches.
- The first load is separate and one-time. If HTTP is too slow, it goes as a file loaded by a b2b management command.
- Weekly safety net (Sunday 05:00): compare counts and hashes per table and month, and resend only rows that differ.
- Query care: never join on sl_jual_.no_faktur or sl_revjl_.no_revisi (no index). Use id ranges.

## Build order
1. konsinyasi: the endpoints, TRANSFORMER_API_KEY and tanggal_delivery, with tests and the doc. Deploying to 192.168.0.110 waits for a go-ahead.
2. b2b-system: everything under "b2b-system changes". Map cards updated and `./test.sh --check` green.
3. transformer/: repo and .gitignore entry, the two sources, one mapper per entity, the state DB (id map, hashes, run report), the push client, `--dry-run` and the scheduler.
4. First sync order: LokasiStock, Supplier, Customer/LokasiCustomer/KonsinyasiLokasi, Barang, then opening stock, then documents.
5. Dry run against a local b2b (`./dev.sh`) and review the report together before pointing it at the deployed b2b.
