# Gudang flow (draft)

How stock is looked after while it is inside the warehouse: moving it between the gudang floor and the rak, finding stock that has waited too long for a rak, giving a barang a new barcode, assigning opname duties, and the other things that can happen to stock between receiving and picking. Fields and links are in [domain-model.md](domain-model.md). Stock arrives through [pembelian-flow.md](pembelian-flow.md) and leaves through [penjualan-flow.md](penjualan-flow.md). Shared document ids and the `StockLog` rules are in [document-flow.md](document-flow.md).

This is built in admin-frontend and the backend. Choices made while building, and the assumptions to check, are under [Decisions taken while building](#decisions-taken-while-building-2026-12). Places where this flow touches code that already existed are under [Overlap with existing work](#overlap-with-existing-work).

Any signed-in admin who has changed the default password may run every step below, except the Opname module, which also needs the opname password. The admin who posts a step is the user on every `ReferenceDocument` that step creates and on every `StockLog` it writes.

A post that fails a check writes nothing. Every post that changes stock runs in one transaction and calls `lock_barang` for each barang it touches before it reads stock, as the sales and purchase posts do. Stock rows are changed only through `post_log` (`core/sales/stock.py`), so the rule that a row never goes below 0 holds here too.

## Screens

| Menu | Screen | Writes |
| --- | --- | --- |
| Gudang | Pindah barang (replaces Putaway) | `BarangPindah` and `StockLog`, one pair per line |
| Gudang | Belum di rak | Nothing. Links to Pindah barang |
| Gudang | Stock per lokasi | Nothing |
| Gudang | Cetak Barcode | `Barang.barcode` and one `BarcodeHistori` row. Prints labels |
| Gudang | Barcode ganda | Nothing. Links to Cetak Barcode |
| Opname (password) | Tugas Opname | `TugasOpname` rows |

The Opname module in admin-frontend is only Tugas Opname for now. Counting and posting a count are described under [Opname counts (later)](#opname-counts-later) so the models fit them, and are not screens yet.

## Where stock can sit inside the warehouse

There is one warehouse, a constant: one `GUDANG` row, `GDG01` (`settings.GUDANG_ID`, read through `LokasiStock.gudang()`), and every `RAK` is a shelf in it. No screen below asks for a gudang.

| Place | Lokasi | In computer stock |
| --- | --- | --- |
| Gudang floor, no rak yet | The gudang row, `GDG01` | Yes |
| On a shelf | An active `RAK` | Yes |
| On a shelf that was retired | An inactive `RAK` | No |
| Packing area | A `DELIVERY` lokasi other than `DLV01` and `OUT01`, such as `PCK01` | No |
| Missing | `HIL01` | No |
| Damaged, waiting for a decision | `RSK01`, new (see [Damaged stock](#damaged-stock-found-in-the-warehouse)) | No |

Quantity on the truck (`DLV01`), with the customer (`OUT01`), at a toko, or at a konsinyasi lokasi has left the warehouse and is outside this flow.

## Pindah barang

One screen for every move of quantity inside the warehouse. Putaway from PR 2 becomes one use of it: `dari` is the gudang and `ke` is a rak.

### What can move where

| `dari` | `ke` allowed |
| --- | --- |
| Gudang floor | An active rak. `RSK01` |
| Active rak | Another active rak. The gudang floor. `RSK01` |
| Inactive rak | An active rak. The gudang floor. `RSK01`. This is how a retired rak is emptied |
| Packing area | An active rak. The gudang floor. `RSK01`. This is how returned or left-over goods go back on the shelf |
| `RSK01` | An active rak. The gudang floor. This is a damaged unit found to be fine |

`ke` is never an inactive rak, a packing area, `DLV01`, `OUT01`, `HIL01`, a toko, or a konsinyasi lokasi. Quantity reaches those through checkout, load, agreement, and the outbound orders. `HIL01` is reached only by an opname (see below).

### Lines

The screen holds up to 100 lines. A line is a barang, a `dari`, a `ke`, and a qty. The barang is chosen by id, name, or barcode scan. When a scanned barcode matches more than one barang, the screen lists them and the admin picks one; it never takes the first match.

When a barang and a `dari` are chosen, the line shows `Stock.qty` on `dari`, the open claim qty on it, and the available qty. Available is `Stock.qty` minus the open `qty_sisa` on that row, the same number putaway uses today. The qty is a whole number from 1 through available. The same barang may appear on several lines with different `dari` or `ke`.

Two shortcuts fill the lines and write nothing until Save:

- Kosongkan rak. Choose one rak. Every barang with available qty on it becomes a line with that qty, and the admin chooses one `ke` for all of them or one per line.
- From Belum di rak. Selecting rows on that screen opens Pindah barang with one line per barang, `dari` the gudang, qty the available qty, and `ke` empty.

The `ke` picker suggests the rak that last received this barang through a `BarangPindah`. The admin may choose another.

### Save

1. Lock every barang on the lines.
2. Check each line again: `dari` and `ke` are allowed by the table above and differ; the barang exists; the qty fits available on `dari` after the earlier lines of this save on that same row.
3. For each line, allocate one `BarangPindah` (`BP`) with that barang, `dari`, `ke`, and qty, and write one `StockLog` with the same barang, ends, and qty, `reference_doc` that `BP`, through `post_log`.
4. When any line moved quantity into computer stock from outside it (from a packing area, an inactive rak, or `RSK01` into the gudang or an active rak), run the waiting retry (`core/sales/reserve.py`) for those barang after the moves. A move inside computer stock, such as rak to rak, does not run it.

A save that fails any check writes nothing and shows the new quantities. Claims stay on the lokasi they name. Claimed qty does not move (see [Open questions](#open-questions)). An inactive barang may still be moved.

`BarangPindah` already exists as type `BP` with one barang, `dari`, `ke`, and `qty`, so no new document type is needed. Its description in [domain-model.md](domain-model.md) and [document-flow.md](document-flow.md) widens from "a putaway writes it" to "a move inside the warehouse writes it".

The lower half of the screen is the move history: every `BP`, newest first, filtered by barang, lokasi, user, and date.

## Belum di rak

A list of quantity sitting on the gudang floor, one row per barang with `Stock.qty` above 0 on the gudang row.

| Column | Meaning |
| --- | --- |
| Barang | Id, nama, barcode |
| Qty | `Stock.qty` on the gudang row |
| Diklaim | Open `qty_sisa` on that row |
| Tersedia | Qty minus Diklaim. What Pindah barang can move |
| Masuk sejak | `Stock.masuk_sejak` on that row |
| Umur | Now minus Masuk sejak, in days and hours |

A row is red when Umur is more than 24 hours. The list is sorted oldest first, and it can be filtered to red rows only. The menu item shows the number of red rows.

### How the arrival time is kept

`Stock` gets one new field, `masuk_sejak`, a datetime, null allowed. Every write to a stock row keeps it:

| Change to the row | `masuk_sejak` |
| --- | --- |
| Qty goes from 0, or from a missing row, to above 0 | Set to now |
| Qty goes up while it is already above 0 | Unchanged |
| Qty goes down and stays above 0 | Unchanged |
| Qty reaches 0 | Cleared |

The writers are `_change_row` and `set_stock_qty` in `core/sales/stock.py`, and the receiving increase in `core/purchasing/service.py`. A PB writes no `StockLog`, so the field is set by the stock row change itself, not by a log. The field is kept on every row. Only the gudang row is shown as Belum di rak.

This treats the floor as first in, first out: the clock starts when the floor row stops being empty and runs until it is empty again. If 10 arrive on Monday, 6 are put away, and 5 more arrive on Wednesday, the row stays red from Tuesday until the floor is cleared, because 4 of Monday's units may still be there. The screen cannot tell which units are which.

The migration fills `masuk_sejak` on every existing row with qty above 0 from that row's `update_terakhir`, at 00:00 local time.

## Stock per lokasi

A read-only view. Choose a barang to see every lokasi holding it, with qty, claimed, available, and `masuk_sejak`. Choose a lokasi to see every barang on it. It also lists quantity left on packing areas: `Stock.qty` on a packing lokasi minus the qty that `RP` rows packed there for work orders that are not loaded yet. Anything above 0 is returned or left-over stock that Pindah barang should put back on a rak.

Each row links to Pindah barang with that barang and `dari` filled.

## Cetak Barcode

Gives a barang a new barcode and prints labels for it. It is the only way to change `Barang.barcode` after registration, and it never leaves two barang with the same barcode.

### Steps

1. Choose a barang by id, name, or its current barcode. The screen shows the current barcode, the stock on the gudang floor and on each rak, and the last `BarcodeHistori` rows for this barang.
2. Enter the new barcode by scanning or typing, or press Buat otomatis.
3. The screen checks the code as it is typed and shows any barang that already has it.
4. Save.
5. The print view opens with the label count set to the barang's qty in the warehouse (gudang floor plus rak). The admin may change the count, then prints.

Printing again without a new barcode is the print button on step 1. It writes nothing, like the surat jalan print.

### Rules

| Check | Rule |
| --- | --- |
| Shape | Trimmed. 1 to 50 printable ASCII characters, no spaces. When it is 13 digits it is read as EAN-13 and the check digit must be right |
| Different | Not equal to the barang's current barcode |
| Unique | No other barang, active or inactive, has this barcode |

Buat otomatis makes an internal EAN-13 from the barang id: `20`, the 7-digit barang id, `000`, and the check digit. The `20` prefix is reserved for in-store codes and will not clash with a supplier's code. If that code is already taken (someone typed it by hand), the middle `000` counts up until a free code is found.

The save locks one fixed row so two Cetak Barcode saves run one after the other, checks uniqueness again, writes `Barang.barcode`, and writes one `BarcodeHistori` row. Locking the barang alone is not enough, because the clash is with a different barang that may not be locked. The database is MySQL in Docker and SQLite locally; a lock on one row works on both.

### Duplicates are allowed elsewhere

`Barang.barcode` is unique in the model today. This design drops that database constraint and keeps a plain index, because barang from a legacy system can arrive with codes that clash, and the system has to hold them until someone fixes them. Cetak Barcode is the step that must never create a clash. Master registration keeps rejecting a barcode that is already used (see [Open questions](#open-questions)).

When a barcode is shared, a scan cannot choose for the operator:

- Search fields that look up by barcode list every match, as `BarangPicker` already does.
- The receive screen picks the PO line whose barcode matches. When two lines match, it asks instead of taking the first.
- Pindah barang asks, as above.

### Print view

A browser print page, like the surat jalan. One label per copy: the barcode drawn as EAN-13 when it is 13 digits and Code 128 otherwise, the code in text under it, the barang id, and `nama`. Label size and printer are open.

## Barcode ganda

A list of every barcode that more than one barang has. One group per barcode, and one row per barang inside it.

| Column | Meaning |
| --- | --- |
| Barcode | The shared code |
| Barang | Id and nama |
| Aktif | `Barang.aktif` |
| Stock | Qty in the warehouse (gudang floor plus rak) |
| Terakhir datang | `tanggal_terakhir_datang` |

Inactive barang are included, because a scan still finds them. Each row has Cetak Barcode, which opens that screen with the barang chosen. Fixing one barang of a pair removes the group. The menu item shows the number of groups. Blank barcodes are not a group.

## Opname module

### Password

The Opname menu opens a password prompt. The right password unlocks the module for that browser session until 30 minutes pass with no opname request, or until logout or Kunci. The check is on the server: every `/api/opname/` endpoint refuses a session that is not unlocked, so hiding the menu is not the protection.

The password is one shared password for the module, stored hashed in `OpnameAkses`. It is set with a management command (`set_opname_password`). There is no screen to change it yet. Five wrong tries in a row lock the prompt for that user for 15 minutes.

### Tugas Opname

Assigns, for one month, the karyawan responsible for counting each lokasi.

1. Choose the month. It is stored as its first day, as `KonsinyasiPenjualan.periode` is.
2. The table lists every active rak and the gudang floor, with the karyawan assigned for that month, the karyawan's name when known, and who last changed the row and when. Filter: unassigned only.
3. Assign one by one: pick a karyawan on a row. Or select several rows and assign one karyawan to all of them. Or press Salin dari bulan lalu to copy last month's assignments onto every row that is still empty.
4. Save writes the changed rows.

One lokasi has at most one karyawan per month. One karyawan may have many lokasi. Clearing a row removes that assignment. An inactive rak keeps any assignment it already has and is shown greyed out, so a past month still reads correctly.

The karyawan id is the HRD id the admin-frontend login uses: digits only, at most 7, the same id embedded in reference documents. The name is read from the local user mirror when that karyawan has signed in before. Whether the picker can list every karyawan from HRD is open.

### CSV upload

The month is chosen on the screen and is not in the file. The file follows the master-registration file rules: UTF-8, comma, a stored file, a preview of the first 100 rows and every error, and a confirm that checks the stored file again. It uses the same stored-file mechanism (`PendingMasterFile`).

Required header: `lokasi`, `karyawan_id`.

| Column | Blank means | Check |
| --- | --- | --- |
| `lokasi` | Reject the row | An active rak, or the gudang |
| `karyawan_id` | Remove the assignment for that lokasi | Digits, at most 7 |

```csv
lokasi,karyawan_id
RAK01,0001234
RAK02,0001234
RAK03,0004567
GDG01,0004567
```

A lokasi twice in one file rejects the file. Confirm writes every row in one transaction. A lokasi not in the file keeps its assignment. Download gives the current month in the same shape, so it can be edited and uploaded again.

### Past months

A month before the current one is read only. Its assignments are the record of who was responsible for each lokasi that month.

## Opname counts (later)

Not in admin-frontend yet. Written here so the models above fit.

The karyawan assigned to a lokasi counts it, likely on a scanner. Each count is a `StockOpname` row for one barang at that lokasi, with `qty_komputer` read at count time and `qty_fisik` counted, and the new `tugas` field pointing at the `TugasOpname` it belongs to. A count on its own changes nothing, as today.

An admin reviews the counts and posts them. Posting a count with a selisih changes stock the way a short checkout already does: it sets `Stock.qty` at that lokasi to `qty_fisik` through `set_stock_qty`. A count below the open claim qty on that row cannot post until the claims are moved or cancelled. Whether posting should instead write a `StockLog` to or from `HIL01` under a new document type is open.

Checkout already shows the latest opname for a claim's lokasi as the penalty note. With Tugas Opname it can also show the karyawan assigned to that lokasi for that month.

## Other cases in the warehouse

| Case | What happens | Where |
| --- | --- | --- |
| Received, not yet on a rak | Sits on the gudang row. Red on Belum di rak after 24 hours | Belum di rak, Pindah barang |
| Rak to rak | A `BP` from one rak to the other. Computer stock unchanged | Pindah barang |
| Shelf back to floor | A `BP` from the rak to the gudang. For example while a rak is rearranged | Pindah barang |
| Retire a rak | Empty it with Kosongkan rak first. Deactivating a rak that still holds qty or open claims is refused | Pindah barang, master registration |
| Qty already on an inactive rak | Shown on Stock per lokasi. Moving it to an active rak returns it to computer stock and runs the waiting retry | Pindah barang |
| Claimed qty on a row being moved | Stays and is not movable. Only available qty moves | Pindah barang |
| Customer return after agreement | The delivery edit puts it back on the packing area named by the load log. It is outside computer stock there, and shows on Stock per lokasi until moved | Stock per lokasi, Pindah barang |
| Damaged stock found in the warehouse | See below | Pindah barang |
| Units missing at checkout | Already handled: `BR` plus a `StockOpname` that sets the row to the count | Penjualan flow |
| Units missing or found during a count | Counted against the Tugas Opname, then posted | Opname counts (later) |
| Damaged on arrival | Already handled: a `PE` with Barang Rusak | Pembelian flow |
| Two barang share a barcode | Listed on Barcode ganda. Scans ask which barang | Barcode ganda, Cetak Barcode |
| Label lost or unreadable | Print again from Cetak Barcode without changing the code | Cetak Barcode |
| Barang with no barcode | Cetak Barcode, Buat otomatis | Cetak Barcode |
| Inactive barang still in the warehouse | Can be moved, counted, and given a barcode. Not sold | All |
| Two admins move the same barang at once | `lock_barang` makes them run one after the other. The second sees the new available qty or is refused | Pindah barang |
| Moving into a rak while its count is running | Not blocked in this draft (see open questions) | Pindah barang |

### Damaged stock found in the warehouse

A unit that breaks on the shelf is moved to `RSK01` with Pindah barang. It is then outside computer stock and cannot be reserved. A unit found to be fine is moved back. Writing a unit off for good, and the accounting for it, are open. `RSK01` follows the `HIL01` pattern: a registered lokasi that the computer-stock sum leaves out by id. On the one-warehouse branch it would get its own tipe, as `HILANG` does there.

## Models

New and changed fields only. Shapes follow the conventions in [domain-model.md](domain-model.md).

### Stock (changed)

| Field | Notes |
| --- | --- |
| `masuk_sejak` | Datetime, null allowed. Set when qty goes from 0 to above 0. Cleared when qty reaches 0. |

### Barang (changed)

| Field | Notes |
| --- | --- |
| `barcode` | No longer unique. Indexed. Blank allowed. Written by master registration and by Cetak Barcode. |

### BarcodeHistori (new)

One row per barcode change made by Cetak Barcode. Not a `ReferenceDocument`: it moves no stock and nothing points at it.

| Field | Notes |
| --- | --- |
| `barang` | FK `Barang`, `PROTECT` |
| `barcode_lama` | Blank allowed. The code before the change |
| `barcode_baru` | The code after the change |
| `sumber` | `MANUAL` scanned or typed, `OTOMATIS` Buat otomatis |
| `user` | FK user |
| `waktu` | Datetime. Defaults to now |

### TugasOpname (new)

Who counts one lokasi in one month. Not a `ReferenceDocument`.

| Field | Notes |
| --- | --- |
| `periode` | Date, day 01. The month |
| `lokasi` | FK `LokasiStock`, `PROTECT`. A rak or the gudang |
| `karyawan_id` | Digits, at most 7. The HRD karyawan id |
| `diubah_oleh` | FK user. Last admin to save the row |
| `diubah` | Datetime. Last save |

Unique on `(periode, lokasi)`. The day-01 rule and the lokasi tipe are checked on save, as `KonsinyasiPenjualan.periode` is.

### StockOpname (changed)

| Field | Notes |
| --- | --- |
| `tugas` | FK `TugasOpname`, null allowed, `PROTECT`. Set on a count made under an assignment. Null on the opname a checkout writes |

### OpnameAkses (new)

One row.

| Field | Notes |
| --- | --- |
| `password_hash` | Django password hash |
| `diubah` | Datetime of the last change |

Failed tries and the unlock time are kept in the session and the cache, not in this table.

### Kunci (new)

A named row a post locks so it runs one at a time. Cetak Barcode locks `barcode`.

| Field | Notes |
| --- | --- |
| `nama` | Primary key |

### LokasiStock (data)

`RSK01` is registered before the first move to it, like `HIL01`, `DLV01`, and `OUT01`. The computer-stock sum leaves it out.

### BarangPindah (unchanged)

The model stays as it is. Its role widens from putaway to every move inside the warehouse.

## Overlap with existing work

| Existing | In | This design |
| --- | --- | --- |
| `putaway()` in `core/purchasing/service.py`, Putaway page | PR 2 | Becomes the single-line case of the Pindah barang post. The Putaway menu item becomes Pindah barang. Same `BP`, same log, same available rule |
| `lock_barang`, `post_log`, `set_stock_qty`, `open_sisa_by_row` in `core/sales/stock.py` | PR 1 | Reused as they are. `_change_row` and `set_stock_qty` also keep `masuk_sejak` |
| `_new_document` in `core/purchasing/service.py` | PR 2 | Reused for `BP`. It would move next to the posting layer so purchasing and gudang share it |
| Waiting retry in `core/sales/reserve.py` | PR 1 | Called by a move that brings quantity back into computer stock |
| `HIL01` holding bin | PR 1 | Target of a posted opname shortage only if counts post through logs (open) |
| `StockOpname` written by a short checkout | PR 1 | Unchanged. Gets an optional `tugas` |
| Putaway gudang picker | PR 2 | PR 2 is being changed to the one constant gudang. Pindah barang has no gudang picker either |
| `HILANG` tipe | `single-gudang-and-map` | Same idea as `HIL01`. `RSK01` would follow whichever the branches settle on |
| `Barang.barcode` unique, registration rejects duplicates | main | Database constraint dropped. Registration check kept |
| Receive scan takes the first PO line with the barcode | PR 2 | Must ask when more than one line matches |
| Deactivating a rak with stock is allowed | main | Refused while the rak holds qty or open claims |
| Returned goods land on the packing area | PR 1 | Shown on Stock per lokasi and put back with Pindah barang |

## Worked example

`0001234` is received: a PB of 12 on Monday at 09:00. The gudang row goes from 0 to 12, so `masuk_sejak` is Monday 09:00. A sales order then claims 4 of those on the gudang row.

On Tuesday at 10:00 Belum di rak shows the row red: qty 12, diklaim 4, tersedia 8, umur 1 day 1 hour. The admin selects it, which opens Pindah barang with one line, `dari` `GDG01`, qty 8. They choose `RAK03` and save. One `BP` and one `StockLog` `GDG01` → `RAK03` qty 8 are written. The gudang row is 4, still claimed, so it stays on Belum di rak and stays red until the picker packs those 4. `RAK03` goes from 0 to 8 and gets its own `masuk_sejak`.

The barang's supplier barcode turns out to be the same as `0001299`'s, so both show on Barcode ganda. The admin opens Cetak Barcode for `0001234` and presses Buat otomatis. The code is `2000012340000`: `20`, `0001234`, `000`, and check digit 0. No barang has it, so the save writes it and one `BarcodeHistori` row with `barcode_lama` the old code. The print view opens with 12 labels, the warehouse qty. The group is gone from Barcode ganda.

For January, the admin unlocks Opname, opens Tugas Opname, chooses January, and uploads the CSV above. Four rows are written. `RAK03` is counted by `0004567` that month.

## Open questions

The answers assumed for now are under [Decisions taken while building](#decisions-taken-while-building-2026-12).


- "More than a day" is read as more than 24 hours since the floor row stopped being empty. Another reading is "arrived before today". The first-in, first-out limit described under Belum di rak also applies.
- Should claimed qty be movable, carrying its claims to the new lokasi? This draft moves only available qty, so a picker always finds a claim where it was made.
- Should master registration also allow duplicate barcodes, or keep rejecting them? This draft keeps rejecting, so duplicates come only from a later legacy import.
- Should the barcode field on the master edit form become read only, so Cetak Barcode is the only way to change it after registration? This draft says yes.
- Barcode format for Buat otomatis (EAN-13 with prefix `20`, or Code 128 with the barang id), label size, and printer.
- Opname password: one shared module password set by a command, as here, or each admin re-entering their own HRD password? Who may change it, and should that have a screen?
- Which lokasi get a Tugas Opname: active rak and the gudang floor here. Packing areas and `RSK01` too?
- Can the karyawan picker list everyone from HRD? HRD's API today has login, me, and change password only. Without a list, the screen accepts any well-formed id and shows a name only for people who have signed in.
- Should past months be editable?
- Should moves into or out of a lokasi be blocked while its count is running?
- How a posted count moves stock: set the row directly as a short checkout does, or write a log to and from `HIL01` under a new document type. And what happens to `RSK01` stock in the end: write-off, return to supplier, or both.
- Batch and expiry are not tracked. If any barang needs them, the stock row would need a batch key.

## Decisions taken while building (2026-12)

These override the text above where they differ. Each one is a default chosen without an answer yet, and each is small to change.

- One gudang, the constant `settings.GUDANG_ID`, as purchasing already uses. `LokasiStock.gudang` stays in the model; nothing here reads it.
- `masuk_sejak` is kept in `Stock.save()` rather than in each writer, so every path that saves a stock row (the posting layer, receiving, seeding) keeps it the same way. A queryset `update()` on `Stock` would skip it; nothing does that today.
- Red means more than 24 hours since `masuk_sejak` (`UMUR_MERAH` in `core/gudang/service.py`).
- Claimed qty does not move. Only available qty moves (`Stock.qty` minus open `qty_sisa`).
- From a packing area, only the left-over qty moves: `Stock.qty` there minus what `RP` rows packed there for work orders that are not loaded yet. Packed goods waiting for their load stay put.
- `RSK01` is registered as tipe `GUDANG`, like `HIL01`, and `sellable_walk` leaves out both by id (`NOT_SELLABLE` in `core/sales/stock.py`). It is not created by a migration: register it as a stock lokasi before the first move to it. `seed_test_data` adds it.
- The Putaway page is gone; `/putaway` opens Pindah barang. The old `/api/purchasing/putaway/` endpoint still works and still writes the same `BP`, so nothing that calls it breaks. The two can be merged later.
- The barcode field on the master edit form stays editable. Master registration keeps rejecting a barcode another barang already has, on create and on edit, so the only way to get a duplicate is a direct database write or a future legacy import. The database unique constraint is dropped.
- Buat otomatis makes EAN-13 `20` + barang id + 3-digit counter + check digit. Labels are a browser print page, 60 mm wide, one label per copy, drawn in the browser without a new package (EAN-13 when the code is a valid EAN-13, Code 128 otherwise). The default label count is the qty in the warehouse.
- Printing again without a new barcode writes nothing.
- One shared Opname password, hashed in `OpnameAkses`, set with `python manage.py set_opname_password` (or `--from-env VAR`). No screen to change it. Until it is set, the Opname page says so and stays locked.
- Unlock lasts 30 idle minutes per browser session, ends on logout or Kunci opname, and five wrong tries lock that user out for 15 minutes. The try counter is in Django's cache, which is per process unless a shared cache is configured.
- Tugas Opname lists the gudang floor and every active rak. A karyawan id is digits, at most 7. The picker suggests people who have signed in to admin-frontend (their name comes from the local user mirror); any other well-formed id can be typed, and its name shows as unknown.
- Months before the current one are read only. The current and future months are editable.
- A CSV row with a blank `karyawan_id` removes that lokasi's assignment. Lokasi not in the file keep theirs.
- Deactivating a rak that still holds qty is refused on the master edit form.
- The receive screen refuses to guess when a scanned barcode matches two PO lines, and asks for the barang id instead.
- Opname counts and posting them are not built. `StockOpname.tugas` exists so they can link to an assignment later.

## Code

The backend is `backend/core/gudang/` under `/api/gudang/` (Pindah barang, Belum di rak, Stock per lokasi, Cetak Barcode, Barcode ganda) and `backend/core/opname/` under `/api/opname/` (password and Tugas Opname). Models are `backend/core/models/gudang.py`, plus `Stock.masuk_sejak` and `StockOpname.tugas`. The migration is `0005_gudang_flow`. The screens are `admin-frontend/src/gudang/` and `admin-frontend/src/opname/`. Tests are `backend/core/test_gudang.py`.
