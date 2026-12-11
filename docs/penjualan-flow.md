# Penjualan flow (draft)

How an outbound order is entered, reserved, picked, delivered, and handed to accounting. Field shapes and links are in [domain-model.md](domain-model.md).

Customer, customer lokasi, barang, stock lokasi, and online store already exist. Registering them is [master-registration.md](master-registration.md). Document ids, and the rule that a `StockLog` quantity is never zero and is negative only on `PE` or `DE`, are in [document-flow.md](document-flow.md). A claim is an `SR`. A cancel of a claim is a `BR`.

This is the behavior in admin-frontend. Any signed-in admin who has changed the default password may run every step. Login is the only gate. The admin who posts a step is the user on every `ReferenceDocument` that step creates, and the user on every `StockLog` that step writes.

A post that fails a check writes nothing. Creating an order allocates a `ReferenceDocument`. The id is `A80`, the two-letter type, `yymmdd`, the creator's 7-digit user id, and a 5-digit serial.

`ReferenceDocument.dibuat` is set when that row is created. `update_terakhir` starts equal to `dibuat` and moves when that document's header or its lines are saved. A later stock log leaves it unchanged.

## Path

```mermaid
flowchart TD
  order[Customer order] --> check[Check computer stock]
  check -->|enough| reserve[Claim qty on the stock row]
  check -->|short| floor[Compare with min qty]
  floor -->|enough for min qty| reserve
  floor -->|flag off| remove[Remove the line]
  floor -->|flag on| wait[Purchase order and wait]
  wait -->|gudang stock covers min qty| reserve
  reserve --> wo[Work order]
  wo -->|optional| cancel[Cancel a claim]
  cancel -->|qty remains| wo
  cancel -->|nothing left| closed[Closed]
  wo --> pick[Checkout]
  pick --> sj[Surat jalan]
  sj --> truck[Reserve moves to delivery]
  truck --> agree[Customer agrees the qty]
  agree --> faktur[Faktur jual]
  agree --> de[Delivery edit]
  de --> faktur
```



`SalesOrder`, `KonsinyasiOrder`, and `TransferOrder` are the customer orders on this path. `OnlineOrder` joins at the stock check, without `min_qty`. `KonsinyasiPenjualan` is separate: it records a month of sales from stock that is already at a konsinyasi lokasi.

Surat jalan is a print of the work order. Faktur jual is a file this confirm gives the accounting team. Neither is a model. Accounting for the sale is outside this system, as a receipt's accounting document is outside the inbound model.

The diagram's side notes land as follows.


| Note on the diagram                                        | Rule in this draft                                                                                                                  |
| ---------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| Reserved stock needs a `LokasiStock`                       | An `SR` on that stock row. The qty stays on the row. A `BR` can release some of it before checkout.                                 |
| Short of the request, and the stock still covers `min_qty` | The line ships at a promised qty between `min_qty` and the stock on hand                                                            |
| `min_qty_ditunggu` is false                                | Remove a line that is below `min_qty`                                                                                               |
| `min_qty_ditunggu` is true                                 | Leave the line, create a purchase order when that is possible, and reserve the order when gudang stock later covers every `min_qty` |
| Blocked resupply goes on a report                          | The blocked list                                                                                                                    |
| Picker takes what is there and stops                       | Checkout stores `qty` on a `ReservasiPacking` and `qty_ketemu` on the line                                                          |
| The missing qty is barang lost                             | A `BR` returns it to the shelf, then a `StockOpname` removes it                                                                     |
| Penalty notes                                              | Shown on the screen. No penalty row is stored                                                                                       |
| Ready to send, then surat jalan                            | Checkout makes the work order ready. Print, then a separate load post                                                               |
| Reserved stock moves to delivery, and the goods are packed | The load post                                                                                                                       |
| The customer agrees a qty                                  | The agreement post                                                                                                                  |
| Mismatch                                                   | A `DeliveryEdit`, then the same agreement post                                                                                      |
| Handoff to accounting                                      | The faktur file downloaded from that post                                                                                           |




## What is entered, and what a post writes


| Step            | Admin enters                                                            | How                                             | Post writes                                                                                                                                      |
| --------------- | ----------------------------------------------------------------------- | ----------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| Holding lokasi  | The three ids in [Lokasi](#lokasi)                                      | Stock-lokasi registration                       | `LokasiStock` only                                                                                                                               |
| Customer order  | Header and lines                                                        | Form, or a CSV of many orders                   | `ReferenceDocument`, `SalesOrder` or `KonsinyasiOrder` or `TransferOrder`, and details                                                           |
| Online order    | Header and lines                                                        | Form, or CSV                                    | `ReferenceDocument`, `OnlineOrder`, and details                                                                                                  |
| Stock check     | The plan, including a promised qty where the line can ship              | Review on the order, then post                  | Line edits, `PurchaseOrder` when resupply is still uncovered, and when every remaining line can ship: `WorkOrder`, its details, and one `SR` per claim |
| Cancel a claim  | `qty` on open claims                                                    | Grid on the work order                          | One `BR` per claim reduced. The claim's `qty` stays. `qty_sisa` and `qty_diminta` decrease                                                       |
| Checkout        | `qty` on each open claim, and one packing lokasi                        | Grid on the work order, or a CSV into that grid | One `RP` per claim, `qty_ketemu` as the sum of `qty`, the packing log, and a `BR` plus a `StockOpname` when the count is short                   |
| Surat jalan     | Print                                                                   | Print view                                      | Nothing                                                                                                                                          |
| Load            | Confirm the qty on the print                                            | One post                                        | Reserve-to-delivery logs                                                                                                                         |
| Agreement       | Qty the customer kept, and one alasan when a qty differs from the print | Grid on the work order                          | `DeliveryEdit` and its details when a qty differs; return, extra, and exit logs; the faktur file                                                 |
| Konsinyasi sale | Month, lokasi, lines                                                    | Form, or CSV                                    | `ReferenceDocument`, `KonsinyasiPenjualan`, details, exit logs, and a download for accounting                                                    |


Stock check, cancel, checkout, load, agreement, and konsinyasi sale each show the rows they will write. The post runs the checks again and writes them in one transaction. When the stock no longer supports the plan, the post writes nothing and shows the new quantities.

## Lokasi

Computer stock of a barang is the sum of `Stock.qty` on rows a reserve can take, minus the open `qty_sisa` on those rows. An open claim is an `SR` with `qty_sisa` above 0. A reserve can take an active gudang other than `HIL01`, and each active rak whose `gudang` is that gudang. The gudang's own stock row is included. A missing row counts as 0. An inactive rak is outside the sum. An inactive gudang is outside the sum, and so is each rak of that gudang. `TOKO`, `KONSINYASI`, `DELIVERY`, and `HIL01` are outside the sum.


| Id      | Tipe       | Role                                                                                    |
| ------- | ---------- | --------------------------------------------------------------------------------------- |
| `HIL01` | `GUDANG`   | Holding bin. A short pack does not move qty here                                        |
| `DLV01` | `DELIVERY` | Quantity on the truck                                                                   |
| `OUT01` | `DELIVERY` | Quantity the customer kept on a sale, a transfer, an online order, or a konsinyasi sale |
| `RSK01` | `GUDANG`   | Damaged stock waiting for a decision. Outside computer stock. See [gudang-flow.md](gudang-flow.md) |


A promise is an `SR` on the lokasi the goods are already on. `barang` on that claim is the work-order line's `barang` and is not stored on the claim. A lokasi the warehouse can sell from is an active gudang other than `HIL01`, such as `GDG01`, and each active rak whose `gudang` is that gudang. `HIL01`, `DLV01`, and `OUT01` are registered as stock lokasi before the first post. A post that needs one of them writes nothing when that row is missing, inactive, or the wrong `tipe`.

A konsinyasi order also needs exactly one active `LokasiStock` with `tipe` `KONSINYASI` and `customer_lokasi` equal to the order's `customer_lokasi`. That row is where that customer's stock is kept. The order save and the agreement post both require it.

```csv
id,nama,tipe,gudang,customer_lokasi,aktif
HIL01,Barang hilang,GUDANG,,,1
DLV01,Dalam pengiriman,DELIVERY,,,1
OUT01,Sudah diserahkan,DELIVERY,,,1
```



## Where an order stands

State is derived. Nothing on the header stores it.


| State         | When                                                                                                      |
| ------------- | --------------------------------------------------------------------------------------------------------- |
| Entered       | No work order, and the order is not waiting                                                               |
| Waiting       | No work order, `min_qty_ditunggu` is set, and some line has computer stock below `min_qty`                |
| Blocked       | Waiting, and a short line has no open purchase line, and the barang or its `supplier_default` is inactive |
| Picking       | A work order exists, some `qty_diminta` is above 0, and checkout has not been posted                      |
| Ready to send | Checked out, at least one `qty_ketemu` is positive, and the work order is not loaded                      |
| In delivery   | Loaded, and the load has not been handed off                                                              |
| Closed        | Handed off, checked out with every `qty_ketemu` at 0, or every `qty_diminta` brought to 0 by a cancel     |


A line is checked out when `qty_ketemu` plus the missing qty on its packings equals `qty_diminta`. The missing qty is the `qty` on the `BatalReservasi` that packing save wrote. A cancel posted before checkout is not part of that sum. Before checkout there are no such rows and `qty_ketemu` is 0, so a positive `qty_diminta` is not checked out.

Loaded means each line with a positive `qty_ketemu` has logs to `DLV01` on that work order for that quantity.

Handed off means the work order is loaded and, for each of those lines, the returns and the exits off `DLV01` add up to `qty_ketemu`.

An open purchase line is a `PurchaseOrderDetail` for that barang whose `PurchaseOrder.batal` is false and whose `PurchaseOrder.received` is false.

The order list shows each line's computer stock beside the ordered qty. Waiting and blocked orders are the report from the diagram.

## Values

Filled cells follow the master-registration shapes. A date is `YYYY-MM-DD`. A money cell is a number from 0 up to 13 digits before `.` and at most 2 digits after it, with no thousands separator. A percent is from 0 through 100 with at most 2 decimal places. A boolean is `1` or `0`. Text is trimmed. `1` and `0` are the only boolean tokens.

`msrp` and `hrg_jual`, when blank, store `Barang.hrg_retail` as it is at that save. Later changes to `hrg_retail` leave the order alone. The preview shows the price that will be stored.

`nilai` on a download is rounded half up to two decimal places. It is not stored.

## Files

A CSV uses the master-registration file rules: UTF-8, a comma, header names in the order listed here, a stored file, a preview of the row count and the first 100 rows and every error, and a confirm that checks the stored file again. The row limit is the same. Confirm is available when there is at least one data row and there is no error. Success discards the stored file. A failure writes nothing, keeps the file, and shows the new errors.

One customer-order file is one of `SO`, `KO`, or `TO`. Price columns on a `KO` or `TO` file are unknown columns and reject the file. One online file is `OO`. One konsinyasi-sale file is `KP`.

`grup` is only a grouping key. It is not stored. Rows with the same `grup` are one order. Header cells in a `grup` match. A `KP` file groups by `periode` and `lokasi` instead of `grup`.

The form for one order has the header fields and a line grid of up to 100 rows. A blank line is dropped. A line CSV on that form uses the line columns, fills the grid, and writes nothing until Save. Checkout and agreement CSVs fill those grids the same way. Their posts are the buttons on the work order.

Duplicate `barang` in one order, one work order, one delivery edit, or one konsinyasi sale rejects the save.

## Customer order

`SalesOrder`, `KonsinyasiOrder`, and `TransferOrder` share the header in [domain-model.md](domain-model.md): `tanggal`, `customer_lokasi`, `jenis_alamat`, `min_qty_ditunggu`.

The form picks a customer, then one of that customer's lokasi. The CSV carries the lokasi's database id. The customer-lokasi download lists that id.

`jenis_alamat` chooses the address printed on the surat jalan.


| Token          | Address                       |
| -------------- | ----------------------------- |
| `ALAMAT_KIRIM` | `LokasiCustomer.alamat_kirim` |
| `ALAMAT_TOKO`  | `LokasiCustomer.alamat_toko`  |
| `ALAMAT_PT`    | `Customer.alamat`             |


The print also shows `nama_pic` and `no_hp` from the lokasi.

Save inserts the reference document, the header, and the details. It does not read stock and does not create a work order.

Required header: `grup`, `tanggal`, `customer_lokasi`, `jenis_alamat`, `barang`, `qty`.


| Column             | Blank means    | Check                                         |
| ------------------ | -------------- | --------------------------------------------- |
| `grup`             | Reject the row | At most 50 characters                         |
| `tanggal`          | Today          | Date                                          |
| `customer_lokasi`  | Reject the row | A `LokasiCustomer` whose customer is aktif    |
| `jenis_alamat`     | Reject the row | `ALAMAT_KIRIM`, `ALAMAT_TOKO`, or `ALAMAT_PT` |
| `min_qty_ditunggu` | `0`            | Boolean                                       |
| `barang`           | Reject the row | An aktif barang, 7 digits                     |
| `qty`              | Reject the row | Integer, 1 or more                            |
| `min_qty`          | `0`            | Integer, 0 through `qty`                      |
| `msrp`             | `hrg_retail`   | Money. `SalesOrder` only                      |
| `diskon`           | `0`            | Percent. `SalesOrder` only                    |


A konsinyasi order is rejected when that lokasi does not have exactly one active konsinyasi stock lokasi.

```csv
grup,tanggal,customer_lokasi,jenis_alamat,min_qty_ditunggu,barang,qty,min_qty,msrp,diskon
1,2026-12-08,15,ALAMAT_KIRIM,0,0001234,10,4,52000.00,5
1,2026-12-08,15,ALAMAT_KIRIM,0,0001235,2,2,10000.00,0
```

`15` stands in for the lokasi's database id. A transfer-order file, and a konsinyasi-order file, stop after `min_qty`.

While the order has no work order, the detail page edits the header and the lines under the same checks. Save replaces the lines in one transaction. The id stays.

Delete is available in that same window. Delete removes the details, the header, and the reference document. A purchase order already created for a shortage stays.

After a work order exists, the lines, `tanggal`, and `min_qty_ditunggu` are frozen. `jenis_alamat` stays editable until the load post. The print reads the address fields as they are at print time.

## Online order

The header is `tanggal` and `online_store`. Lines are `barang`, `qty`, `hrg_jual`, and `diskon_nominal`. `diskon_nominal` is the discount for the whole line, once, in money.

Required header: `grup`, `tanggal`, `online_store`, `barang`, `qty`.


| Column           | Blank means    | Check                           |
| ---------------- | -------------- | ------------------------------- |
| `grup`           | Reject the row | At most 50 characters           |
| `tanggal`        | Today          | Date                            |
| `online_store`   | Reject the row | An `OnlineStore` id, 2 digits   |
| `barang`         | Reject the row | An aktif barang                 |
| `qty`            | Reject the row | Integer, 1 or more              |
| `hrg_jual`       | `hrg_retail`   | Money                           |
| `diskon_nominal` | `0`            | Money, at most `hrg_jual * qty` |


There is no `min_qty` and no `min_qty_ditunggu`. The surat jalan prints the store id, `name`, and `platform`.

## Stock check

The admin opens Check stock on an entered or waiting order that has no work order. The preview has one row per line.


| Column         | Meaning                                                                    |
| -------------- | -------------------------------------------------------------------------- |
| `qty`          | Stored line qty                                                            |
| `min_qty`      | Stored minimum. Blank on an online order, treated as 0                     |
| Computer stock | The sum in [Lokasi](#lokasi)                                               |
| Promised       | What this post will store as `qty` when the line ships                     |
| Result         | Ship, Wait, or Remove                                                      |
| Purchase       | A new purchase qty, an existing open purchase id, Blocked, or blank        |
| Slices         | Lokasi id, and the qty the claim will take                                 |


Promised starts at the smaller of `qty` and computer stock when that quantity is at least `min_qty`. On a Reserve outcome the admin can lower it as far as `min_qty`, and cannot raise it above either `qty` or computer stock. That edit is the diagram's "edit to follow min_qty": the floor is `min_qty`, and the default is the stock on hand when the stock covers the floor.

Result rules, in order:

1. Computer stock is at least `min_qty`, and that stock is at least 1: Ship.
2. Computer stock is 0 and `min_qty` is 0: Remove. There is nothing to wait for.
3. Computer stock is below `min_qty` and `min_qty_ditunggu` is off: Remove.
4. Computer stock is below `min_qty` and `min_qty_ditunggu` is on: Wait. Promised stays blank and the stored `qty` stays.

An inactive barang does not Ship. With `min_qty_ditunggu` on, that line Waits and its purchase result is Blocked. With the flag off, that line is Remove and its purchase result is Blocked. An inactive customer makes the post write nothing.

An online order has no wait flag. A line with no stock is Remove. A line with stock is Ship.

One Wait line holds the whole order. The preview outcome is Hold. Promised is not editable, line qty stays as stored, and this post does not reserve. Need on a Hold is the stored `qty` minus computer stock, for every line still short of its stored `qty`.

When no line Waits, the outcome is Reserve if a Ship line will remain after the Remove lines are deleted. Promised is editable on Ship lines. Need on a Ship line is the stored `qty` minus promised. Need on a Remove line is the stored `qty` minus computer stock. When every line is Remove, the post stays unavailable and the admin changes the order.

Open purchase qty for that barang is subtracted from the need. The remainder, when positive, is the new purchase qty. Lines for one `supplier_default` become one `PurchaseOrder`. Line `dpp` is `hrg_beli_terakhir * qty`, rounded half up to two decimal places. Line `ppn` is 0. Header `dpp` is the sum of the lines. Header `ppn` is 0. `tanggal` is the server date. `batal` is false. The supplier is `supplier_default`.

The purchase result is Blocked when the remainder is positive and the barang or that supplier is inactive. A blocked line creates no purchase row.

Post is available when the plan writes at least one row.

A Hold post creates the purchase orders and leaves the order lines as they are.

A Reserve post updates each Ship line's `qty` to the promised qty, deletes Remove lines, creates the purchase orders, and creates one work order and the claims. `min_qty`, prices, and discounts stay. `qty_diminta` on each work-order line is the promised qty.

The work order's `order` is the order's `ReferenceDocument`. `tanggal` is the server date. `qty_ketemu` starts at 0. This flow creates one work order for an order.

The stock rows this save claims are locked until the save finishes. For each line, walk active sellable gudang in `id` order. `HIL01` is not sellable. Inside a gudang, walk active rak whose `gudang` is that gudang, in `id` order, then the gudang's own stock row. Available on a row is `Stock.qty` minus the open `qty_sisa` on that row. A row with available 0 is skipped. Each take is the smaller of available and the qty still needed, and it is one `SR`: `work_order_detail` the new line, `lokasi` that lokasi, `qty` the take. `barang` is that line's `barang` and is not stored. The takes cover `qty_diminta`. The sum of `qty_sisa` on a line equals that line's `qty_diminta`. `Stock.qty` stays. There is no `StockLog`.

## Cancel a claim

Cancel is on a work order that has not been checked out. Every line's `qty_ketemu` is still 0.

The grid lists each open claim: the `SR` id, the line's barang, the lokasi, and `qty_sisa`. When the lokasi is a rak, the grid also shows that rak's gudang. `barang` on the claim is the work-order line's `barang`. It is not a column on the `SR`. `qty` on the row is the qty taken at reserve.

The admin enters `qty` on one or more rows. A blank is skipped. Each filled value is an integer from 1 through that claim's `qty_sisa`.

Save writes one `BatalReservasi` per filled row, in one transaction. Each is a new `BR`. `stock_reservasi` is that claim. `qty` is the entered qty. `barang` on the cancel is `stock_reservasi.barang` and is not stored. `StockReservasi.qty` stays. `qty_sisa` falls by the cancel's `qty`. The work-order line's `qty_diminta` decreases by the same amount. The sum of `qty_sisa` on a line stays equal to that line's `qty_diminta`. `Stock.qty` stays. There is no `StockLog`.

The claim row stays when its `qty_sisa` reaches 0. A later cancel cannot select it. `StockReservasi.qty` stays. The `BR` is not edited. The order line `qty` stays at the qty the reserve post stored. This post does not create a purchase order for the qty it releases.

The claim and its stock row are locked until the save finishes. Computer stock of that barang increases by the sum of the cancel `qty`. This post then runs the waiting retry in [Waiting and reactivation](#waiting-and-reactivation). The user on a work order that retry creates is the admin who posted the cancel.

When every line's `qty_diminta` is 0, the work order is closed. Checkout, print, load, and the faktur are refused. Another cancel is a later post, while checkout is still unposted and some claim is still open.

## Waiting and reactivation

A waiting order keeps its line qty. The purchase order is the resupply. The order reserves when every remaining line can ship.

Any post that increases computer stock of a barang runs one retry in that same transaction, after those increases and before commit. The usual case is a penerimaan. A return onto a sellable row is the same kind of increase. A cancel of a claim increases computer stock without moving `Stock.qty`, and it runs this retry. A putaway moves quantity inside one gudang and does not retry.

The retry considers `SO`, `KO`, and `TO` with `min_qty_ditunggu` set and no work order, that were below some line's `min_qty` before this post's increases. It walks them by `tanggal`, then by document id. After the increases, an order whose every line has computer stock at or above `min_qty` is reserved:

- Promised is the smaller of `qty` and computer stock.
- A line whose promised qty is 0 is deleted. That is a `min_qty` of 0 and no stock.
- When no line would remain, the order is left as it is.
- Otherwise the remaining `qty` values become the promised qty, one work order is created, and the claims are written.

The user on that work order is the user on the post that increased the stock. The retry creates no purchase order. An inactive customer, an inactive barang, or a missing konsinyasi lokasi on a `KO` makes the retry skip that order.

Turning `min_qty_ditunggu` off, while the order still has no work order, takes the order off this retry. The next manual check applies the remove rule.

A purchase order created for a shortage is left as posted when a later receipt lets the order ship more than the old shortfall implied. The model has no purchase-order edit.

## Checkout

The picker chooses one packing area and enters `qty` for each open claim. The packing area is an active `DELIVERY` lokasi other than `DLV01` and `OUT01`. `qty` is an integer from 0 through that claim's `qty_sisa`. A CSV for this grid has the `SR` id and `qty`.

Review shows, for each claim, the packing `qty`, the claim's `qty_sisa`, and the missing qty. It also shows the latest `StockOpname` for that barang and that claim's lokasi. Latest is by `tanggal`, then by id. The screen shows that opname's user, date, `qty_komputer`, and `qty_fisik`. A claim with no opname shows none. The diagram calls this shortage a minor penalty for the person who last counted the barang. The notice is the message that the count was not fully realized. No penalty amount is stored.

Post writes one `ReservasiPacking` per open claim. Each is a new `RP`. `stock_reservasi` is that claim. `lokasi` is the packing area. `qty` is the entered qty. `StockReservasi.qty` stays.

When `qty` is above 0, one log moves that qty from the claim's lokasi to the packing area: `reference_doc` the `RP`, `ke` the packing `lokasi`. The source row decreases by that `qty`. A missing row at the packing area is created.

When the missing qty is above 0, the same save writes one `BatalReservasi`. Its `qty` is the missing qty. `StockReservasi.qty` stays. `Stock.qty` stays, so those units are back on that lokasi with no claim. `qty_diminta` stays. This cancel does not run the waiting retry. The save then writes one `StockOpname` for that barang and the claim's lokasi. `qty_komputer` is the stock qty after the found units have moved. `qty_fisik` on the opname is `qty_komputer` minus the missing qty. `user` is the picker. The save sets that stock row's `qty` to the opname's `qty_fisik`.

The line's `qty_ketemu` is the sum of `qty` on that line's packings. Before this post those `qty_sisa` sum to `qty_diminta`. After it, each of those claims has `qty_sisa` 0.

Checkout posts once. A second checkout is refused. The picker is the user on each `RP`. A complete count writes no `BatalReservasi` and no `StockOpname`.

A work order whose every `qty_ketemu` is 0 is closed. There is no surat jalan, no load, and no faktur. The reserved qty has been removed from the claim's lokasi.

## Surat jalan and load

Print is available once the work order is ready to send. It shows the order id, the work order id, the order date, the print date, the customer and the resolved address, or the online store, and each line with `qty_ketemu` greater than 0: barang id, nama, satuan, and that qty. Lines the picker could not find are listed under the print with qty 0 so the loss is visible. Print writes nothing. It reads the live address text for the order's `jenis_alamat`. After load that token is frozen, so a reprint keeps the same choice.

Load is a separate post. It shows the positive `qty_ketemu` lines. For each `ReservasiPacking` on the work order with `qty` above 0, post writes one log: `reference_doc` the work order, `dari` that packing `lokasi`, `ke` `DLV01`, `qty` that packing's `qty`. Those quantities sum to `qty_ketemu`. The packing row decreases, and the stock row at `DLV01` increases. Each of those claims already has `qty_sisa` 0. This post does not write a `BR`. A second load is refused.

Packing the truck is this post. The physical check at the customer happens after it, and the qty from that check is the agreement.

## Agreement and delivery edit

The agreement grid lists each loaded line. The admin enters `qty_diterima`, an integer, 0 or more. A CSV for the grid has `barang` and `qty_diterima`.

When every `qty_diterima` equals `qty_ketemu`, the post writes no `DeliveryEdit`. Exit logs use the work order as `reference_doc`.

When any qty differs, the admin chooses one `alasan`, `SALAH_KIRIM` or `BARANG_RUSAK`. That alasan is `DeliveryEdit.alasan` and applies to every line. The post creates one delivery edit for the work order:


| Field         | Value                                    |
| ------------- | ---------------------------------------- |
| `order`       | The order's `ReferenceDocument`          |
| `tanggal`     | The date the admin enters, default today |
| `barang`      | Each loaded barang                       |
| `qty_asli`    | `qty_ketemu`                             |
| `qty_selisih` | `qty_diterima - qty_asli`                |


`qty_final` is `qty_asli + qty_selisih`, computed, not stored. The agreement itself writes at most one; later ones are delivery edits after close (below). Exit logs on this path use the delivery edit as `reference_doc`.

For each line:


| Name           | Quantity                                                      |
| -------------- | ------------------------------------------------------------- |
| Short          | `qty_asli - qty_diterima` when the customer kept less, else 0 |
| Extra          | `qty_diterima - qty_asli` when the customer kept more, else 0 |
| From the truck | `qty_asli - short`                                            |


Short units return to the packing lokasi named as `dari` on this work order's load logs for that barang. A slice does not exceed the qty that log moved to the truck and that has not already been returned. Each slice is a log on the delivery edit: `qty` is the negative of the slice, `dari` is that packing lokasi, `ke` is `DLV01`. A negative qty takes stock off the truck and puts it back on that stock row. The lokasi on the load log is the lokasi that receives the units.

Extra units are taken from available sellable stock in the reserve walk order. Available on a row is `Stock.qty` minus the open `qty_sisa` on that row. Each slice is a positive log on the delivery edit, `dari` that lokasi, `ke` the destination below. The slice is a stock log, not an `SR`. When the extra is greater than computer stock, the post writes nothing.

From-the-truck units move `DLV01` → destination, one positive log per line, qty equal to that from-the-truck quantity. A zero quantity writes no log.

Destination:


| Order            | Destination                                                    |
| ---------------- | -------------------------------------------------------------- |
| `SO`, `TO`, `OO` | `OUT01`                                                        |
| `KO`             | The single konsinyasi lokasi for the order's `customer_lokasi` |


`SALAH_KIRIM` and `BARANG_RUSAK` use the same stock row. Returned units are sellable again on that row.

The diagram calls a mismatch a major penalty for the picker, the checker, and the packer. The agreement screen names the user on the work order, the user on each short pack's `BatalReservasi` and `StockOpname`, and the users on the load logs. No penalty amount is stored.

The post is one transaction: the delivery edit when needed, the stock logs, then the faktur download. `KO` has no faktur file. The konsinyasi lokasi balance is the record that the goods were placed.

## Delivery edit after close

Decided by the owner on 2026-12-11. A closed order that reached the customer (its work order was handed off and at least one line was delivered) can be corrected with a delivery edit at any later time, any number of times. Orders closed with nothing delivered (every line cancelled, or checkout found nothing) cannot.

The admin opens the work order (or **Create Delivery Edit** on the order) and enters, per delivered line, the qty the customer has now. Each delivery edit starts from the current qty: `qty_ketemu` of the work order changed by every earlier delivery edit. Lines that do not change are not stored. One `alasan` applies to the whole edit, and at least one qty must change.

| Change | Stock logs on the delivery edit |
| --- | --- |
| Fewer units, `SALAH_KIRIM` | Back to the gudang row (`settings.GUDANG_ID`), sellable again; the waiting retry runs. Log qty is negative, `dari` the gudang, `ke` the customer side |
| Fewer units, `BARANG_RUSAK` | Back to `RSK01`, not sellable. Same negative log with `dari` `RSK01` |
| More units | Taken from sellable stock in the reserve walk order, as an agreement extra. Positive logs, `ke` the customer side. Refused when computer stock is short |

The customer side is `OUT01`, or the customer's konsinyasi lokasi for a `KO`. A return larger than the qty there (for example after a konsinyasi penjualan) is refused. The faktur file is downloaded again after each post and uses the current qty and the latest delivery edit's id and date.

## Faktur file

The download name is `faktur-` plus the order id, plus `.csv`. Unused price cells are blank. `tanggal` is the date of the latest delivery edit when one exists, and the post date otherwise. `qty` is the current qty after every delivery edit.


| Column              | Source                                                  |
| ------------------- | ------------------------------------------------------- |
| `order_id`          | Order `ReferenceDocument` id                            |
| `order_type`        | `SO`, `TO`, or `OO`                                     |
| `work_order_id`     | Work order id                                           |
| `delivery_edit_id`  | Delivery edit id, or blank                              |
| `tanggal`           | Agreement date                                          |
| `customer`          | Customer id, blank on `OO`                              |
| `customer_nama`     | Customer `nama`, blank on `OO`                          |
| `online_store`      | Store id, blank on `SO` and `TO`                        |
| `online_store_name` | Store `name`, blank on `SO` and `TO`                    |
| `jenis_alamat`      | Token, blank on `OO`                                    |
| `alamat`            | Resolved address, or the store `name` on `OO`           |
| `barang`            | Barang id                                               |
| `nama`              | Barang `nama`                                           |
| `qty`               | `qty_diterima`                                          |
| `msrp`              | `SO` line                                               |
| `diskon`            | `SO` percent                                            |
| `hrg_jual`          | `OO` line                                               |
| `diskon_nominal`    | `OO` line                                               |
| `nilai`             | Extended price below, blank on `TO` and when `qty` is 0 |


`SO` nilai is `qty * msrp * (100 - diskon) / 100`.

`OO` nilai is `qty * hrg_jual - diskon_nominal * qty / line.qty`, using the order line's stored `qty` as the base for the line discount.

Lines with `qty_diterima` 0 are omitted. When every line is omitted, there is no file. Tax is not calculated. The file is the handoff to the accounting team.

## Konsinyasi penjualan

`KonsinyasiPenjualan` records goods already at a konsinyasi lokasi that the customer has sold. `periode` is the first day of the month and stands for that month. The form asks for a month and stores that first day.

Required header: `periode`, `lokasi`, `barang`, `qty`.


| Column              | Blank means    | Check                                           |
| ------------------- | -------------- | ----------------------------------------------- |
| `periode`           | Reject the row | Date, day `01`                                  |
| `lokasi`            | Reject the row | An aktif `LokasiStock` with `tipe` `KONSINYASI` |
| `barang`            | Reject the row | An aktif barang                                 |
| `qty`               | Reject the row | Integer, 1 or more                              |
| `hrg_jual`          | `hrg_retail`   | Money                                           |
| `diskon_persentase` | `0`            | Percent                                         |


One file may contain several months and lokasi. Each pair becomes one document. A pair that already has a `KonsinyasiPenjualan` rejects the file. At post, each line `qty` must be at most `Stock.qty` at that lokasi, and the barang is unique in the pair.

Post writes the reference document, the header, the details, and one log per line: `reference_doc` the konsinyasi sale, `dari` the header lokasi, `ke` `OUT01`, `qty` the line qty. The download `penjualan-` plus the document id, plus `.csv`, has `periode`, `lokasi`, the customer id from `customer_lokasi` when that is set, `barang`, `nama`, `qty`, `hrg_jual`, `diskon_persentase`, and `nilai`. Nilai is `qty * hrg_jual * (100 - diskon_persentase) / 100`.

The detail page does not edit a posted konsinyasi sale.

## Worked example

`0001234` has qty 6 on `GDG01` and nowhere else. A sales order asks for 10, `min_qty` 4, `min_qty_ditunggu` off, `msrp` 52000, `diskon` 5. No open purchase line. `supplier_default` is aktif and `hrg_beli_terakhir` is 45000.

The check defaults promised to 6. Need is 4. Post sets the line qty to 6, creates a purchase order for 4 with line `dpp` 180000.00 and `ppn` 0, and creates a work order with `qty_diminta` 6. The claim is an `SR` on `GDG01`, qty 6. `barang` is the line's `0001234` and is not stored on the claim. Stock stays 6.

A cancel before checkout is not part of the numbers that follow. One `BR` with `qty` 1 at that point would leave the claim's `qty` at 6, `qty_sisa` and `qty_diminta` at 5, leave stock at 6, and leave the order line at 6. One unit would be computer stock again. The path below has no cancel before checkout, so `qty_diminta` stays 6.

Checkout enters `qty` 5 on that claim and packing lokasi `PCK01`. The `RP` stores `qty` 5. The packing log moves 5 from `GDG01` to `PCK01`, so `GDG01` is 1. The `BR` has `qty` 1 and leaves that 1 on `GDG01`. The claim's `qty` stays 6 and `qty_sisa` is 0. `qty_diminta` stays 6. The `StockOpname` has `qty_komputer` 1 and `qty_fisik` 0, and `GDG01` becomes 0. `HIL01` stays 0. `qty_ketemu` is 5. The surat jalan prints 5. Load moves the 5 from `PCK01` to `DLV01`.

The customer keeps 4. Alasan is `SALAH_KIRIM`. The delivery edit has `qty_asli` 5 and `qty_selisih` -1. The return log has qty -1, `dari` `PCK01`, `ke` `DLV01`, so `PCK01` ends at 1 and the truck at 4. The exit log is `DLV01` → `OUT01` qty 4. The faktur line has qty 4 and nilai 197600.00.

The same order with `min_qty_ditunggu` on and computer stock 3 is below `min_qty`. Post creates a purchase order for 7 and leaves qty 10. No work order. A later gudang increase that brings computer stock to 8 covers `min_qty`. The retry sets qty to 8, creates the work order, and reserves 8. It does not add another purchase order.

## Uncertainties

- `OUT01` gives a handed-over qty a `ke`. [document-flow.md](document-flow.md) says there is no virtual stock lokasi. `DLV01` is the truck. `OUT01` is a holding bin so the exit log can be posted. A different id replaces `ke` on that log. A short pack does not use `HIL01`.
- A short pick is the claim's `qty_sisa` minus the packing `qty`. The picker enters `qty` on each claim. The `BR` returns that qty, and the `StockOpname` removes it.
- A claim row stays, and `qty` stays at the reserved qty. `qty_sisa` is 0 after checkout. A later return reads the packing lokasi from the load log's `dari`.
- A short pack writes a `BatalReservasi` and does not decrease `qty_diminta`. A cancel before checkout does. Load does not change the claim.
- A cancel is refused after checkout and reduces `qty_diminta` only. The order line `qty` stays. Whether a cancel should be allowed after a partial find, and whether the order qty or a new purchase order should follow the release, is open.
- Qty on an inactive rak is outside computer stock. Retiring that lokasi hides that quantity from sale.
- The diagram marks the arrow from ready-to-send to surat jalan as needing a double check. This draft treats checkout as ready-to-send, print as a read, and load as the stock move.
- A complete checkout writes no `BatalReservasi` and no `StockOpname`. The picker is the user on each `ReservasiPacking`. A short checkout also stores that admin on the `BR` and the opname.
- This flow posts one work order per order. The agreement writes at most one delivery edit; later corrections are [delivery edits after close](#delivery-edit-after-close). A second shipment has no step here.
- A posted `KonsinyasiPenjualan` has no edit document. One row per `periode` and lokasi is enforced by the post, not by a database constraint, so two posts that both pass the check can both insert.
- An automatic reserve does not shrink a purchase order that was opened for a larger shortage.
- `Customer.limit_kredit` and `Customer.termin_hari` are not read.
- An online order has no ship-to fields. The surat jalan prints the store.
- Returned stock goes back to the stock row named on the load log, for both `SALAH_KIRIM` and `BARANG_RUSAK`. A damaged bin is not in the model.
- Purchase lines created here use `hrg_beli_terakhir` as `dpp` and 0 as `ppn`. There is no purchase-order edit.
- `StockLog.qty` is never zero. This flow skips a movement whose quantity is 0. Negative qty is used only on `DeliveryEdit`, for units coming back off the truck.



## Decisions taken while building (2026-12)

These override the text above where they differ.

- The order keeps its lines as entered. The stock check does not rewrite the order line `qty` and does not delete Remove lines. The work order carries the promised qty as `qty_diminta`, and a Remove line is left out of the work order. The order screen shows the ordered qty, the work-order qty, and the selisih. The waiting retry follows the same rule.
- The stock check does not create purchase orders for now. A short line shows the shortfall as Short. A Hold writes nothing; the order is Waiting until the retry reserves it. Setting `SALES_CREATE_PURCHASE_ORDERS=1` turns the purchase-order step back on.
- Receiving and putaway are not built yet. Today the waiting retry runs after a cancel of a claim. It is in `core/sales/reserve.py` (`waiting_candidates` before the increase, `run_waiting_retry` after) for a receiving post to call later.
- When one increase could release several waiting orders, computer stock is read again for each order, so the oldest order (by `tanggal`, then id) takes stock first.
- A konsinyasi order is refused at save, at the stock check, and at agreement when its lokasi does not have exactly one active konsinyasi stock lokasi.
- Short units at agreement go back to the gudang they were picked from, not to the packing lokasi. A pick from a rak returns to that rak's gudang row; a pick from the gudang row returns there. The return log is on the delivery edit with `dari` that gudang, `ke` `DLV01`, and a negative qty. The units are sellable again, so the agreement post runs the waiting retry.
- The faktur and the konsinyasi-sale file can be downloaded again later. They are rebuilt from the saved rows.

## Code

The backend is `backend/core/sales/` under `/api/sales/`. The screens are `admin-frontend/src/sales/`. `seed_test_data --stock` registers `HIL01`, `OUT01`, `PCK01` and writes sample stock rows for local testing.
