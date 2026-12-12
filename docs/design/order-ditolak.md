# Design: OrderDitolak, PENDING, and allocation when an order is created (Penjualan)

Status: approved and implemented (2026-12-12). The "Points to confirm in review" were taken as written.

## Context

Today an outbound order (SO / KO / TO / OO) is created from a CSV in state **ENTERED**. Nothing is checked against stock until someone runs the **Stock check** (`backend/core/sales/reserve.py:build_plan` / `post_stock_check`). Lines that cannot ship are then silently dropped (REMOVE), or the order waits (WAIT / HOLD, `min_qty_ditunggu`). Nothing records what the customer asked for that we could not fill.

Owner decisions (2026-12-12):

- Every incoming XO is decided **when it is created**. ENTERED goes away. An order goes either straight to **Proses Gudang** with its allocation done, or to **PENDING** (below).
- `min_qty_ditunggu` **stays**. On an order with `min_qty_ditunggu = true` where some line has `qty_komputer < min_qty_diminta`, the whole order goes to **PENDING**: nothing is allocated, rejected or claimed.
- PENDING orders are re-checked **automatically whenever stock goes up**: a PB received against a PO, an Opname that finds stock, and every other post that adds available stock. When every line is covered, the order is allocated and goes straight to Proses Gudang.
- A PENDING order can be **cancelled**. The admin can do nothing else to it.
- On an order with `min_qty_ditunggu = false`, a line whose computer stock is 0, or below `min_qty`, is **rejected automatically**. It still becomes an order detail, with `qty_alokasi = 0`, so the order keeps every line the customer asked for.
- Every shortfall, whether a whole line or part of one, is kept in a new **OrderDitolak** document with **OrderDitolakDetail** lines. OrderDitolak links to the order it came from, and the user can review it.
- Order detail fields: `qty` → `qty_diminta`, `min_qty` → `min_qty_diminta`; new `qty_komputer` (a snapshot of unreserved stock at allocation) and `qty_alokasi = min(qty_komputer, qty_diminta)`.
- Stock is **claimed in the same transaction as the allocation**: at confirm, or when a PENDING order is released.
- If every line of an order is rejected, the order is still created with all its lines at `qty_alokasi = 0`. It has no WO, and OrderDitolak links to it.
- Outgoing XOs only. PurchaseOrder and its details are not changed.

## Terms

- **Lokasi available stock** (`lokasi_available_stock()`, today `sellable_walk()` in `backend/core/sales/stock.py:114`, renamed in this change): the ordered list of lokasi that stock can be sold from. It is every active rak in id order, then the gudang floor (LANTAI `GDG01`) if active. Packing, DLV01, OUT01, inactive rak, and Barang Rusak / Hilang are not on it. It is used twice:
  - *counting*: computer stock = qty on these lokasi − open claims;
  - *claiming*: `take_slices()` takes from the first rak first, then the next, and the floor last. For example, an allocation of 8 can become an SR of 5 on RAK01 plus 3 on GDG01.
- **Allocation**: writing `qty_komputer` / `qty_alokasi` on every line, the OrderDitolak if any line has a selisih, and the WO with its SR claims. It happens once per order: at confirm, or when a PENDING order is released.

## The rule

`qty_komputer` = `computer_stock()` (`backend/core/sales/stock.py:152`). That is stock on the `lokasi_available_stock()` lokasi minus open claims (SR sisa), so it is already **unreserved** stock. It is read under barang locks.

### Step 1, per order: PENDING or allocate

| Order                                                                        | Result                                                  |
| ---------------------------------------------------------------------------- | ------------------------------------------------------- |
| SO / KO / TO, `min_qty_ditunggu = true`, some line `qty_komputer < min_qty_diminta` | **PENDING**: lines stored, `qty_komputer` / `qty_alokasi` NULL, no OD, no WO |
| anything else                                                                | allocate with step 2                                    |

### Step 2, per line, when allocating

| Order type      | Line rejected when                                                          | Otherwise                                      |
| --------------- | --------------------------------------------------------------------------- | ---------------------------------------------- |
| SO, KO, TO      | `qty_komputer == 0` or `qty_komputer < min_qty_diminta` → `qty_alokasi = 0` | `qty_alokasi = min(qty_komputer, qty_diminta)` |
| OO (no min qty) | `qty_komputer == 0` → `qty_alokasi = 0`                                     | `qty_alokasi = min(qty_komputer, qty_diminta)` |

- **Rejected line**: an order detail with the snapshot and `qty_alokasi = 0`, plus one OrderDitolakDetail with `qty_ditolak = qty_diminta`. It gets no WO line and no claim.
- **Accepted, short** (`qty_alokasi < qty_diminta`): an order detail with the snapshot, plus one OrderDitolakDetail with `qty_ditolak = qty_diminta − qty_alokasi`.
- **Accepted, full**: an order detail only.
- Every line in the CSV becomes an order detail, so once allocated, `qty_diminta − qty_alokasi` on the order detail always equals the OrderDitolakDetail's `qty_ditolak` (0 when there is none).
- An order gets **at most one** OrderDitolak, and only when at least one line has a selisih.
- On a `min_qty_ditunggu` order that reaches step 2, every line already meets its min. Such an order can only get `STOCK_KURANG`, or `STOCK_KOSONG` on a line with min 0 and stock 0, never `DI_BAWAH_MIN_QTY`.

This keeps today's SHIP / REMOVE / WAIT decision from `_line_result` (`reserve.py:38`): WAIT becomes PENDING. The "promised" qty, which the user could edit in the stock check, is replaced by the automatic `qty_alokasi`.

## Data model (`backend/core/models/documents.py`)

### Order details: SalesOrderDetail, KonsinyasiOrderDetail, TransferOrderDetail, OnlineOrderDetail

| Field          | Change                                                     |
| -------------- | ---------------------------------------------------------- |
| `qty`          | renamed `qty_diminta` (RenameField, so data is kept)       |
| `min_qty`      | renamed `min_qty_diminta` (SO / KO / TO only)              |
| `qty_komputer` | new, int ≥ 0, **NULL while PENDING**                       |
| `qty_alokasi`  | new, int ≥ 0 (0 = line rejected), **NULL while PENDING**   |

New check constraints:

- `qty_komputer` and `qty_alokasi` are both NULL or both set;
- `0 ≤ qty_alokasi ≤ qty_diminta`;
- `qty_alokasi ≤ qty_komputer`;
- on customer kinds, `qty_alokasi = 0 OR qty_alokasi ≥ min_qty_diminta`.

They use the existing helpers in `core/validators.py` and `models.CheckConstraint`.

### Order headers (`OutboundOrder`: SO / KO / TO)

| Field              | Change                                            |
| ------------------ | ------------------------------------------------- |
| `min_qty_ditunggu` | **kept** as today                                 |
| `batal`            | new, bool, default false. Set only by cancelling a PENDING order |

### New: OrderDitolak (`DocumentHeader`, document type `OD`)

| Field     | Notes                                                                                           |
| --------- | ----------------------------------------------------------------------------------------------- |
| `dokumen` | `document_pk('order_ditolak')`, id `A80OD…` from `ReferenceDocument.buat('OD', user)`           |
| `order`   | OneToOne → `ReferenceDocument`, checked with `_validate_order_link` (must be SO / KO / TO / OO) |
| `tanggal` | the date of the allocation (the confirm, or the release from PENDING)                           |

Add `ORDER_DITOLAK = 'OD', 'Order Ditolak'` to `ReferenceDocument.DocumentType`. A migration alters the choices.

### New: OrderDitolakDetail

| Field                                                                                       | Notes                                                                                               |
| ------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| `order_ditolak`                                                                             | FK, `related_name='details'`                                                                        |
| `barang`                                                                                    | FK Barang, unique per OrderDitolak                                                                  |
| `qty_diminta`, `min_qty_diminta` (null on OO), `qty_komputer`, `qty_alokasi`, `qty_ditolak` | snapshot; `qty_ditolak = qty_diminta − qty_alokasi > 0` (constraint)                                |
| `alasan`                                                                                    | `STOCK_KOSONG` (komputer 0) · `DI_BAWAH_MIN_QTY` (komputer < min) · `STOCK_KURANG` (accepted short) |

Prices are not copied here. Every line has an order detail, which keeps its `msrp` / `diskon` / `hrg_jual` / `diskon_nominal`.

## Flow 1: CSV confirm

The existing `confirm_orders` (`backend/core/sales/csv_import.py:150`) becomes, inside one `transaction.atomic()`:

1. Parse and group as today (`_group_orders`, `parse_header`, `parse_line`). Customer-inactive and KO-without-konsinyasi-lokasi stay **file errors**, so nothing is written.
2. `lock_barang(every barang in the file)` once, then `walk = lokasi_available_stock()`.
3. For each order **in file order** (grup order):
   - `computer_stock(order barang, walk)`, read again for each order, so earlier orders in the same file draw stock down first.
   - `insert_order` writes the header and **every** line.
   - Step 1: if the order is PENDING, stop here for this order. It claims nothing, so later orders in the file do not see it.
   - Otherwise `allocate(order, stock, user, walk)`, one shared function (also used by Flow 2):
     - write `qty_komputer` / `qty_alokasi` on each line;
     - write OrderDitolak + details if any line has a selisih;
     - if any line has `qty_alokasi > 0`, `create_work_order(order.dokumen, {barang: qty_alokasi for lines with qty_alokasi > 0}, user, walk)` (`reserve.py:208`) writes the WO and the SR claims. So `WorkOrderDetail.qty_diminta = qty_alokasi`, and lines at 0 get no WO line.
4. Return the created order ids, which are PENDING, and the OD ids.

**Preview** (`inspect_orders`): also runs the rule read-only and shows, per order, PENDING or allocate; and per line, `qty_komputer` / `qty_alokasi` / `qty_ditolak` / alasan. A note says confirm recalculates. A difference at confirm is **not** a 409: the owner wants this automatic, and the OD records what actually happened.

## Flow 2: Releasing PENDING orders when stock goes up

This builds on today's waiting retry (`waiting_candidates` / `run_waiting_retry`, `reserve.py:282` / `:314`), renamed `pending_candidates` / `release_pending`.

1. **Before** a post increases stock, collect the PENDING orders (not batal, no WO, lines NULL) that have a line on one of the barang going up.
2. **After** the increase, in the same transaction and under the same barang locks, go through the candidates **oldest first** (`tanggal`, then id). For each, read `computer_stock` again, so an earlier order takes the stock first. If every line has `qty_komputer ≥ min_qty_diminta`, call `allocate(...)` (Flow 1, step 3). The order is now Proses Gudang, with an OD if any line is short. Otherwise it stays PENDING.
3. The post's response lists the work orders created, as today (`work_orders_created`).

Triggers. "Whenever stock goes up" means whenever `computer_stock` rises for a barang:

| Trigger                                                  | Where                                                    | Today |
| -------------------------------------------------------- | -------------------------------------------------------- | ----- |
| PB received against a PO; PE that increases qty          | `backend/core/purchasing/service.py:488`                 | wired |
| **Opname that finds stock** (`qty_fisik > qty_komputer`) | the opname count post                                    | **new**. Opname count screens are not built yet (map: "Not built: opname counting screens"). This design requires the release hook there when they are built |
| WO cancel (claims released)                              | `backend/core/sales/fulfillment.py:211`                  | wired |
| Agreement, Salah Kirim returns to the lantai             | `fulfillment.py:699`                                     | wired |
| Delivery edit after close, Salah Kirim returns           | `fulfillment.py:942`                                     | wired |
| Pindah barang into an available lokasi                   | `backend/core/gudang/service.py:186`                     | wired |
| Barang Rusak / Hilang kembali                              | `backend/core/gudang/writeoff.py:121`                    | wired |

The candidate filter changes from "`min_qty_ditunggu`, no WO, some line below min now" to "PENDING".

### Cancelling a PENDING order

- `POST /api/sales/orders/<pk>/cancel/` is allowed only in PENDING. It sets `batal = true`; the lines stay NULL; no OD and no WO are written.
- State becomes **BATAL**. Nothing else is allowed on a PENDING order: no edit, no delete, no `jenis_alamat` change, no manual stock check.

## States (`backend/core/sales/state.py`)

| Old                                         | New                                                    |
| ------------------------------------------- | ------------------------------------------------------ |
| ENTERED                                     | removed                                                |
| WAITING                                     | **PENDING** (no WO, not batal, lines not allocated)    |
| BLOCKED                                     | removed. A blocked order stays PENDING                 |
| PICKING (WO exists, not checked out)        | **PROSES_GUDANG**, label "Proses Gudang"               |
| READY, IN_DELIVERY, CLOSED                  | unchanged                                              |
| (new case) allocated, every line at 0       | CLOSED, no WO                                          |
| (new) cancelled while PENDING               | **BATAL**                                              |

`pre_work_order_state` becomes: batal → BATAL; lines NULL → PENDING; allocated with no WO → CLOSED. The order list filters gain PENDING and BATAL and lose ENTERED / WAITING / BLOCKED.

## Removed

- The manual Stock check: `build_plan`, `preview_stock_check`, `post_stock_check`, `_line_result` (its rule moves into `allocate`), HOLD; views `stock_check_preview` / `stock_check_post` and their URLs; the stock-check panel in `OrderDetailPage.tsx`.
- Purchase orders for short lines: `_create_purchase_orders` and the `SALES_CREATE_PURCHASE_ORDERS` setting (off by default today). PurchaseOrder itself is untouched.
- Order edit and delete (`update_order`, `delete_order`, `OrderFormPage.tsx` line editing). A PENDING order can only be cancelled. An allocated order has its WO, or is closed. `update_jenis_alamat` stays for Proses Gudang orders only, and unwanted lines are cancelled on the WO as today.

## API and UI

- `GET /api/sales/order-ditolak/` (paginated; filter by type, customer / online store, tanggal range, order id) and `GET /api/sales/order-ditolak/<pk>/`, in `sales/views.py` / `sales/urls.py`, with a new `sales/ditolak.py` for serialise and load. Read-only.
- `POST /api/sales/orders/<pk>/cancel/` for PENDING orders.
- Sidebar Penjualan → **Order Ditolak**: a list page and a detail page (header, link to the order, lines with diminta / min / komputer / alokasi / ditolak / alasan). New `admin-frontend/src/sales/OrderDitolakPages.tsx`, plus a route in `App.tsx`.
- Order detail page:
  - line columns become qty diminta / min qty diminta / qty komputer / qty alokasi, with a link to its OrderDitolak when there is one;
  - on a PENDING order, it shows the live computer stock per line (read-only, not stored) so the admin can see what it is waiting for, and a **Cancel** button. There are no other actions.
- CSV format: columns `qty` → `qty_diminta`, `min_qty` → `min_qty_diminta`; `min_qty_ditunggu` stays (`KINDS`, `REQUIRED_HEADER`, `csvExamples.ts`, template).
- Faktur (`fulfillment.py:faktur_csv`): reads `order_line.qty_diminta`. OO `diskon_nominal` is still prorated over the requested qty (`qty_diminta`).

## Migration

1. RenameField on the four detail models. AddField `qty_komputer` and `qty_alokasi` (nullable) and `OutboundOrder.batal` (default false).
2. Data migration for existing rows:
   - the order has a WO and this line is on it: `qty_alokasi = qty_komputer = that line's qty_diminta`;
   - it has a WO but not this line (removed at the stock check): `qty_alokasi = qty_komputer = 0`;
   - no WO: leave NULL, so the order becomes PENDING and is released at the next stock increase.

   Then add the constraints. No deployment exists yet (map, 2026-12-09), and `./seed-test.py` rebuilds SQLite, so the backfill only has to be valid, not exact.
3. Create OrderDitolak, OrderDitolakDetail and the `OD` choice.

## Critical files

- Rename `sellable_walk()` → `lokasi_available_stock()` in `backend/core/sales/stock.py` and every caller (`reserve.py`, `fulfillment.py`), plus the map cards that cite it (`lokasi-stock`, `konsinyasi-lokasi`, `stock-check`)
- `backend/core/models/documents.py`, `models/__init__.py`, a new migration
- `backend/core/sales/csv_import.py` (confirm and preview); `orders.py` (KINDS, parse, insert, serialise; remove edit/delete; add cancel); `reserve.py` (`allocate`, `pending_candidates`, `release_pending`; remove the stock check and the PO plan); `state.py`; `fulfillment.py`; a new `ditolak.py`; `views.py`; `urls.py`
- Release call sites (renamed calls): `purchasing/service.py`, `gudang/service.py`, `gudang/writeoff.py`, `sales/fulfillment.py`; the opname count post when it is built
- `admin-frontend/src/sales/{api.ts, OrderDetailPage.tsx, OrderListPage.tsx, OrderFormPage.tsx, csvExamples.ts, SalesCsvModal.tsx}`, a new `OrderDitolakPages.tsx`, `App.tsx`
- `backend/core/management/commands/seed_test_data.py`, `seed-test.py`: orders in every new state (PENDING, Proses Gudang, CLOSED fully rejected, BATAL), ODs of each alasan
- Map (same change, per AGENTS.md):
  - a new `map/objects/outbound/order-ditolak.md`;
  - update `outbound-orders`, `online-order`, `work-order`, `order-csv-intake` (it now allocates) and `fulfillment`;
  - rename `waiting-retry` → `pending-release`, add the Opname trigger;
  - retire `stock-check`;
  - `effects/CONTEXT.md` rows; the glossary in `map/AGENTS.md` (OD, PENDING, Proses Gudang, BATAL); `seed-test-data`; `stock-opname` (it must call the release hook).

## Verification

- `backend/core/test_sales.py`: replace the stock-check tests with confirm-time cases:
  - full allocation
  - partial (detail, plus OD `STOCK_KURANG`)
  - below min without ditunggu (detail with `qty_alokasi = 0`, no WO line, OD `DI_BAWAH_MIN_QTY`)
  - stock 0 with min 0 (`STOCK_KOSONG`)
  - every line rejected (all details at `qty_alokasi = 0`, CLOSED, OD linked, no WO)
  - **below min with ditunggu → PENDING** (lines NULL, no OD, no WO, no claims)
  - two orders in one file share stock in file order, and a PENDING order in the file does not consume stock
  - existing SR claims are excluded from `qty_komputer`
  - OO rules
  - SR qty equals `qty_alokasi`
  - the preview matches confirm when stock is unchanged
  - constraints reject `qty_alokasi > qty_komputer`
- Release tests, replacing the waiting-retry tests:
  - a PB receipt releases a PENDING order to Proses Gudang (WO, claims, OD for short lines);
  - not enough stock keeps it PENDING;
  - two PENDING orders compete and the oldest wins;
  - each wired trigger in the table releases;
  - a batal order is never released;
  - cancel is refused outside PENDING;
  - edit / delete / jenis_alamat are refused on PENDING.
- Update `test_gudang.py`, `test_purchasing.py` and `test_seed.py` where they assert waiting or retry behaviour or `min_qty`.
- `./test.sh --check` (Django tests and admin typecheck), `python -I map/_tools/links.py`.
- `./seed-test.py && ./dev.sh`, two checks:
  1. Upload an SO CSV with a full line, a short line and a zero-stock line. The order lands in Proses Gudang with a WO, and Order Ditolak lists the two shortfalls and links back.
  2. Upload a ditunggu SO short of min. It shows PENDING. Receive a PB for that barang, and the order moves to Proses Gudang.

## Points to confirm in review

1. PENDING applies only to SO / KO / TO with `min_qty_ditunggu = true`. Without the flag, below-min lines are rejected (OD) as before. OO has no min qty and never waits.
2. A PENDING order is released only when **every** line meets its min, all-or-nothing as today. Release is oldest-first.
3. New incoming orders are allocated straight away, even if an older PENDING order is waiting for the same barang. PENDING orders get stock only when stock goes up.
4. Opname: there is no opname post that increases stock today. The release hook goes into the opname count post when it is built.
5. Cancelling a PENDING order sets `batal` (state BATAL) and writes **no** OrderDitolak.
6. PICKING is renamed **Proses Gudang**. BLOCKED is dropped, so a blocked order just stays PENDING.
7. Removing the manual stock check and the PO-for-shortage plan.
8. The CSV column rename (`qty_diminta`, `min_qty_diminta`) changes the format the source systems upload.
9. OrderDitolak is review-only, with no "reviewed" flag or action. Say if you want one.
10. Document code `OD`.
