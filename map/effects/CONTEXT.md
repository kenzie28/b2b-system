# Change impact: what to open before a change

A catalog. Find the thing you are changing, open the cards listed, and read their **If you change this**. Cards hold the waterfall; this file only points. If this file and a card disagree, fix the card, then this row.

## Masters and shared shape

| Changing | Open |
|---|---|
| a master column, kind or rule | [master-registry](../objects/platform/master-registry.md), the master's card, [master-registration](../processes/master-registration.md), [seed-test-data](../processes/seed-test-data.md) |
| Barang fields or prices | [barang](../objects/masters/barang.md), [pembelian](../processes/pembelian.md), [order-csv-intake](../processes/order-csv-intake.md) (hrg_retail defaults) |
| a lokasi type, a special id (GDG01 lantai, DLV01, OUT01), or the one-gudang rule | [lokasi-stock](../objects/masters/lokasi-stock.md), [denah-gudang](../objects/gudang/denah-gudang.md) (ties tipe RAK only), [konsinyasi-lokasi](../objects/masters/konsinyasi-lokasi.md) (not a tipe), [barang-rusak-lost](../objects/stock/barang-rusak-lost.md), [stock](../objects/stock/stock.md), [order-csv-intake](../processes/order-csv-intake.md) (`lokasi_available_stock`), [pindah-barang](../processes/pindah-barang.md), [fulfillment](../processes/fulfillment.md), [pembelian](../processes/pembelian.md), [seed-test-data](../processes/seed-test-data.md) |
| customer, lokasi customer, online store | [customer](../objects/masters/customer.md), [lokasi-customer](../objects/masters/lokasi-customer.md), [online-store](../objects/masters/online-store.md), [order-csv-intake](../processes/order-csv-intake.md) |
| a qty constraint helper or shared choice (CorrectionReason, JenisAlamat) | [partner-base](../objects/masters/partner-base.md), [penerimaan-barang-edit](../objects/inbound/penerimaan-barang-edit.md), [delivery-edit](../objects/outbound/delivery-edit.md) |
| document ids, a new document type | [reference-document](../objects/documents/reference-document.md), [document-header](../objects/documents/document-header.md) |

## Stock (the most connected area)

| Changing | Open |
|---|---|
| how stock rows change, locking, never-below-zero | [stock](../objects/stock/stock.md), [stock-log](../objects/stock/stock-log.md), then every process that posts stock: [pembelian](../processes/pembelian.md), [fulfillment](../processes/fulfillment.md), [pindah-barang](../processes/pindah-barang.md); KonsinyasiStock has its own writer, see [konsinyasi-lokasi](../objects/masters/konsinyasi-lokasi.md) |
| computer stock, `lokasi_available_stock()`, availability | [stock](../objects/stock/stock.md), [reservasi](../objects/stock/reservasi.md), [outbound-orders](../objects/outbound/outbound-orders.md) (`qty_komputer`), [order-csv-intake](../processes/order-csv-intake.md), [pending-release](../processes/pending-release.md), [pending-reserve](../processes/pending-reserve.md) (held claims) |
| anything that raises computer stock (a new post) | [pending-release](../processes/pending-release.md) (it must call the release hook), [stock-opname](../objects/stock/stock-opname.md) |
| claims (SR / RB / RP) | [reservasi](../objects/stock/reservasi.md), [work-order](../objects/outbound/work-order.md), [fulfillment](../processes/fulfillment.md), [pending-reserve](../processes/pending-reserve.md), [pindah-barang](../processes/pindah-barang.md) (packed-waiting rule) |
| StockLog rules or what states read from it | [stock-log](../objects/stock/stock-log.md), [work-order](../objects/outbound/work-order.md) (loaded / handed off) |
| rusak or hilang stock (BR / BL), kembali | [barang-rusak-lost](../objects/stock/barang-rusak-lost.md), [stock](../objects/stock/stock.md), [fulfillment](../processes/fulfillment.md), [delivery-edit](../objects/outbound/delivery-edit.md), [pending-release](../processes/pending-release.md) |
| opname counts (building the later screens) | [stock-opname](../objects/stock/stock-opname.md), [tugas-opname](../objects/gudang/tugas-opname.md), [pending-release](../processes/pending-release.md) (found stock releases PENDING orders), `git show 07c6a30:docs/gudang-flow.md` "Opname counts (later)" |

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
| order or WO state (PENDING, PROSES_GUDANG … CLOSED, BATAL) or the order list filters | [outbound-orders](../objects/outbound/outbound-orders.md), [work-order](../objects/outbound/work-order.md), [fulfillment](../processes/fulfillment.md), [pending-reserve](../processes/pending-reserve.md) |
| the allocation rule, min_qty_diminta / min_qty_ditunggu, PENDING | [outbound-orders](../objects/outbound/outbound-orders.md), [order-ditolak](../objects/outbound/order-ditolak.md), [order-csv-intake](../processes/order-csv-intake.md), [pending-release](../processes/pending-release.md), [pending-reserve](../processes/pending-reserve.md), [seed-test-data](../processes/seed-test-data.md) |
| Order Ditolak (fields, alasan, screens) | [order-ditolak](../objects/outbound/order-ditolak.md), [order-csv-intake](../processes/order-csv-intake.md) (preview), [saran-purchase-order](../objects/inbound/saran-purchase-order.md) |
| checkout, load, agreement, delivery edit after close, faktur | [fulfillment](../processes/fulfillment.md), [work-order](../objects/outbound/work-order.md), [delivery-edit](../objects/outbound/delivery-edit.md), [stock-opname](../objects/stock/stock-opname.md) |
| konsinyasi (KonsinyasiLokasi, KonsinyasiStock, KO destination, KP) | [konsinyasi-lokasi](../objects/masters/konsinyasi-lokasi.md), [konsinyasi-penjualan](../processes/konsinyasi-penjualan.md), [konsinyasi-penjualan card](../objects/outbound/konsinyasi-penjualan.md), [lokasi-customer](../objects/masters/lokasi-customer.md), [fulfillment](../processes/fulfillment.md), [delivery-edit](../objects/outbound/delivery-edit.md), [seed-test-data](../processes/seed-test-data.md) |

## Gudang, Opname, platform

| Changing | Open |
|---|---|
| allowed moves, warehouse roles, Belum di rak | [pindah-barang](../processes/pindah-barang.md), [barang-pindah](../objects/stock/barang-pindah.md), [lokasi-stock](../objects/masters/lokasi-stock.md) |
| the Denah Gudang (outline, rak shapes, tying a rak to a lokasi, the versi check) | [denah-gudang](../objects/gudang/denah-gudang.md), [lokasi-stock](../objects/masters/lokasi-stock.md), [master-registration](../processes/master-registration.md) (tipe lock), [kunci](../objects/gudang/kunci.md), [seed-test-data](../processes/seed-test-data.md) |
| barcodes (sidebar Gudang → Barcode → Cetak Barcode, Barcode Ganda) | [cetak-barcode](../processes/cetak-barcode.md), [barcode-histori](../objects/gudang/barcode-histori.md), [kunci](../objects/gudang/kunci.md) |
| opname password or assignments | [tugas-opname](../processes/tugas-opname.md), [opname-akses](../objects/gudang/opname-akses.md) |
| employee names from HRD (`HRD_SYSTEM_KEY`, `core/karyawan.py`) | [hrd-session](../objects/platform/hrd-session.md), [tugas-opname](../objects/gudang/tugas-opname.md), [system-controls](../processes/system-controls.md) |
| who may sign in, the system admin, System Controls | [system-controls](../processes/system-controls.md), [akses-b2b](../objects/platform/akses-b2b.md), [saran-purchase-order](../objects/inbound/saran-purchase-order.md) (dismiss list), [hrd-session](../objects/platform/hrd-session.md) |
| sign-in, permissions, API key | [sign-in](../processes/sign-in.md), [hrd-session](../objects/platform/hrd-session.md), [api-key](../objects/platform/api-key.md) |
| any CSV import (preview / confirm) | [pending-master-file](../objects/platform/pending-master-file.md) and the flow's process card |

## Known drift to fix

- `/api/purchasing/putaway/` is leftover: no screen calls it ([barang-pindah](../objects/stock/barang-pindah.md)).

## What points in from outside

Not recorded yet. The owner deferred this on 2026-12-09 until deployment exists. Known so far: `docker/deploy.sh` reads `HRD_API_KEY` from the hrd-system repo (this repo points out, see [hrd-session](../objects/platform/hrd-session.md)). When CI, deploy hosts or other services start pointing at paths here, add each to the card it lands on.
