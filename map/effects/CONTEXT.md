# Change impact: what to open before a change

A catalog. Find the thing you are changing, open the cards listed, and read their **If you change this**. Cards hold the waterfall; this file only points. If this file and a card disagree, fix the card, then this row.

## Masters and shared shape

| Changing | Open |
|---|---|
| a master column, kind or rule | [master-registry](../objects/platform/master-registry.md), the master's card, [master-registration](../processes/master-registration.md), [seed-test-data](../processes/seed-test-data.md) |
| Barang fields or prices, Kemasan (packaging tiers) | [barang](../objects/masters/barang.md), [pembelian](../processes/pembelian.md), [order-csv-intake](../processes/order-csv-intake.md) (hrg_retail defaults) |
| a lokasi type, a special id (GDG01 lantai, DLV01, OUT01), or the one-gudang rule | [lokasi-stock](../objects/masters/lokasi-stock.md), [denah-gudang](../objects/gudang/denah-gudang.md) (ties tipe RAK only), [konsinyasi-lokasi](../objects/masters/konsinyasi-lokasi.md) (not a tipe), [barang-rusak-hilang](../objects/stock/barang-rusak-hilang.md), [stock](../objects/stock/stock.md), [order-csv-intake](../processes/order-csv-intake.md) (`lokasi_available_stock`), [pindah-barang](../processes/pindah-barang.md), [fulfillment](../processes/fulfillment.md), [pembelian](../processes/pembelian.md), [seed-test-data](../processes/seed-test-data.md) |
| customer, lokasi customer, online store | [customer](../objects/masters/customer.md), [lokasi-customer](../objects/masters/lokasi-customer.md), [online-store](../objects/masters/online-store.md), [order-csv-intake](../processes/order-csv-intake.md) |
| a qty constraint helper or shared choice (CorrectionReason, JenisAlamat) | [partner-base](../objects/masters/partner-base.md), [penerimaan-barang-edit](../objects/inbound/penerimaan-barang-edit.md), [delivery-edit](../objects/outbound/delivery-edit.md) |
| document ids, a new document type | [reference-document](../objects/documents/reference-document.md), [document-header](../objects/documents/document-header.md) |

## Stock (the most connected area)

| Changing | Open |
|---|---|
| how stock rows change, locking, never-below-zero | [stock](../objects/stock/stock.md), [stock-log](../objects/stock/stock-log.md), then every process that posts stock: [pembelian](../processes/pembelian.md), [fulfillment](../processes/fulfillment.md), [pindah-barang](../processes/pindah-barang.md); KonsinyasiStock has its own writer, see [konsinyasi-lokasi](../objects/masters/konsinyasi-lokasi.md) |
| computer stock, `lokasi_available_stock()`, availability | [stock](../objects/stock/stock.md), [reservasi](../objects/stock/reservasi.md), [outbound-orders](../objects/outbound/outbound-orders.md) (`qty_komputer`), [order-csv-intake](../processes/order-csv-intake.md), [pending-release](../processes/pending-release.md), [pending-reserve](../processes/pending-reserve.md) (held claims) |
| anything that raises computer stock (a new post) | [pending-release](../processes/pending-release.md) (it must call the release hook; the retur count does), [stock-opname](../objects/stock/stock-opname.md) |
| reservasi (qty_reservasi / qty_dipakai / qty_dibatal) | [reservasi](../objects/stock/reservasi.md), [work-order](../objects/outbound/work-order.md), [picker](../processes/picker.md) (closes them), [checker](../processes/checker.md) (found again), [pending-reserve](../processes/pending-reserve.md), [pindah-barang](../processes/pindah-barang.md) (packed-waiting rule) |
| StockLog rules or what states read from it | [stock-log](../objects/stock/stock-log.md), [work-order](../objects/outbound/work-order.md) (loaded / handed off) |
| rusak or hilang stock (BR / BH), kembali; found stock (BK) | [barang-rusak-hilang](../objects/stock/barang-rusak-hilang.md), [barang-ketemu](../objects/stock/barang-ketemu.md), [stock](../objects/stock/stock.md), [fulfillment](../processes/fulfillment.md), [delivery-edit](../objects/outbound/delivery-edit.md), [pending-release](../processes/pending-release.md) |
| opname counts (the warehouse app's Opname: rak, three tries, BH / BK, orders decided again) | [opname](../processes/opname.md), [stock-opname](../objects/stock/stock-opname.md), [opname-percobaan](../objects/gudang/opname-percobaan.md), [tugas-opname](../objects/gudang/tugas-opname.md), [barang-rusak-hilang](../objects/stock/barang-rusak-hilang.md), [barang-ketemu](../objects/stock/barang-ketemu.md), [reservasi](../objects/stock/reservasi.md), [order-ditolak](../objects/outbound/order-ditolak.md), [work-order](../objects/outbound/work-order.md), [saran-purchase-order](../objects/inbound/saran-purchase-order.md), [akses-gudang](../objects/platform/akses-gudang.md) (Opname needs no tick: any listed worker counts their Tugas), [pending-release](../processes/pending-release.md) |

## Pembelian

| Changing | Open |
|---|---|
| PO fields, status, edit / cancel | [purchase-order](../objects/inbound/purchase-order.md), [pembelian](../processes/pembelian.md) |
| receiving or cost rules | [penerimaan-barang](../objects/inbound/penerimaan-barang.md), [barang](../objects/masters/barang.md), [pending-release](../processes/pending-release.md) |
| corrections | [penerimaan-barang-edit](../objects/inbound/penerimaan-barang-edit.md), [stock-log](../objects/stock/stock-log.md) |
| Saran Purchase Order (written with an OD, status, made into a PO, fulfilled by the PB, remade by a PB Edit, dismiss and who may) | [saran-purchase-order](../objects/inbound/saran-purchase-order.md), [penerimaan-barang](../objects/inbound/penerimaan-barang.md), [penerimaan-barang-edit](../objects/inbound/penerimaan-barang-edit.md), [system-controls](../processes/system-controls.md), [order-ditolak](../objects/outbound/order-ditolak.md), [purchase-order](../objects/inbound/purchase-order.md), [pembelian](../processes/pembelian.md), [seed-test-data](../processes/seed-test-data.md) |

## Penjualan

| Changing | Open |
|---|---|
| order columns, CSV format, order types | [outbound-orders](../objects/outbound/outbound-orders.md), [online-order](../objects/outbound/online-order.md), [order-csv-intake](../processes/order-csv-intake.md), [pending-master-file](../objects/platform/pending-master-file.md), [seed-test-data](../processes/seed-test-data.md) |
| order or WO state (PENDING, PROSES_GUDANG, PROSES_CHECKER … CLOSED, BATAL) or the order list filters | [outbound-orders](../objects/outbound/outbound-orders.md), [work-order](../objects/outbound/work-order.md), [picker](../processes/picker.md), [checker](../processes/checker.md), [fulfillment](../processes/fulfillment.md), [pending-reserve](../processes/pending-reserve.md) |
| the allocation rule, min_qty_diminta / min_qty_ditunggu, PENDING | [outbound-orders](../objects/outbound/outbound-orders.md), [order-ditolak](../objects/outbound/order-ditolak.md), [order-csv-intake](../processes/order-csv-intake.md), [pending-release](../processes/pending-release.md), [pending-reserve](../processes/pending-reserve.md), [seed-test-data](../processes/seed-test-data.md) |
| Order Ditolak (fields, alasan, screens) | [order-ditolak](../objects/outbound/order-ditolak.md), [order-csv-intake](../processes/order-csv-intake.md) (preview), [saran-purchase-order](../objects/inbound/saran-purchase-order.md) |
| picking (Terima Work Order, Selesai to a checker area) | [picker](../processes/picker.md), [reservasi](../objects/stock/reservasi.md), [work-order](../objects/outbound/work-order.md), [barang-rusak-hilang](../objects/stock/barang-rusak-hilang.md), [stock-opname](../objects/stock/stock-opname.md), [lokasi-stock](../objects/masters/lokasi-stock.md) (PACKING) |
| checking (blind count, Cari Barang / Barang Tidak Ketemu, final qty, barcode scanning) | [checker](../processes/checker.md), [surat-jalan](../objects/outbound/surat-jalan.md), [work-order](../objects/outbound/work-order.md), [barang-rusak-hilang](../objects/stock/barang-rusak-hilang.md), [cetak-barcode](../processes/cetak-barcode.md) (label formats the camera reads) |
| Surat Jalan, print, load, agreement, delivery edit after close, faktur | [fulfillment](../processes/fulfillment.md), [surat-jalan](../objects/outbound/surat-jalan.md), [work-order](../objects/outbound/work-order.md), [delivery-edit](../objects/outbound/delivery-edit.md), [stock-opname](../objects/stock/stock-opname.md), [retur-customer](../processes/retur-customer.md) (a DE shares one cap with the retur; what reads as delivered / handed over) |
| konsinyasi (KonsinyasiLokasi, KonsinyasiStock, KO destination, KP) | [konsinyasi-lokasi](../objects/masters/konsinyasi-lokasi.md), [konsinyasi-penjualan](../processes/konsinyasi-penjualan.md), [konsinyasi-penjualan card](../objects/outbound/konsinyasi-penjualan.md), [lokasi-customer](../objects/masters/lokasi-customer.md), [fulfillment](../processes/fulfillment.md), [delivery-edit](../objects/outbound/delivery-edit.md), [customer-retur](../objects/retur/customer-retur.md) (KR, `konsinyasi_tersedia`), [seed-test-data](../processes/seed-test-data.md) |

## Retur

| Changing | Open |
|---|---|
| customer retur (SR / OR / KR / TR: fields, state, entry, the shared cap, Nota Retur) | [customer-retur](../objects/retur/customer-retur.md), [retur-customer](../processes/retur-customer.md), [delivery-edit](../objects/outbound/delivery-edit.md), [fulfillment](../processes/fulfillment.md), [konsinyasi-lokasi](../objects/masters/konsinyasi-lokasi.md), [konsinyasi-penjualan](../processes/konsinyasi-penjualan.md), [outbound-orders](../objects/outbound/outbound-orders.md), [online-order](../objects/outbound/online-order.md), [seed-test-data](../processes/seed-test-data.md) |
| the warehouse app's Retur count (blind count, Hitung Ulang / Terima Hitungan, what it posts) | [retur-customer](../processes/retur-customer.md), [checker](../processes/checker.md) (the same count pattern), [stock-log](../objects/stock/stock-log.md), [pending-release](../processes/pending-release.md), [akses-gudang](../objects/platform/akses-gudang.md) (Retur tick) |
| Retur Pembelian (PR: supplier check, what stock it takes, money, picking) | [purchase-retur](../objects/retur/purchase-retur.md), [retur-pembelian](../processes/retur-pembelian.md), [stock](../objects/stock/stock.md), [reservasi](../objects/stock/reservasi.md), [pembelian](../processes/pembelian.md) |

## Gudang, Opname, platform

| Changing | Open |
|---|---|
| allowed moves, warehouse roles, Belum di rak | [pindah-barang](../processes/pindah-barang.md), [barang-pindah](../objects/stock/barang-pindah.md), [lokasi-stock](../objects/masters/lokasi-stock.md) |
| the Denah Gudang (blok, outline, rak shapes, tying a rak to a lokasi, the per-blok versi check) | [denah-gudang](../objects/gudang/denah-gudang.md), [lokasi-stock](../objects/masters/lokasi-stock.md), [master-registration](../processes/master-registration.md) (tipe lock), [kunci](../objects/gudang/kunci.md), [seed-test-data](../processes/seed-test-data.md) |
| barcodes (sidebar Gudang → Barcode → Cetak Barcode, Barcode Ganda) | [cetak-barcode](../processes/cetak-barcode.md), [barcode-histori](../objects/gudang/barcode-histori.md), [kunci](../objects/gudang/kunci.md) |
| opname password or assignments | [tugas-opname](../processes/tugas-opname.md), [opname-akses](../objects/gudang/opname-akses.md) |
| employee names from HRD (`HRD_SYSTEM_KEY`, `core/karyawan.py`) | [hrd-session](../objects/platform/hrd-session.md), [tugas-opname](../objects/gudang/tugas-opname.md), [system-controls](../processes/system-controls.md) |
| who may sign in, who may use Picker / Checker / Retur, the system admin, System Controls | [system-controls](../processes/system-controls.md), [akses-b2b](../objects/platform/akses-b2b.md), [akses-gudang](../objects/platform/akses-gudang.md) (warehouse app, Picker / Checker / Retur ticks), [saran-purchase-order](../objects/inbound/saran-purchase-order.md) (dismiss list), [hrd-session](../objects/platform/hrd-session.md) |
| sign-in, permissions, API key | [sign-in](../processes/sign-in.md), [hrd-session](../objects/platform/hrd-session.md), [akses-gudang](../objects/platform/akses-gudang.md) (which app a session is in), [api-key](../objects/platform/api-key.md) |
| the warehouse app (screens, phone limits, camera, deploy on port 5139) | [picker](../processes/picker.md), [checker](../processes/checker.md), [retur-customer](../processes/retur-customer.md), [akses-gudang](../objects/platform/akses-gudang.md), `warehouse-frontend/`, `docker/warehouse-frontend/` |
| any CSV import (preview / confirm) | [pending-master-file](../objects/platform/pending-master-file.md) and the flow's process card |

## Known drift to fix

- None known. The leftover `/api/purchasing/putaway/` was removed on 2026-12-18 ([barang-pindah](../objects/stock/barang-pindah.md)).

## What points in from outside

Not recorded yet. The owner deferred this on 2026-12-09 until deployment exists; `docker/` now builds and deploys both apps (admin app on port 5138, warehouse app on 5139, whose camera needs a TLS proxy in front), so the list is due from the owner. When a deploy host, proxy, CI job or other service points at paths or ports here, add it to the card it lands on and list it below.

This repo points out (not in): `docker/deploy.sh` copies `HRD_API_KEY` from a sibling hrd-system checkout, and `HRD_SYSTEM_KEY` is HRD's `SYSTEM_API_KEY`; see [hrd-session](../objects/platform/hrd-session.md).
