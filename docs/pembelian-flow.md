# Pembelian flow (draft)

How a purchase order is created, received, and corrected. Fields and links are in [domain-model.md](domain-model.md). Supplier, barang, and stock lokasi already exist; creating them is [master-registration.md](master-registration.md). Shared document ids are in [document-flow.md](document-flow.md).

The screens follow this file. Choices made while building are under [Decisions taken while building](#decisions-taken-while-building-2026-12).

Any signed-in admin-frontend user who has changed the default password may run every step below. Login is the only gate. The user who saves a PO, a PB, or a PE is the creator on that document's `ReferenceDocument`. The order, the receipt, and each correction can name different people. The business rows store no second user.

Saving posts the document. A save that fails any check writes nothing: the reference document, the header, the lines, the stock, and the barang updates all stay as they were. The reference document id is allocated inside that save. A save of an existing order locks that purchase order row until it finishes, so cancel, edit, receive, and correct cannot pass each other's checks together.

Money is the same bound as master registration: 0 or greater, at most 13 digits before the decimal point and 2 after it. The decimal mark is `.`. A quantity on a PO line or a PB line is a whole number of `Barang.satuan`, from 1 up. There is no unit conversion.

## Documents and states

```mermaid
stateDiagram-v2
  [*] --> Open: save PO
  Open --> Open: edit tanggal or lines
  Open --> Cancelled: cancel
  Open --> Received: save PB
  Received --> Received: save PE
```

| Situation | Rule |
| --- | --- |
| Open | `batal` is false and no `PenerimaanBarang` points at the order. |
| Received | A `PenerimaanBarang` points at the order. `PurchaseOrder.received` is then true. |
| Cancelled | `batal` is true. |

Cancel is available only while the order is open. A PB is saved only from an order that is open at that moment. A PE is saved only from a received order.

One PO has one PB. One PO has as many PE rows as corrections are posted. PO lines stay as ordered. PB lines stay as first received. A PE leaves both as saved. The current receipt is the PB plus every PE, derived below.

The list is Purchase orders. Each row shows the document id, supplier, `tanggal`, header `dpp`, header `ppn`, and the situation. It can be filtered to open, received, or cancelled. Open rows are the queue for receiving.

The id is allocated as in [document-flow.md](document-flow.md). Example for a PO created on 8 Dec 2026 by user 1234: `A80PO261208000123400001`.

`dibuat` is set when that id is allocated and does not change. `update_terakhir` starts equal to `dibuat`. It moves when that document's own business row or its lines change. Creating a PB or a PE does not change the PO's `update_terakhir`: the order row is unchanged, and `received` is derived from the PB.

The PO stores the supplier id. Name, address, and `termin_hari` shown beside it are read from the supplier. A later edit of the supplier changes what the order displays. PIC stays on the supplier.

## Create the purchase order

1. Purchase orders, Create.
2. Choose an active supplier. That supplier stays on the order.
3. `tanggal` defaults to the server's local date. The operator may change it, including to another day.
4. Add one or more lines. A line is one active barang, a qty, a dpp, and a ppn. The same barang is one line.
5. Save.

The barang is chosen by id, name, or barcode. The supplier is chosen by id or name.

Adding a line fills `dpp` and leaves `ppn` at 0. The operator may replace either amount before saving. The filled dpp is the last buy price times qty:

| Last buy price used | When |
| --- | --- |
| `BarangSupplier.hrg_beli_terakhir` for this supplier and barang | That link exists |
| `Barang.hrg_beli_terakhir` | The link does not exist |

A stored 0 is used as the price. `Barang.hrg_beli_terakhir` is used only when the supplier link is absent.

The server stores the line amounts the operator confirmed. It writes header `dpp` and header `ppn` as the sums of the lines. A sum that breaks the money bound rejects the save.

The committed order always has at least one line. Stock, `StockLog`, barang costs, arrival dates, and `BarangSupplier` stay as they were.

The save is rejected when the supplier is missing, unknown, or inactive; `tanggal` is missing; a line has an unknown barang, an inactive barang, a qty below 1, or money that breaks the bound; the same barang is on two lines; there is no line; the creator's user id does not fit in 7 digits; or the serial for that prefix is exhausted.

## Change an open order

The detail of an open order edits `tanggal` and the lines. The supplier stays. The saved lines are exactly the submitted set: a line can be added, removed, or changed, and a line's barang can be changed to another barang that is not already on the order.

A newly added barang follows the same active-barang check and the same price fill as create. A barang that was active when the line was added and is inactive now may stay on the order and may still have its qty and amounts edited.

The order keeps at least one line. Cancel is how an open order is dropped. Header `dpp` and `ppn` are written again as the sums. `update_terakhir` moves to the save time. `dibuat` stays.

The same failures as create apply, except the supplier is the one already stored and is not checked for `aktif` again. A received or cancelled order rejects the edit.

## Cancel an open order

Cancel sets `batal`. The lines stay. `update_terakhir` moves. `dibuat` stays.

A cancelled order is not received, not edited, and not corrected. `batal` stays true. The save is rejected when the order is already cancelled or already received.

## Receive the order

Receiving and creating the PB are the same save. Receive is available on an open order.

The operator saves the PB when the shipment being accepted is complete. Leaving the PO open keeps it available until then.

1. The form lists every PO line and starts each one at that line's qty, dpp, and ppn.
2. The operator may raise qty, lower qty, or remove a line. Scanning a barcode selects the PO line with that barcode.
3. The operator chooses one active lokasi whose `tipe` is `GUDANG`. Every line on this PB is received there. A later PE uses that same gudang.
4. Save.

Every PB line is a barang from the PO. Qty above the PO qty is accepted. Qty below the PO qty is accepted. Removing a line leaves that barang off the PB. The PO is received as soon as the PB exists, including when a line was removed or a qty is short of the order. A later shipment is a new purchase order. A barang that is inactive by receive time is still received when it is on the PO. An inactive supplier does not block receive of an order already saved.

Suggested amounts follow the PO line. When the PB qty equals the PO qty, the suggestion is the PO dpp and ppn unchanged. Otherwise each suggestion is the PO amount times PB qty divided by PO qty, rounded half up to 2 decimal places. Changing qty calculates that suggestion from the PO line again, so rounding does not stack. Matching the PO qty again restores the PO amounts. The operator may replace the suggestion. The server stores the confirmed line amounts and writes `dpp_final` and `ppn_final` as their sums.

The PB has no `tanggal`. Its document date is the server's local date of `dokumen.dibuat`. `update_terakhir` on that reference document stays equal to `dibuat`. A later change is a PE.

The save is rejected when the order is cancelled or already received; a line's barang is not on the PO; the same barang is on two lines; a qty is below 1; money breaks the bound; there is no line; the lokasi is missing, unknown, inactive, or not a gudang; the user id does not fit; or the serial is exhausted. A second receive finds the order already received and writes nothing.

## Stock

The PB and each PE add or remove quantity on the receiving gudang's stock row. A rak of that gudang, and every other lokasi, stay as they are.

| Save | `Stock` at the receiving gudang |
| --- | --- |
| PB line | Increase `qty` by the line qty. Create the row when this barang has none there. |
| PE line, `qty_delta` positive | Increase `qty` by `qty_delta`. Create the row when it is missing. |
| PE line, `qty_delta` negative | Decrease `qty` by the absolute value. |
| PE line, `qty_delta` zero | Leave the row as it is. |

A decrease that would take that gudang's row below 0, or below the open `qty_sisa` on it, rejects the whole PE. Quantity already on a rak of that gudang is not drawn. The check uses the row's qty at save time. A missing row with a negative delta rejects the save.

`Stock.update_terakhir` is set to the document date of the PB or the PE, and only on a line whose qty changes. The PE document date is the server's local date of that PE's `dokumen.dibuat`. `tanggal_edit` is the business date of the correction and is a different field. A zero delta does not save the stock row. A row whose qty reaches 0 stays, with that date.

On-hand for the cost formula is the sum of `Stock.qty` for that barang on every stock row, read before this line changes stock. Lines on one document are different barang, so one line's increase is not part of another line's on-hand.

The purchase order row and the stock rows this save changes are locked until the save finishes.

`hrg_retail` and `is_import` stay as they are.

## Putaway

Putaway moves quantity from a gudang onto a rak of that gudang. The operator chooses the gudang, an active lokasi whose `tipe` is `RAK` and whose `gudang` is that gudang, the barang, and a qty of at least 1.

Available on the gudang's stock row is `Stock.qty` minus the open `StockReservasi` qty on that row. The qty has to fit in that available amount. A rak whose `gudang` is a different gudang, or an inactive rak, rejects the save.

The save is one transaction. It decreases the gudang's stock row and increases the rak's stock row, creating that row when it is missing. It writes one `BarangPindah` and one `StockLog`. The `BarangPindah` is a `BP`: `barang` is the barang, `dari` is the gudang, `ke` is the rak, and `qty` is the move. The log's `reference_doc` is that `BP`. `barang`, `dari`, `ke`, and `qty` on the log match the `BarangPindah`. `user` on the log is the operator. `update_terakhir` on both stock rows is the server date. Computer stock does not change. Claims stay on the lokasi they already name.

Putaway is now one use of Pindah barang in [gudang-flow.md](gudang-flow.md), which also moves rak to rak, back to the floor, and off the packing area.

## Barang cost and supplier history

This posting is the only writer of `supplier_terakhir` and of `supplier_history` (`BarangSupplier`). Master screens do not set or edit them. `supplier_default` stays as registered.

Receipt date means the PB document date. For a barang a PE introduces, the date used below is the PE document date instead.

Unit price is the line amount divided by the line qty, rounded half up to 2 decimal places. On a PB line the amount is the line `dpp` and the qty is the line qty. On a PE line that introduces a barang, the amount is `dpp_terbaru` and the qty is `qty_delta`.

When on-hand is 0 or below, `Barang.hrg_beli_rata_rata` becomes that unit price. An opening average registered with no stock is replaced by the first receipt. When on-hand is above 0, the new average is:

```text
round_half_up((hrg_beli_rata_rata * on_hand + dpp) / (on_hand + qty), 2)
```

`dpp` and `qty` in that formula are the same amount and qty as the unit price. With 4 on hand at an average of 9000.00, a receipt of 8 whose dpp is 80000.00 sets the average to (9000.00 × 4 + 80000.00) / 12 = 9666.67.

| Field | PB, each line | PE, barang new to this receipt | PE, barang already on this receipt |
| --- | --- | --- | --- |
| `tanggal_terakhir_datang` | Receipt date | PE document date | Unchanged |
| `tanggal_pertama_datang` | Receipt date when empty or after the new terakhir | Same, using the PE document date | Unchanged |
| `supplier_terakhir` | The PO supplier | The PO supplier | Unchanged |
| `hrg_beli_terakhir` | Unit price | Unit price | Unit price from `dpp_terbaru / qty_now` when `qty_now` is above 0. Unchanged when `qty_now` is 0 |
| `hrg_beli_rata_rata` | Moving average above | Moving average above, using `dpp_terbaru` and `qty_delta` | Unchanged |
| `BarangSupplier` for the PO supplier | Create or update. Supplier average below | Create or update. Supplier average below, using `dpp_terbaru` and `qty_delta` | Update `hrg_beli_terakhir` when `qty_now` is above 0. `hrg_beli_rata_rata` stays. Create the link when it is missing, with both dates set to the PB document date |

On a row where `tanggal_terakhir_datang` is set, `BarangSupplier.tanggal_terakhir` is set to that same date. `tanggal_pertama` is set to that date when it is empty or after the new `tanggal_terakhir`. When the barang's `hrg_beli_terakhir` is updated, the link's `hrg_beli_terakhir` is set to that same unit price. A link that already exists keeps `tanggal_pertama` when that date is on or before the new `tanggal_terakhir`.

`BarangSupplier.hrg_beli_rata_rata` is the moving average of receipts from that supplier for this barang. `qty_posted` is the sum of the PB line quantities and the introducing PE `qty_delta` values already posted for that pair. The line being saved is not in that sum yet. A PE for a barang already on the receipt leaves `qty_posted` and the stored link average as they are.

When `qty_posted` is 0, the link average becomes the unit price. When `qty_posted` is above 0, the new average is:

```text
round_half_up((BarangSupplier.hrg_beli_rata_rata * qty_posted + dpp) / (qty_posted + qty), 2)
```

The average in that formula is the one already stored on the link. `dpp` and `qty` are the same amount and qty as the unit price. With `qty_posted` 4 at 9000.00, a receipt of 8 whose dpp is 80000.00 sets the link average to (9000.00 × 4 + 80000.00) / 12 = 9666.67.

A link created on a later PE, because it was missing, stores the `hrg_beli_rata_rata` the introducing post would have stored. That later PE does not run the formula again.

A barang is already on this receipt when it has a PB line or a line on an earlier PE for this PO. The first PE that names it is the one that introduces it.

## Correct the receipt

New correction is available on a received order. Each save creates one PE. A further change is another PE. An inactive supplier does not block a correction of an order already received.

1. Choose `keterangan`: `SALAH_KIRIM` (Salah Kirim) or `BARANG_RUSAK` (Barang Rusak). It applies to every line of this PE.
2. `tanggal_edit` defaults to the server's local date. It may be any date from the PB document date through today.
3. Add one or more lines. A line is a barang, a `qty_delta`, a `dpp_terbaru`, and a `ppn_terbaru`.
4. Save, at the receiving gudang of the PB.

`dpp_terbaru` and `ppn_terbaru` replace that barang's dpp and ppn on the current receipt. The server stores the amounts the operator confirmed.

The form suggests those amounts from the current receipt, then the operator may replace them. When the resulting qty is 0, the suggestion is 0 and 0. When the barang is new, the suggestion uses the same last-buy-price fill as a PO line, times `qty_delta`, and ppn 0. Otherwise the suggestion scales `dpp_now` and `ppn_now` by the resulting qty divided by the qty before this line, rounded half up to 2 decimal places.

`qty_now` before the line is the current receipt qty defined below. The resulting qty is that qty plus this line's `qty_delta`.

| `keterangan` | Lines |
| --- | --- |
| `BARANG_RUSAK` | `qty_delta` is 0 or negative. The barang is already on this receipt. |
| `SALAH_KIRIM` | `qty_delta` may be negative, zero, or positive. A barang that is not yet on this receipt has a positive `qty_delta`. |

The resulting qty of every line is 0 or greater. A negative delta also has to pass the stock check at the receiving gudang. Each barang appears once on the PE, so both checks use the quantities posted before this save.

A positive delta on a barang the PB omitted is a correction of this receipt. A shipment that arrives later, after an accurate PB, is a new purchase order.

A full reversal is a PE whose deltas bring every current qty to 0 and whose replacement amounts are 0. The operator still chooses Salah Kirim or Barang Rusak.

The save is rejected when the order has no PB or is cancelled; `keterangan` is empty; `tanggal_edit` is outside the allowed dates; there is no line; the same barang is on two lines; a rusak line breaks the table above; a new barang has a delta that is not positive; money breaks the bound; the resulting qty is below 0; the gudang stock would go below 0; the user id does not fit; or the serial is exhausted.

`update_terakhir` on the PE's reference document stays equal to `dibuat`. The PO and the PB rows stay as they were, including `dpp_final` and `ppn_final`.

## Current receipt amounts

These amounts are derived on read.

For each barang that has a PB line or any PE line on this PO:

```text
qty_now = PB qty, or 0 when the barang is not on the PB
        + the sum of qty_delta on every PE line for that barang

dpp_now = dpp_terbaru of the latest PE line for that barang,
          else the PB line dpp, else 0

ppn_now = ppn_terbaru of the latest PE line for that barang,
          else the PB line ppn, else 0
```

The latest PE line is the one with the greatest `dokumen.dibuat`, then the greatest document id. A barang whose `qty_now` is 0 still contributes its `dpp_now` and `ppn_now`.

The current header amounts are the sums of `dpp_now` and of `ppn_now`. The received detail shows, per barang, the PO qty, the PB qty, `qty_now`, `dpp_now`, and `ppn_now`, and it shows the PB id, the PB document date, `dpp_final`, `ppn_final`, and the receiving gudang. The PE list shows each edit's id, `tanggal_edit`, and `keterangan`.

The amounts that match the receipt after posting are the current header `dpp_now` and `ppn_now`. Immediately after the PB, and before any PE, those equal `dpp_final` and `ppn_final`. Creating the accounting document belongs to the other service.

## Example

Barang `0001234` is the registered kertas row: `supplier_default` `SUP1`, `hrg_beli_terakhir` 45000.00, `hrg_beli_rata_rata` 44500.00, `supplier_terakhir` empty, no arrival dates, no `BarangSupplier` link, on-hand 0. `SUP1` is active. Gudang `GUD01` is an active gudang.

The operator creates a PO for `SUP1`, qty 10. The form fills dpp 450000.00. The operator enters ppn 49500.00 and saves. Stock is still 0. The average is still 44500.00. The order is open.

The shipment is 8. Receive copies the PO line, the operator sets qty to 8, and the form suggests dpp 360000.00 and ppn 39600.00. They confirm that, choose `GUD01`, and save the PB.

| Result | Value |
| --- | --- |
| PO line | qty 10, dpp 450000.00, ppn 49500.00, still stored that way |
| PB line | qty 8, dpp 360000.00, ppn 39600.00 |
| `dpp_final`, `ppn_final` | 360000.00, 39600.00 |
| Order | Received. Qty 8 of the ordered 10 closes the order |
| `Stock` at `GUD01` | 8, `update_terakhir` = PB document date |
| Unit price and `hrg_beli_terakhir` | 45000.00 |
| `hrg_beli_rata_rata` | 45000.00, replacing 44500.00 because on-hand was 0 |
| Arrival dates | Both set to the PB document date |
| `supplier_terakhir` | `SUP1` |
| `supplier_default` | Still `SUP1` |
| `BarangSupplier` `0001234` / `SUP1` | Both dates = PB document date, `hrg_beli_terakhir` 45000.00, `hrg_beli_rata_rata` 45000.00 |

Two of those units are damaged. The operator posts a PE, `BARANG_RUSAK`, `qty_delta` −2, `dpp_terbaru` 270000.00, `ppn_terbaru` 29700.00.

| Result | Value |
| --- | --- |
| PB line | Still qty 8, dpp 360000.00, ppn 39600.00 |
| `qty_now` | 6 |
| `dpp_now`, `ppn_now` | 270000.00, 29700.00 |
| `Stock` at `GUD01` | 6 |
| `hrg_beli_terakhir` | 45000.00 (`270000.00 / 6`) |
| `hrg_beli_rata_rata` | Still 45000.00 |
| Arrival dates | Still the PB document date |
| `BarangSupplier` `0001234` / `SUP1` | `hrg_beli_terakhir` 45000.00, `hrg_beli_rata_rata` still 45000.00 |

## Outside this flow

Master registration. Printing or sending the PO. Payment, and any due date from `termin_hari`. The accounting document. Moving quantity from the receiving gudang to a toko, a konsinyasi lokasi, or a delivery lokasi. Outbound orders that are waiting on quantity. Stock opname.

## Uncertainties

- The receiving gudang is chosen on the PB and is the lokasi for every PE on that order. The detail shows it. `PenerimaanBarang` and `PenerimaanBarangEdit` have no lokasi field. Which stored row holds that choice is open. The stock rules above still apply to that gudang.
- `StockLog` is a movement between two stock rows. A supplier is not a lokasi, and there is no virtual lokasi. PB and PE update the receiving gudang's `Stock` row and leave `StockLog` unchanged. The model allows a negative `StockLog.qty` when the reference document is a PE. This flow does not write that row. If a receipt must write a log, `dari` is still open.
- A negative PE draws only the gudang's stock row. Quantity on a rak of that gudang is left in place. Whether a correction should draw that rak is open.
- A return puts stock back on the lokasi named by the load log.
- `keterangan` is only Salah Kirim or Barang Rusak. A PB posted with the wrong numbers is corrected by a later PE under one of those two. There is no separate choice for a keying mistake.


## Decisions taken while building (2026-12)

These override the text above where they differ.

- There is exactly one gudang, a constant: the `LokasiStock` whose id is `settings.GUDANG_ID` (env `GUDANG_ID`, default `GDG01`). The operator never chooses a lokasi. Every PB and every PE lands on it, and putaway always starts from it. Every rak is a shelf of that gudang. A post whose gudang row is missing, inactive, or not a `GUDANG` writes nothing. `PenerimaanBarang` stores no lokasi.
- `BarangSupplier.hrg_beli_rata_rata` is a stored column, as the cost rules above need.
- A PE line may have `qty_delta` 0. That is a price-only correction, for example a supplier invoice that arrives weeks later.
- A correction may be posted any time after the PB, however long after. `tanggal_edit` is the business date of the correction, from the PB document date through today. The PE's own document date is the day it is posted.
- A negative PE first takes the unclaimed qty on the gudang. When that is not enough, it takes unclaimed qty from the rak, in id order. Each rak draw writes a `StockLog` from the rak to the gudang whose `reference_doc` is the PE, so the trail shows where the units came from. Claimed qty is never taken. When the gudang and the rak together are short, the PE is rejected and the screen shows what is available where.
- On-hand for the moving average leaves out `OUT01`, which holds qty the customer already kept.
- Each PE shows `dpp_selisih` and `ppn_selisih`: how much it changed the current receipt totals. That is the amount the accounting side books for the correction.
- PB and PE still write no `StockLog` for the receipt itself, as above.
- A PB or a positive PE runs the sales flow's waiting retry (`core/sales/reserve.py`), so waiting orders that the new stock now covers get their work order in the same save.

## Code

The backend is `backend/core/purchasing/` under `/api/purchasing/`. The screens are `admin-frontend/src/purchasing/`: Purchase orders (list, create, edit, cancel, receive, corrections) and Putaway. Tests are `backend/core/test_purchasing.py`.
