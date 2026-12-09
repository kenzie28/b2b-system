# Document flow (draft)

How a document comes into existence, and how stock moves. Fields and links are in [domain-model.md](domain-model.md).

Inbound steps are in [pembelian-flow.md](pembelian-flow.md). Outbound steps are in [penjualan-flow.md](penjualan-flow.md). This file records the rules shared by those flows.

## Reference document ids

Creating a document allocates a `ReferenceDocument`. The id is:

`A80` + document type + `yymmdd` + 7-digit creator user id + 5-digit serial.

The serial counts inside that prefix, starting at `00001`. The next serial is one greater than the highest serial already used for the prefix. Serial `99999` for a prefix cannot be allocated. The creator's user id must fit in 7 digits. Visibility and cabang do not vary.

`document_type` is the same two letters as characters 4–5 of the id. The creator on the reference document is the user embedded in the id. Business documents do not store a second user.

## Timestamps

`dibuat` is set when the reference document is created and does not change. `update_terakhir` changes when the business row changes. Headers do not store their own `created_at` or `updated_at`.

`PenerimaanBarang` has no `tanggal`. Its document date is `dokumen.dibuat`.

## Inbound

A purchase order has at most one penerimaan. `PurchaseOrder.received` is true when that penerimaan exists. A purchase order can have many penerimaan edits.

`PenerimaanBarangEdit.keterangan` is Salah Kirim or Barang Rusak.

Accounting for a receipt belongs to another service. This model does not create that document. The receive and correction steps are in [pembelian-flow.md](pembelian-flow.md).

## Outbound

On `SalesOrder`, `KonsinyasiOrder`, and `TransferOrder`, `min_qty_ditunggu` means the order waits until each line's `min_qty` shows up.

`SalesOrderDetail.diskon` is a percent, as on `KonsinyasiPenjualanDetail`. `OnlineOrderDetail.diskon_nominal` is an amount.

`KonsinyasiPenjualan.periode` is the first day of the month and stands for that month. Lines do not store it again.

`TransferOrder` is a to-customer order, in the same family as `SalesOrder` and `KonsinyasiOrder`.

How those orders are entered, held, and shipped is in [penjualan-flow.md](penjualan-flow.md).

## Fulfillment

A work order and a delivery edit each point at one `SO`, `TO`, `KO`, or `OO` through `order`. Many of either may point at the same order. Producing them from the order is in [penjualan-flow.md](penjualan-flow.md).

`DeliveryEdit.alasan` is Salah Kirim or Barang Rusak and applies to every line. A line stores `qty_asli` and `qty_selisih`. `qty_final` is `qty_asli + qty_selisih`. A negative `qty_selisih` reduces the original quantity.

## Stock

A `StockLog` row is a movement of one barang from one stock row to another. `dari` and `ke` are the lokasi, and they differ. `qty` is never zero. It may be negative only when `reference_doc` is an edit document: `PE` or `DE`. Every other document type requires `qty > 0`. Every log has a `reference_doc`.

`BarangPindah` is a reference document of type `BP`. It stores one barang, the initial stock row, the final stock row, and the qty moved. Putaway writes one `BarangPindah` and one `StockLog`. The log's `reference_doc` is that `BP`, and the log copies the barang, the two ends, and the qty. On a putaway, `dari` is the gudang and `ke` is the rak.

Applying a log changes `(barang, dari)` by the opposite of `qty` and `(barang, ke)` by `qty`. A missing row is created when the change increases it.

`Stock` is one quantity per barang and lokasi. `update_terakhir` on that row is a date. A post sets that date only when `qty` changes. Outbound posts use that same rule.

A rak is a `LokasiStock` of tipe `RAK`. Its `gudang` is the parent lokasi. Putaway moves quantity from that gudang onto the rak. Receipts land on the gudang. A claim names the lokasi the quantity is already on.

`StockReservasi` is a claim of one work-order line on one of those rows, and a reference document of type `SR`. The claim does not move `Stock.qty`. `qty` is the qty taken at reserve and does not change. `qty_sisa` is `qty` minus the sum of `qty` on its `BatalReservasi` rows minus the sum of `qty` on its `ReservasiPacking` rows, and it is not stored. An open claim has `qty_sisa` above 0. Available on the row is `Stock.qty` minus the open `qty_sisa`. The claim row stays.

`BatalReservasi` is a reference document of type `BR`. It stores the claim and `qty`. Saving it does not change `StockReservasi.qty` and writes no `StockLog`. `barang` on the claim is `work_order_detail.barang`. `barang` on the cancel is `stock_reservasi.barang`. Neither is stored.

`ReservasiPacking` is a reference document of type `RP`. It stores the claim, the packing area, and `qty`. `qty` is the qty found and is at most the claim's `qty_sisa` at save time. The found qty moves to the packing area, and that log uses the `RP` as `reference_doc`. The missing qty is that `qty_sisa` minus `qty`. Saving does not change `StockReservasi.qty`. It writes a `BatalReservasi` for that missing qty, which returns it to the claim's lokasi with no claim, and then a `StockOpname` that sets `Stock.qty` there to the counted qty. `barang` is `stock_reservasi.barang` and is not stored.

`StockOpname.selisih` is `qty_fisik - qty_komputer` and is not stored. The count is one `LokasiStock`. The opname written by a packing post sets `Stock.qty` to `qty_fisik`. A count entered on its own does not.

There is no virtual stock lokasi. A lokasi is a gudang, a rak, a toko, a konsinyasi location, or a delivery location, with its own 5-character id. A rak's `gudang` is a gudang. `customer_lokasi` is optional.

## Uncertainties

- `StockLog.qty` is never zero in the model. The explicit decision was that an edit document may use a negative quantity. Zero itself was not discussed.
- "Edit document" is read as `PE` and `DE` only. Outbound posts follow that reading: a negative quantity is used on `DE` only.
- `StockReservasi.qty` does not change. A short pack writes a `BatalReservasi` for the missing qty and does not decrease `qty_diminta`. Load does not change the claim.

## Discrepancies with the current code

The model document does not describe the code. These are the places the code differs from the drafts.

- `ReferenceDocument` allows only `PO`, `PB`, and `PE`. It has `dibuat` and no `update_terakhir`. Nothing checks that characters 4–5 of the id equal `document_type`.
- The code model is `StockLokasi`, and its id is 3 characters. There is no `customer_lokasi` and no `gudang`. The model lists Gudang, Toko, Konsinyasi, and Delivery. This draft also has `RAK`. Migration `0001` still allows `VIRTUAL`, and `0002_seed_virtual_lokasi` inserts `SUP`, `CUS`, and `ADJ`.
- `Stock.update_terakhir` is a datetime that updates on every save.
- `StockLog` stores `doc_tipe` and `doc_nomor` instead of a reference-document foreign key. `qty` must be positive for every row.
- `StockReservasi`, `BatalReservasi`, `ReservasiPacking`, and `BarangPindah` are absent. Document types `SR`, `BR`, `RP`, and `BP` are absent.
- `PurchaseOrder` and `PenerimaanBarang` each have their own `user`.
- `PenerimaanBarangEdit` has no `keterangan`.
- Detail lines are not unique on header and barang.
- `SalesOrder`, `KonsinyasiOrder`, `KonsinyasiPenjualan`, `TransferOrder`, `OnlineOrder`, `WorkOrder`, `DeliveryEdit`, and their detail models are absent.
