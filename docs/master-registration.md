# Master registration (draft)

How admin-frontend creates master data. Fields and links are in [domain-model.md](domain-model.md). Inbound documents are in [pembelian-flow.md](pembelian-flow.md). Outbound documents are in [penjualan-flow.md](penjualan-flow.md). Shared rules are in [document-flow.md](document-flow.md).

Any signed-in admin-frontend user who has changed the default password may register every master below. Login is the only gate. Users themselves come from HRD, and registration does not record which user created a row.

This file is the behavior they will follow.

## What is created


| Model            | Business id                   | Where it is entered                                 |
| ---------------- | ----------------------------- | --------------------------------------------------- |
| `Supplier`       | 4 uppercase letters or digits | Supplier                                            |
| `SupplierPIC`    | Database id                   | Supplier form, supplier detail, or a PIC file       |
| `Customer`       | 6 uppercase letters or digits | Customer                                            |
| `CustomerPIC`    | Database id                   | Customer form, customer detail, or a PIC file       |
| `LokasiCustomer` | Database id                   | Customer form, customer detail, or a lokasi file    |
| `Barang`         | 7 digits                      | Barang                                              |
| `LokasiStock`    | 5 uppercase letters or digits | Stock lokasi                                        |
| `OnlineStore`    | 2 digits                      | Online store                                        |


The operator supplies every business id. Nothing in this flow allocates one.

Registration inserts masters only. It does not insert `Stock`, `StockLog`, `StockOpname`, `StockReservasi`, `BatalReservasi`, `ReservasiPacking`, `BarangPindah`, or any document. A `StockReservasi`, `BatalReservasi`, `ReservasiPacking`, or `BarangPindah` file is rejected. A new barang has no quantity until a document moves stock.

`Customer.alamat` is Alamat PT. `LokasiCustomer.alamat_toko` and `LokasiCustomer.alamat_kirim` are the store and ship-to addresses. An outbound order picks among those three later; registration only stores them.

## Three ways

Every master uses the same three ways. Child rows (`SupplierPIC`, `CustomerPIC`, `LokasiCustomer`) use them too. `supplier_terakhir`, `supplier_history`, `StockReservasi`, `BatalReservasi`, `ReservasiPacking`, and `BarangPindah` are not registered here.

The checks below are the same for all three. A save or a file with any error writes nothing.

### One record

Each list has Create. Customer and Supplier open a form for the parent and any number of starting child rows. Barang, a stock lokasi, and Online store are a single form. Empty child blocks are dropped. Save inserts the parent and the remaining children in one transaction.

The list has Copy on an existing row. Copy opens that form with the id cleared. Barang copy also clears `barcode`. Every other field on the form is filled from the source. Children are not copied.

After the row exists, its detail page edits it and adds further children, one block or several rows at a time.

### Several rows

Each list has Add many. That is a grid of the same columns as the CSV for that model, without child columns. It is for a short list typed or pasted on screen, up to 100 data rows. A fully blank row is dropped. A larger batch uses CSV.

On a parent detail, Add many inserts children for that parent only. The parent column is fixed and is not on the grid.

Save inserts every remaining row in one transaction.

### CSV

Each list has a template download and an upload for that model. Customer also uploads `CustomerPIC` and `LokasiCustomer`. Supplier also uploads `SupplierPIC`.

One file is one model. A file of customers does not contain their PICs or lokasi. Those follow in their own files, after the parents exist.

1. Download the template. The first row is the header. There is no sample data row.
2. Fill it and upload.
3. The server stores the file, checks it, and shows a preview: the number of data rows, the first 100 parsed rows, and every error.
4. Confirm is available when there is at least one data row and there is no error.
5. Confirm checks the stored file again and inserts every data row in one transaction. Cancel discards the stored file. A successful confirm discards it too.

The preview does not reserve ids. If another save takes an id between preview and confirm, confirm writes nothing and shows the new errors.

A header with no data rows is not an error. Confirm stays unavailable because there is nothing to insert.

At most 50,000 data rows per file. A larger catalog is split into files with the same columns.

## Files

UTF-8. A leading BOM is ignored. Line endings may be CR, LF, or CRLF. The separator is a comma. Quoting follows RFC 4180.

The header names are the column names in this document. Names are case-sensitive. Columns that are present follow the table order. A required column that is missing, an unknown column, a repeated column, or a reordered column rejects the file before row checks. Optional columns may be left out of the header; every row then treats them as blank.

The uploaded error file may include a final column `kesalahan`. That column is ignored on the way in. Any other extra column rejects the file.

A header that contains `;` and no comma is rejected as the wrong separator.

Blank lines are skipped. A row whose cells are all blank is skipped. Any other row is a data row.

From Excel, save as CSV UTF-8. Keep `Barang.id`, `OnlineStore.id`, and `npwp` as text so leading zeros and long digit strings are not rewritten. Keep dates as text `YYYY-MM-DD`.

When the file has row errors, the operator can download every data row plus a `kesalahan` column. Rows that passed have that cell blank. Several errors in one row are joined in that cell. Fix the file, leave or delete `kesalahan`, and upload again.

## Values

Text is trimmed. A cell that is only spaces is blank. The word `null` is text, not a blank.


| Kind                       | Rule                                                                                                                                                     |
| -------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Uppercase id               | Trim, uppercase, then the length and character rule. `ab12` and `AB12` are the same id.                                                                  |
| Digit id                   | Trim, then digits of the exact length. Short values are not padded.                                                                                      |
| Date                       | `YYYY-MM-DD`, or blank where the column allows it.                                                                                                       |
| Money                      | A number from 0 up to 13 digits before the decimal point and at most 2 digits after it. The decimal mark is `.`. No thousands separator. Blank stores 0. |
| `termin_hari`              | Whole number from 0 through 32767. Blank stores 0.                                                                                                       |
| Boolean                    | `1` for true or `0` for false. Blank stores the default in the column table.                                                                             |
| `npwp`                     | Spaces, `.`, and `-` are removed. What remains is empty or 15 or 16 digits.                                                                              |
| Email                      | Blank, or a valid email address.                                                                                                                         |
| Choice                     | The token in the column table, exact case.                                                                                                               |
| Phone and other short text | Trimmed, within the field length. No further format check.                                                                                               |


`tanggal_daftar` and `tanggal_didaftar` use the server's local date when blank.

Business ids must be unique in the file and unused in the database. A non-blank `barcode` must be unique in the file and unused in the database.

A child file refers to parents that are already stored. It does not create those parents.

`SupplierPIC` and `CustomerPIC` are rejected when the same parent, `nama`, and `no_hp` already appear in the file or on a stored PIC. Blank `no_hp` takes part in that match. `LokasiCustomer` is rejected on the same basis for `customer`, `alamat_toko`, `alamat_kirim`, and `nama_pic`. These matches are registration checks. The PIC and lokasi matches are not database constraints, so two saves that pass the check at the same time can both insert.

Id and NPWP failures keep the messages from `numeric_id`, `alnum_id`, and `npwp_validator`.

## Dependencies


| Row                                   | Requires                                                                           |
| ------------------------------------- | ---------------------------------------------------------------------------------- |
| `Supplier`, `Customer`, `OnlineStore` | Nothing                                                                            |
| `Barang`                              | `Supplier` for `supplier_default`                                                  |
| `LokasiStock`                         | `LokasiCustomer` when `customer_lokasi` is filled. A `GUDANG` when `tipe` is `RAK` |
| `SupplierPIC`                         | `Supplier`                                                                         |
| `CustomerPIC`, `LokasiCustomer`       | `Customer`                                                                         |


A company load respects that table. `OnlineStore` can be loaded at any point. Customer and Supplier do not depend on each other.

`LokasiStock.customer_lokasi` is the database id of a `LokasiCustomer`, because that model has no business id. The customer detail shows the id. The customer-lokasi list can be downloaded with that id plus the create columns, so a stock-lokasi file can refer to it. That download is not a create template. Uploading it as `LokasiCustomer` would insert more rows.

## Supplier

Required header: `id`, `nama`.


| Column           | Blank means    | Check                        |
| ---------------- | -------------- | ---------------------------- |
| `id`             | Reject the row | Exactly 4 of `A–Z` and `0–9` |
| `nama`           | Reject the row | At most 200 characters       |
| `npwp`           | Empty          | NPWP rule                    |
| `alamat`         | Empty          |                              |
| `kota`           | Empty          | At most 100 characters       |
| `no_telp`        | Empty          | At most 30 characters        |
| `email`          | Empty          | Email rule                   |
| `tanggal_daftar` | Today          | Date                         |
| `aktif`          | `1`            | Boolean                      |
| `keterangan`     | Empty          |                              |
| `termin_hari`    | 0              | Integer rule                 |


```csv
id,nama,npwp,alamat,kota,no_telp,email,tanggal_daftar,aktif,keterangan,termin_hari
SUP1,PT Sumber Makmur,01.234.567.8-901.000,"Jl. Industri 1, Bekasi",Bekasi,0215550100,beli@sumber.example,2026-01-15,1,,30
```

The NPWP above is stored as `012345678901000`.

### SupplierPIC

Required header: `supplier`, `nama`.


| Column     | Blank means    | Check                   |
| ---------- | -------------- | ----------------------- |
| `supplier` | Reject the row | An existing supplier id |
| `nama`     | Reject the row | At most 150 characters  |
| `jabatan`  | Empty          | At most 100 characters  |
| `no_hp`    | Empty          | At most 30 characters   |
| `email`    | Empty          | Email rule              |
| `aktif`    | `1`            | Boolean                 |




## Customer

Required header: `id`, `nama`.


| Column           | Blank means    | Check                        |
| ---------------- | -------------- | ---------------------------- |
| `id`             | Reject the row | Exactly 6 of `A–Z` and `0–9` |
| `nama`           | Reject the row | At most 200 characters       |
| `npwp`           | Empty          | NPWP rule                    |
| `alamat`         | Empty          | Alamat PT                    |
| `kota`           | Empty          | At most 100 characters       |
| `no_telp`        | Empty          | At most 30 characters        |
| `email`          | Empty          | Email rule                   |
| `tanggal_daftar` | Today          | Date                         |
| `aktif`          | `1`            | Boolean                      |
| `keterangan`     | Empty          |                              |
| `termin_hari`    | 0              | Integer rule                 |
| `limit_kredit`   | 0              | Money                        |




### CustomerPIC

Same columns as `SupplierPIC`, with `customer` instead of `supplier`.

### LokasiCustomer

Required header: `customer`, `alamat_toko`, `alamat_kirim`, `nama_pic`.


| Column         | Blank means    | Check                   |
| -------------- | -------------- | ----------------------- |
| `customer`     | Reject the row | An existing customer id |
| `alamat_toko`  | Reject the row |                         |
| `alamat_kirim` | Reject the row |                         |
| `nama_pic`     | Reject the row | At most 150 characters  |
| `jabatan_pic`  | Empty          | At most 100 characters  |
| `no_hp`        | Empty          | At most 30 characters   |
| `email`        | Empty          | Email rule              |




## Barang

Required header: `id`, `nama`, `supplier_default`.

`supplier_default` is required on every barang. A blank cell rejects the row. The edit form can change it to another supplier and cannot clear it.

`supplier_terakhir` and `supplier_history` are not on the form, the grid, or the CSV. A column by either name, or a `BarangSupplier` file, is rejected. A new barang stores `supplier_terakhir` empty and has no supplier history. Copy leaves both behind. The barang detail may show them and does not accept edits. A penerimaan or a penerimaan edit is what writes them, as described in [pembelian-flow.md](pembelian-flow.md).

`tanggal_pertama_datang`, `tanggal_terakhir_datang`, `hrg_beli_terakhir`, and `hrg_beli_rata_rata` may be set here as the opening values. A later penerimaan updates them as described in [pembelian-flow.md](pembelian-flow.md).

When both arrival dates are filled, `tanggal_terakhir_datang` is on or after `tanggal_pertama_datang`. Either date may be blank on its own.


| Column                    | Blank means           | Check                                    |
| ------------------------- | --------------------- | ---------------------------------------- |
| `id`                      | Reject the row        | Exactly 7 digits                         |
| `barcode`                 | Empty, stored as null | At most 50 characters. Unique            |
| `nama`                    | Reject the row        | At most 200 characters                   |
| `satuan`                  | `PCS`                 | At most 10 characters. Stored as entered |
| `tanggal_didaftar`        | Today                 | Date                                     |
| `tanggal_pertama_datang`  | Empty                 | Date                                     |
| `tanggal_terakhir_datang` | Empty                 | Date                                     |
| `is_import`               | `0`                   | Boolean                                  |
| `supplier_default`        | Reject the row        | An existing supplier id. Not null        |
| `hrg_beli_terakhir`       | 0                     | Money                                    |
| `hrg_beli_rata_rata`      | 0                     | Money                                    |
| `hrg_retail`              | 0                     | Money                                    |
| `aktif`                   | `1`                   | Boolean                                  |
| `keterangan`              | Empty                 |                                          |


```csv
id,barcode,nama,satuan,tanggal_didaftar,tanggal_pertama_datang,tanggal_terakhir_datang,is_import,supplier_default,hrg_beli_terakhir,hrg_beli_rata_rata,hrg_retail,aktif,keterangan
0001234,8990001000123,Kertas A4 70gsm,PCS,2026-01-15,,,0,SUP1,45000.00,44500.00,52000.00,1,
```

## Stock lokasi

Required header: `id`, `nama`.


| Column            | Blank means    | Check                                                                                                                            |
| ----------------- | -------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `id`              | Reject the row | Exactly 5 of `A–Z` and `0–9`                                                                                                     |
| `nama`            | Reject the row | At most 100 characters                                                                                                           |
| `tipe`            | `GUDANG`       | `GUDANG`, `RAK`, `TOKO`, `KONSINYASI`, or `DELIVERY`                                                                             |
| `gudang`          | Empty          | An existing `LokasiStock` whose `tipe` is `GUDANG`. Required when `tipe` is `RAK`. Reject a filled cell when `tipe` is not `RAK` |
| `customer_lokasi` | Empty          | Database id of an existing `LokasiCustomer`                                                                                      |
| `aktif`           | `1`            | Boolean                                                                                                                          |


`customer_lokasi` is optional for every `tipe`, including `KONSINYASI`. A rak is registered here, with `tipe` `RAK` and `gudang` set to that gudang. The gudang is stored before the rak.

## Online store

Required header: `id`, `name`, `platform`.


| Column     | Blank means    | Check                  |
| ---------- | -------------- | ---------------------- |
| `id`       | Reject the row | Exactly 2 digits       |
| `name`     | Reject the row | At most 200 characters |
| `platform` | Reject the row | `TIKTOK` or `SHOPEE`   |


The field is `name`, as on the model.

## After the row exists

The single form edits every registered field except the id. The id stays as registered. `gudang` stays as registered. A later edit of `tipe` is rejected when the stored `gudang` would break the rule for that tipe. `supplier_terakhir` and `supplier_history` stay off that form. Copy is how a similar new id is started.

CSV and Add many insert new rows. If any id in the file is already stored, the file is rejected and no row from it is inserted.

`aktif` is changed on the single form. `0` retires `Supplier`, `Customer`, `Barang`, `LokasiStock`, and PIC rows. `LokasiCustomer` and `OnlineStore` have no `aktif`. This flow does not delete masters. Foreign keys to them use `PROTECT`. An inactive rak is outside computer stock, as described in [penjualan-flow.md](penjualan-flow.md).

Which later screens hide an inactive master is outside this file.

## Uncertainties

- Whether the PIC match on parent, `nama`, and `no_hp`, and the lokasi match on `customer`, `alamat_toko`, `alamat_kirim`, and `nama_pic`, should become database constraints.



## Discrepancies with the current code

This draft describes the registration that is not built yet.

- admin-frontend has login, change password, and home. It has no master screens.
- The API has health and auth only.
- `Barang` in `inventory/models.py` has no `supplier_default`. `supplier_terakhir` is null allowed.
- `StockLokasi.id` in `inventory/models.py` is 3 characters. This draft's `LokasiStock` uses 5, as in [domain-model.md](domain-model.md). The code model has no `customer_lokasi` and no `gudang`.
- Migration `0001` still allows tipe `VIRTUAL`, and `0002_seed_virtual_lokasi` inserts `SUP`, `CUS`, and `ADJ`. Registration accepts `GUDANG`, `RAK`, `TOKO`, `KONSINYASI`, and `DELIVERY`. The current `StockLokasi.Tipe` choices are Gudang, Toko, Konsinyasi, and Delivery.

