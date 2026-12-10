# Domain model (draft)

Structure of each model, and the links between them. Inbound creation and stock movement are in [pembelian-flow.md](pembelian-flow.md). Outbound creation and stock movement are in [penjualan-flow.md](penjualan-flow.md).

## Shared conventions


| Topic           | Rule                                                                                                                     |
| --------------- | ------------------------------------------------------------------------------------------------------------------------ |
| Money           | `DecimalField(max_digits=15, decimal_places=2)`, default 0. Covers DPP, PPN, harga, MSRP, and diskon amounts.            |
| Quantity        | Integer. Non-negative unless the field is a delta or a signed log.                                                       |
| Dates           | `tanggal` is a date on the business row. `dibuat` and `update_terakhir` live only on `ReferenceDocument`.                |
| Detail lines    | Unique on the header and `barang`. No `dokumen` of their own.                                                            |
| Partner ids     | Uppercase alphanumeric, fixed length, not auto-increment.                                                                |
| Barang id       | Exactly 7 digits, not auto-increment.                                                                                    |
| Delete behavior | Foreign keys to masters use `PROTECT`. Detail lines use `CASCADE` from their header. `ReferenceDocument` uses `PROTECT`. |


Every document header below has `dokumen`: a `OneToOneField` to `ReferenceDocument`, and that field is the primary key. The import flag on `Barang` is `is_import`.

## Links

```mermaid
flowchart LR
  PO[PurchaseOrder] --- PB[PenerimaanBarang]
  PO --- PE[PenerimaanBarangEdit]
  SO[SalesOrder] --- WO[WorkOrder]
  KO[KonsinyasiOrder] --- WO
  TO[TransferOrder] --- WO
  OO[OnlineOrder] --- WO
  SO --- DE[DeliveryEdit]
  KO --- DE
  TO --- DE
  OO --- DE
```



- `PenerimaanBarang.purchase_order` is one-to-one with `PurchaseOrder`.
- `PenerimaanBarangEdit.purchase_order` is a foreign key. Many edits can point at one purchase order.
- `WorkOrder.order` and `DeliveryEdit.order` are foreign keys to `ReferenceDocument`. A check constraint limits the referenced type to `SO`, `TO`, `KO`, or `OO`. Many of either can point at one order.
- `StockLog.reference_doc` is a foreign key to `ReferenceDocument`. It is required.
- `Stock` is unique on `(barang, lokasi)`.
- `LokasiStock.gudang` is set only when `tipe` is `RAK`, and that parent is a `LokasiStock` of tipe `GUDANG`.
- `StockReservasi.dokumen` and `BatalReservasi.dokumen` are one-to-one with `ReferenceDocument`. The types are `SR` and `BR`.
- `BatalReservasi.stock_reservasi` is a foreign key. Many cancels can point at one reservation.
- `ReservasiPacking.dokumen` is one-to-one with `ReferenceDocument`. The type is `RP`. `stock_reservasi` is a foreign key. Many packings can point at one reservation. The `StockLog` for the found qty points at it. A missing qty writes a `BatalReservasi`, then a `StockOpname` that removes it.
- `BarangPindah.dokumen` is one-to-one with `ReferenceDocument`. The type is `BP`. The `StockLog` for that move points at it.

## Reference document

`ReferenceDocument` is the identity of every document header.

### Id

23-character string. Visibility and cabang are the constants `A` and `80`.

```text
A 80 PO 25 12 07 0001234 00001
| |  |  |  |  |  |       |
| |  |  |  |  |  |       +-- serial, 5 digits
| |  |  |  |  |  +---------- user id of the creator, 7 digits
| |  |  |  |  +------------- day
| |  |  |  +---------------- month
| |  |  +------------------- year (yy)
| |  +---------------------- document type, 2 letters
| +------------------------- cabang, always 80
+--------------------------- visibility, always A
```

Pattern: `{A}{80}{doc_type:2}{yy}{mm}{dd}{user_id:07}{serial:05}`.

Example: `A80PO251207000123400001`.

### Fields


| Field             | Notes                                                                                |
| ----------------- | ------------------------------------------------------------------------------------ |
| `id`              | Primary key. Format above.                                                           |
| `document_type`   | The two-letter code. A check constraint requires it to equal characters 4–5 of `id`. |
| `user`            | User who created the document. Same user embedded in `id`.                           |
| `dibuat`          | Datetime the document was created.                                                   |
| `update_terakhir` | Datetime of the last change to the business row.                                     |


### Document types


| Code | Model                  |
| ---- | ---------------------- |
| `PO` | `PurchaseOrder`        |
| `PB` | `PenerimaanBarang`     |
| `PE` | `PenerimaanBarangEdit` |
| `SO` | `SalesOrder`           |
| `KO` | `KonsinyasiOrder`      |
| `KP` | `KonsinyasiPenjualan`  |
| `TO` | `TransferOrder`        |
| `OO` | `OnlineOrder`          |
| `WO` | `WorkOrder`            |
| `DE` | `DeliveryEdit`         |
| `SR` | `StockReservasi`       |
| `BR` | `BatalReservasi`       |
| `RP` | `ReservasiPacking`     |
| `BP` | `BarangPindah`         |


## Master data

### Barang


| Field                     | Notes                                                                                   |
| ------------------------- | --------------------------------------------------------------------------------------- |
| `id`                      | Primary key. `CharField`, exactly 7 digits. Not auto-increment.                         |
| `barcode`                 | Indexed, not unique. Blank allowed. Cetak Barcode never creates a duplicate ([gudang-flow.md](gudang-flow.md)). |
| `nama`                    |                                                                                         |
| `satuan`                  | Default `PCS`.                                                                          |
| `tanggal_didaftar`        | Date. Defaults to today.                                                                |
| `tanggal_pertama_datang`  | Date, null allowed.                                                                     |
| `tanggal_terakhir_datang` | Date, null allowed.                                                                     |
| `is_import`               | Boolean. Default false.                                                                 |
| `supplier_default`        | FK `Supplier`. Required. Not null. Set on the master form.                              |
| `supplier_terakhir`       | FK `Supplier`, null allowed. Written only when a penerimaan or a penerimaan edit posts. |
| `supplier_history`        | Many-to-many `Supplier` through `BarangSupplier`. Written only by that same posting.    |
| `hrg_beli_terakhir`       | Money.                                                                                  |
| `hrg_beli_rata_rata`      | Money.                                                                                  |
| `hrg_retail`              | Money.                                                                                  |
| `aktif`                   | Boolean. Default true.                                                                  |
| `keterangan`              | Text, blank allowed.                                                                    |


`BarangSupplier`:


| Field               | Notes               |
| ------------------- | ------------------- |
| `barang`            | FK `Barang`         |
| `supplier`          | FK `Supplier`       |
| `tanggal_pertama`   | Date, null allowed. |
| `tanggal_terakhir`  | Date, null allowed. |
| `hrg_beli_terakhir` | Money.              |
| `hrg_beli_rata_rata`| Money. Moving average of receipts from this supplier. |


Unique on `(barang, supplier)`.

### LokasiStock


| Field             | Notes                                                                                  |
| ----------------- | -------------------------------------------------------------------------------------- |
| `id`              | Primary key. Exactly 5 uppercase alphanumeric characters. Not auto-increment.          |
| `nama`            |                                                                                        |
| `tipe`            | `GUDANG` Gudang, `RAK` Rak, `TOKO` Toko, `KONSINYASI` Konsinyasi, `DELIVERY` Delivery. |
| `gudang`          | FK `LokasiStock`, null allowed.                                                        |
| `customer_lokasi` | FK `LokasiCustomer`, null allowed.                                                     |
| `aktif`           | Boolean. Default true.                                                                 |


When `tipe` is `RAK`, `gudang` is set and that lokasi's `tipe` is `GUDANG`. When `tipe` is not `RAK`, `gudang` is empty. A rak is a stock lokasi of one gudang. Quantity received and not put away sits on the gudang. Quantity on a shelf sits on the rak.

### Stock


| Field             | Notes               |
| ----------------- | ------------------- |
| `barang`          | FK `Barang`         |
| `lokasi`          | FK `LokasiStock`    |
| `qty`             | Integer, default 0. |
| `update_terakhir` | Date.               |
| `masuk_sejak`     | Datetime, null allowed. Set when qty goes from 0 to above 0, cleared at 0. See [gudang-flow.md](gudang-flow.md). |


Unique on `(barang, lokasi)`. The gudang's row is the quantity at that gudang. A rak's row is the quantity on that shelf. Toko, konsinyasi, delivery, and the holding bins are their own lokasi.

### StockReservasi

A claim of one work-order line on one stock row. The quantity stays on that row. The row is a reference document of type `SR`. A reserve post writes it. Master screens do not. `qty` is the qty taken at reserve and does not change. An open claim has `qty_sisa` above 0.


| Field               | Notes                                                   |
| ------------------- | ------------------------------------------------------- |
| `dokumen`           | Primary key. One-to-one `ReferenceDocument`. Type `SR`. |
| `work_order_detail` | FK `WorkOrderDetail`.                                   |
| `lokasi`            | FK `LokasiStock`. A gudang, or a rak of a gudang.       |
| `qty`               | Positive integer. The qty taken at reserve.             |


`barang` is not stored. It is `work_order_detail.barang`.

`qty_sisa` is `qty` minus the sum of `qty` on this claim's `BatalReservasi` rows minus the sum of `qty` on this claim's `ReservasiPacking` rows. It is computed, not stored.

The sum of `qty_sisa` on one stock row stays at or below `Stock.qty` for that barang and lokasi. Unique on `(work_order_detail, lokasi)`. The claim row is not deleted. Deleting the work-order line is refused while a claim points at it.

### BatalReservasi

A cancel of some quantity on one claim. The row is a reference document of type `BR`. It does not move stock.


| Field             | Notes                                                   |
| ----------------- | ------------------------------------------------------- |
| `dokumen`         | Primary key. One-to-one `ReferenceDocument`. Type `BR`. |
| `stock_reservasi` | FK `StockReservasi`.                                    |
| `qty`             | Positive integer.                                       |


`barang` is not stored. It is `stock_reservasi.barang`.

`qty` is at most that claim's `qty_sisa` at save time. The save does not change `StockReservasi.qty`. There is no `StockLog`.

### ReservasiPacking

A packing of some quantity of one claim. The row is a reference document of type `RP`. `qty` is the qty found. The found qty moves to the packing area. The missing qty is the claim's `qty_sisa` at save time minus `qty`. It is returned to inventory by a `BatalReservasi`, then removed by a `StockOpname`.


| Field             | Notes                                                    |
| ----------------- | -------------------------------------------------------- |
| `dokumen`         | Primary key. One-to-one `ReferenceDocument`. Type `RP`.  |
| `stock_reservasi` | FK `StockReservasi`.                                     |
| `lokasi`          | FK `LokasiStock`. The packing area the found qty enters. |
| `qty`             | Integer, zero or greater. The qty found.                 |


`barang` is not stored. It is `stock_reservasi.barang`.

`qty` is at most that claim's `qty_sisa` at save time. The save does not change `StockReservasi.qty`. The missing qty is that `qty_sisa` minus `qty`, computed, not stored.

`lokasi` is an active `DELIVERY` lokasi other than `DLV01` and `OUT01`. It is not the claim's lokasi.

When `qty` is above 0, one `StockLog`: `reference_doc` this `dokumen`, `dari` the claim's lokasi, `ke` `lokasi`, and this same `qty`. The log's `barang` is the claim's `barang`. A missing stock row is created when the change increases it.

When the missing qty is above 0, the same save writes one `BatalReservasi`. `stock_reservasi` is this claim. `qty` on that cancel is the missing qty. `StockReservasi.qty` stays. `Stock.qty` stays, so those units are back on the claim's lokasi with no claim. It does not decrease the work-order line's `qty_diminta`. There is no `StockLog` for that qty. The save then writes one `StockOpname` for the claim's barang and lokasi. `qty_komputer` is the stock qty after the found units have moved. `qty_fisik` on that opname is `qty_komputer` minus the missing qty. `user` is the user on this `RP`. The save sets that stock row's `qty` to the opname's `qty_fisik`. After this save, `qty_sisa` is 0.

### BarangPindah

One move of one barang from one stock row to another. The row is a reference document of type `BP`. `dari` is the initial stock row. `ke` is the final stock row. A putaway, and every move on Pindah barang ([gudang-flow.md](gudang-flow.md)), writes it so the `StockLog` for that move has a `reference_doc`.


| Field     | Notes                                                   |
| --------- | ------------------------------------------------------- |
| `dokumen` | Primary key. One-to-one `ReferenceDocument`. Type `BP`. |
| `barang`  | FK `Barang`                                             |
| `dari`    | FK `LokasiStock`. The row the quantity leaves.          |
| `ke`      | FK `LokasiStock`. The row the quantity enters.          |
| `qty`     | Positive integer.                                       |


`dari` and `ke` differ. The `StockLog` for this move uses the same `barang`, the same ends, and the same `qty`, and its `reference_doc` is this `dokumen`.

### StockOpname

Not a `ReferenceDocument`.


| Field          | Notes                                 |
| -------------- | ------------------------------------- |
| `barang`       | FK `Barang`                           |
| `lokasi`       | FK `LokasiStock`. The lokasi counted. |
| `tanggal`      | Date. Defaults to today.              |
| `qty_komputer` | Integer. Book quantity at count time. |
| `qty_fisik`    | Integer. Counted quantity.            |
| `user`         | FK user, null allowed.                |
| `keterangan`   | Text, blank allowed.                  |
| `tugas`        | FK `TugasOpname`, null allowed.       |


`selisih` is `qty_fisik - qty_komputer`, computed, not stored. The count is that lokasi. The opname written by a `ReservasiPacking` sets `Stock.qty` on that lokasi to its `qty_fisik`. A count entered on its own does not change `Stock.qty`.

### StockLog


| Field           | Notes                                                                                                       |
| --------------- | ----------------------------------------------------------------------------------------------------------- |
| `tanggal`       | Datetime. Indexed.                                                                                          |
| `barang`        | FK `Barang`                                                                                                 |
| `dari`          | FK `LokasiStock`                                                                                            |
| `ke`            | FK `LokasiStock`                                                                                            |
| `reference_doc` | FK `ReferenceDocument`. Required.                                                                           |
| `qty`           | Integer, never zero. Negative only when `reference_doc.document_type` is `PE` or `DE`. Otherwise `qty > 0`. |
| `user`          | FK user                                                                                                     |


`dari` and `ke` differ. Every log has a `reference_doc`. A putaway log's `reference_doc` is a `BarangPindah`: `dari` is that gudang and `ke` is the rak. The log's `barang`, ends, and `qty` match that `BarangPindah`.

Applying a log changes the stock row `(barang, dari)` by the opposite of `qty`, and the stock row `(barang, ke)` by `qty`. A missing row is created when the change increases it.

### Warehouse admin

`BarcodeHistori`, `TugasOpname`, `OpnameAkses`, and `Kunci` support the in-warehouse screens. None is a `ReferenceDocument`. Fields are in [gudang-flow.md](gudang-flow.md#models).

### Supplier

Subclass of abstract `Partner`.


| Field            | Notes                                                     |
| ---------------- | --------------------------------------------------------- |
| `id`             | Primary key. Exactly 4 uppercase alphanumeric characters. |
| `nama`           |                                                           |
| `npwp`           | 15 or 16 digits, blank allowed.                           |
| `alamat`         |                                                           |
| `kota`           | Blank allowed.                                            |
| `no_telp`        | Blank allowed.                                            |
| `email`          | Blank allowed.                                            |
| `tanggal_daftar` | Date. Defaults to today.                                  |
| `aktif`          | Boolean. Default true.                                    |
| `keterangan`     | Text, blank allowed.                                      |
| `termin_hari`    | Integer, default 0.                                       |


### SupplierPIC

Subclass of abstract `PIC`.


| Field      | Notes                  |
| ---------- | ---------------------- |
| `supplier` | FK `Supplier`          |
| `nama`     |                        |
| `jabatan`  | Blank allowed.         |
| `no_hp`    | Blank allowed.         |
| `email`    | Blank allowed.         |
| `aktif`    | Boolean. Default true. |


### Customer

Subclass of abstract `Partner`.


| Field            | Notes                                                     |
| ---------------- | --------------------------------------------------------- |
| `id`             | Primary key. Exactly 6 uppercase alphanumeric characters. |
| `nama`           |                                                           |
| `npwp`           | 15 or 16 digits, blank allowed.                           |
| `alamat`         | Company address. This is Alamat PT for `jenis_alamat`.    |
| `kota`           | Blank allowed.                                            |
| `no_telp`        | Blank allowed.                                            |
| `email`          | Blank allowed.                                            |
| `tanggal_daftar` | Date. Defaults to today.                                  |
| `aktif`          | Boolean. Default true.                                    |
| `keterangan`     | Text, blank allowed.                                      |
| `termin_hari`    | Integer, default 0.                                       |
| `limit_kredit`   | Money.                                                    |


### CustomerPIC

Same fields as `SupplierPIC`, with `customer` instead of `supplier`.

### LokasiCustomer

No business id. The database id is the key.


| Field          | Notes          |
| -------------- | -------------- |
| `customer`     | FK `Customer`  |
| `alamat_toko`  |                |
| `alamat_kirim` |                |
| `nama_pic`     |                |
| `jabatan_pic`  | Blank allowed. |
| `no_hp`        | Blank allowed. |
| `email`        | Blank allowed. |


`jenis_alamat` on an outbound order selects `alamat_kirim`, `alamat_toko`, or the parent customer's `alamat`.

### OnlineStore


| Field      | Notes                          |
| ---------- | ------------------------------ |
| `id`       | Primary key. Exactly 2 digits. |
| `name`     |                                |
| `platform` | `TIKTOK` or `SHOPEE`.          |


## Inbound documents

### PurchaseOrder (`PO`)


| Field      | Notes                              |
| ---------- | ---------------------------------- |
| `dokumen`  | PK, one-to-one `ReferenceDocument` |
| `supplier` | FK `Supplier`                      |
| `tanggal`  | Date. Defaults to today.           |
| `dpp`      | Money. Header total.               |
| `ppn`      | Money. Header total.               |
| `batal`    | Boolean. Default false.            |


`received` is a property, not a column. It is true when a `PenerimaanBarang` points at this order.

### PurchaseOrderDetail


| Field            | Notes              |
| ---------------- | ------------------ |
| `purchase_order` | FK `PurchaseOrder` |
| `barang`         | FK `Barang`        |
| `qty`            | Positive integer   |
| `dpp`            | Money              |
| `ppn`            | Money              |


Unique on `(purchase_order, barang)`.

### PenerimaanBarang (`PB`)


| Field            | Notes                              |
| ---------------- | ---------------------------------- |
| `dokumen`        | PK, one-to-one `ReferenceDocument` |
| `purchase_order` | One-to-one `PurchaseOrder`         |
| `dpp_final`      | Money                              |
| `ppn_final`      | Money                              |


No `tanggal` field. The document date is `dokumen.dibuat`. An accounting document for this receipt is outside this model.

### PenerimaanBarangDetail


| Field        | Notes                 |
| ------------ | --------------------- |
| `penerimaan` | FK `PenerimaanBarang` |
| `barang`     | FK `Barang`           |
| `qty`        | Positive integer      |
| `dpp`        | Money                 |
| `ppn`        | Money                 |


Unique on `(penerimaan, barang)`.

### PenerimaanBarangEdit (`PE`)


| Field            | Notes                                                   |
| ---------------- | ------------------------------------------------------- |
| `dokumen`        | PK, one-to-one `ReferenceDocument`                      |
| `purchase_order` | FK `PurchaseOrder`                                      |
| `tanggal_edit`   | Date. Defaults to today.                                |
| `keterangan`     | `SALAH_KIRIM` Salah Kirim, `BARANG_RUSAK` Barang Rusak. |


### PenerimaanBarangEditDetail


| Field         | Notes                                   |
| ------------- | --------------------------------------- |
| `edit`        | FK `PenerimaanBarangEdit`               |
| `barang`      | FK `Barang`                             |
| `qty_delta`   | Integer. Positive, zero, or negative.   |
| `dpp_terbaru` | Money. Replacement amount, not a delta. |
| `ppn_terbaru` | Money. Replacement amount, not a delta. |


Unique on `(edit, barang)`.

## Outbound documents

`SalesOrder`, `KonsinyasiOrder`, and `TransferOrder` share one header shape. `TransferOrder` is a to-customer document in that family. `OnlineOrder` uses `OnlineStore` instead of `LokasiCustomer`.

### Shared outbound header


| Field              | Notes                                                                         |
| ------------------ | ----------------------------------------------------------------------------- |
| `dokumen`          | PK, one-to-one `ReferenceDocument`                                            |
| `tanggal`          | Date                                                                          |
| `customer_lokasi`  | FK `LokasiCustomer`                                                           |
| `jenis_alamat`     | `ALAMAT_KIRIM` Alamat Kirim, `ALAMAT_TOKO` Alamat Toko, `ALAMAT_PT` Alamat PT |
| `min_qty_ditunggu` | Boolean. True means the order waits until each line's `min_qty` shows up.     |


### SalesOrder (`SO`) and SalesOrderDetail

Header: the shared outbound header.


| Field         | Notes           |
| ------------- | --------------- |
| `sales_order` | FK `SalesOrder` |
| `barang`      | FK `Barang`     |
| `qty`         | Integer         |
| `min_qty`     | Integer         |
| `msrp`        | Money           |
| `diskon`      | Percent.        |


Unique on `(sales_order, barang)`.

### KonsinyasiOrder (`KO`) and KonsinyasiOrderDetail

Header: the shared outbound header.


| Field              | Notes                |
| ------------------ | -------------------- |
| `konsinyasi_order` | FK `KonsinyasiOrder` |
| `barang`           | FK `Barang`          |
| `qty`              | Integer              |
| `min_qty`          | Integer              |


Unique on `(konsinyasi_order, barang)`.

### TransferOrder (`TO`) and TransferOrderDetail

Header: the shared outbound header.


| Field            | Notes              |
| ---------------- | ------------------ |
| `transfer_order` | FK `TransferOrder` |
| `barang`         | FK `Barang`        |
| `qty`            | Integer            |
| `min_qty`        | Integer            |


Unique on `(transfer_order, barang)`.

### OnlineOrder (`OO`) and OnlineOrderDetail


| Field          | Notes                              |
| -------------- | ---------------------------------- |
| `dokumen`      | PK, one-to-one `ReferenceDocument` |
| `tanggal`      | Date                               |
| `online_store` | FK `OnlineStore`                   |



| Field            | Notes            |
| ---------------- | ---------------- |
| `online_order`   | FK `OnlineOrder` |
| `barang`         | FK `Barang`      |
| `qty`            | Integer          |
| `hrg_jual`       | Money            |
| `diskon_nominal` | Money            |


Unique on `(online_order, barang)`.

### KonsinyasiPenjualan (`KP`) and KonsinyasiPenjualanDetail


| Field     | Notes                                                                        |
| --------- | ---------------------------------------------------------------------------- |
| `dokumen` | PK, one-to-one `ReferenceDocument`                                           |
| `periode` | Date. Always the first day of a month. That date stands for the whole month. |
| `lokasi`  | FK `LokasiStock`                                                             |



| Field                  | Notes                    |
| ---------------------- | ------------------------ |
| `konsinyasi_penjualan` | FK `KonsinyasiPenjualan` |
| `barang`               | FK `Barang`              |
| `qty`                  | Integer                  |
| `hrg_jual`             | Money                    |
| `diskon_persentase`    | Percent                  |


Unique on `(konsinyasi_penjualan, barang)`.

## Fulfillment models

`WorkOrder` and `DeliveryEdit` use the same `order` link: one `ReferenceDocument` of type `SO`, `TO`, `KO`, or `OO`.

### WorkOrder (`WO`)


| Field     | Notes                                                   |
| --------- | ------------------------------------------------------- |
| `dokumen` | PK, one-to-one `ReferenceDocument`                      |
| `order`   | FK `ReferenceDocument`. Type `SO`, `TO`, `KO`, or `OO`. |
| `tanggal` | Date                                                    |


### WorkOrderDetail


| Field         | Notes          |
| ------------- | -------------- |
| `work_order`  | FK `WorkOrder` |
| `barang`      | FK `Barang`    |
| `qty_diminta` | Integer        |
| `qty_ketemu`  | Integer        |


Unique on `(work_order, barang)`.

### DeliveryEdit (`DE`)


| Field     | Notes                                                                          |
| --------- | ------------------------------------------------------------------------------ |
| `dokumen` | PK, one-to-one `ReferenceDocument`                                             |
| `order`   | FK `ReferenceDocument`. Type `SO`, `TO`, `KO`, or `OO`.                        |
| `tanggal` | Date                                                                           |
| `alasan`  | `SALAH_KIRIM` Salah Kirim, `BARANG_RUSAK` Barang Rusak. Applies to every line. |


### DeliveryEditDetail


| Field           | Notes                     |
| --------------- | ------------------------- |
| `delivery_edit` | FK `DeliveryEdit`         |
| `barang`        | FK `Barang`               |
| `qty_asli`      | Integer, zero or greater. |
| `qty_selisih`   | Signed integer.           |


`qty_final` is not stored. It is `qty_asli + qty_selisih`. Unique on `(delivery_edit, barang)`.
