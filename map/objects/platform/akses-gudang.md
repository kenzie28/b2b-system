---
type: object
cluster: platform
universe: live
status: verified
verified: 2026-12-18 PENDING
entity: backend/core/models/system.py:28
description: Karyawan allowed to sign in to the warehouse app (phones), and which of Picker / Checker / Retur each may use; kept on System Controls by the system admin; separate from AksesB2B
---

# AksesGudang

Who may sign in to the warehouse app (`warehouse-frontend`), and which of its Picker, Checker and Retur modules each person may use. Code: `AksesGudang`. Admin: System → System Controls → "Employees Allowed To Use The Warehouse App".

## Why this shape

**A list of its own, edited only by the system admin (owner, 2026-12-17: "Only 0000003").** Warehouse workers are not admin users, so being on [AksesB2B](akses-b2b.md) must not let them into the warehouse app, nor the other way round. The system admin (`settings.SYSTEM_ADMIN_ID`, default `0000003`) may always use both apps. The env allowlist (`B2B_LOGIN_ALLOWLIST`) does not open the warehouse app.

**One session, two apps.** A browser session records which apps it signed in to (`aplikasi`: admin, gudang). The admin API needs `admin`, the warehouse API `gudang`, so a warehouse sign-in never opens the admin API. Signing in to the second app as the same person adds it to the session; as another person, Django starts a new session. `/api/warehouse/auth/me/` checks the list again on every load: someone taken off it loses the warehouse app only, and the admin app stays signed in. A session from before this change (HRD token, no `aplikasi`) counts as admin.

**Picker and Checker are ticks on the same row (owner, 2026-12-18: the system admin controls who may pick and who may check, out of the people who can sign in to the warehouse app).** Ticks on the row rather than lists of their own, so nobody can hold a module without being able to sign in. A new row starts with neither ticked. Rows from before the change got both, so nobody lost a module at the upgrade. The system admin may always use both.

**Retur is a third tick (owner, 2026-12-18: "There is no Retur Masuk, on the warehouse app frontend just call it 'Retur' and make another AksesGudang tick for this").** It opens the warehouse app's [Retur](../../processes/retur-customer.md) count. A new row starts without it, and existing rows got it off at the upgrade (migration `0017_retur`), since nobody counted retur before. The system admin may always use it. Opname has no tick: [Tugas Opname](../gudang/tugas-opname.md) decides who counts which rak, so a listed worker with no ticks can still count.

**Checked on every call, refused without signing out.** `/api/warehouse/auth/me/` returns `picker`, `checker` and `retur`, and Home shows only those tiles. Every Picker, Checker and Retur endpoint checks the tick again, so a change applies at the worker's next tap. A refusal is 403 with `code: no_module_access`, which the app shows as a message; the app's other 403s mean the warehouse sign-in has ended and sign the worker out.

**A CSV fills the list (owner, 2026-12-18: columns `id_karyawan`, `picker`, `checker`; the ticks are TRUE / FALSE and the id is 7 digits).** The `retur` column came later and may be left out (blank or missing reads FALSE), so files made before it still upload (decided here, not asked of the owner). The file is read, not saved: its people go into the list on the page, and Save List saves the list as for any edit. So the one save and its checks stay the only writer, and the admin sees names from HRD before saving. Decided here, not asked of the owner: a new id is added and one already listed takes the file's ticks, nobody is taken off (like pasting ids); keterangan is not a column (a new row's is empty, a listed row keeps its own); TRUE / FALSE in any case, nothing else; an id that lost its leading zeros in a spreadsheet is refused, not padded; any error refuses the whole file.

**A work order already taken stays with its worker when their tick is removed** (decision 2026-12-18, not asked of the owner). They can no longer finish it on the phone, and there is no admin release yet; the same holds for someone taken off the list.

## Shape

- karyawan_id PK (7 digits), keterangan, `picker`, `checker`, `retur` (all off for a new row), ditambah_oleh, ditambah. `backend/core/models/system.py:28`
- Which modules: `WAREHOUSE_MODUL`, `warehouse_modul` (the system admin: all), sent in the warehouse `me` payload by `_user_payload`. `backend/core/access.py:14`, `backend/core/access.py:35`, `backend/core/views.py:38`
- The tick on Picker / Checker / Retur views: `warehouse_api(methods, modul)` → `_needs_modul` (403, `no_module_access`). `backend/core/warehouse/views.py:43`, `backend/core/warehouse/views.py:33`
- Sign-in rule per app: `is_allowed`. `backend/core/access.py:21`
- Session apps and the per-app permission: `SESSION_APLIKASI`, `session_apps`, `HasChangedPassword` (admin), `WarehouseHasChangedPassword` (gudang). `backend/core/permissions.py:8`, `backend/core/permissions.py:19`, `backend/core/permissions.py:27`, `backend/core/permissions.py:49`
- Warehouse sign-in: `warehouse_login_view`, `warehouse_me`. `backend/core/views.py:153`, `backend/core/views.py:205`
- API (system admin only): `akses_gudang` GET / PUT replaces the list with its ticks (`_replace_rows` with `flags`; only `true` ticks). `backend/core/system/views.py:126`, `backend/core/system/views.py:191`
- CSV (system admin only): `akses_gudang_csv` reads the file into rows and writes nothing (`_gudang_csv_rows`, columns `GUDANG_CSV`, `retur` not required); `akses_gudang_template`. The page merges the rows into the list: `addFromCsv`, `ListCsvModal`, `AKSES_GUDANG_EXAMPLE`. `backend/core/system/views.py:147`, `backend/core/system/views.py:162`, `backend/core/system/views.py:24`, `backend/core/system/views.py:142`, `admin-frontend/src/system/SystemControlsPage.tsx:171`, `admin-frontend/src/system/ListCsvModal.tsx`, `admin-frontend/src/system/csvExamples.ts`
- Tests: `AksesGudangControlsTests` (ticks, CSV), `test_warehouse_list_csv_without_retur_column`. `backend/core/tests/test_warehouse.py:348`, `backend/core/tests/test_warehouse.py:398`, `backend/core/tests/test_retur.py`
- App: Home's tiles and App's routing read `user.picker` / `user.checker` / `user.retur`; `isSignedOut` lets `no_module_access` through. `warehouse-frontend/src/screens/Home.tsx`, `warehouse-frontend/src/App.tsx`, `warehouse-frontend/src/api.ts`
- Migrations `0011_akses_gudang`, `0015_akses_gudang_modul`, `0017_retur` (the `retur` tick).

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [hrd-session](hrd-session.md)
- **looks-like-but-is-not:** [AksesB2B](akses-b2b.md) (the admin app's list); [OpnameAkses](../gudang/opname-akses.md) (the opname password)

## If you change this

- **Hits:** warehouse sign-in and `/api/warehouse/auth/me/`; every `/api/warehouse/` endpoint (Picker, Checker and Retur also read the ticks); the app's Home and `isSignedOut`; `SystemControlsPage.tsx` (the Picker / Checker / Retur columns, Upload CSV); `ListCsvModal.tsx` and `AKSES_GUDANG_EXAMPLE` (the CSV columns); `seed-test.py` (0000011 Picker and Retur, 0000012 all three)
- **Does not hit:** HRD credentials; the admin app's list

## Surfaces

| Surface | Role |
|---|---|
| System Controls | read / write (system admin only), by hand or from a CSV |
| Warehouse app sign-in | reads |
| Warehouse app Home, Picker, Checker, Retur | reads the ticks |

## See

- Process: [sign-in](../../processes/sign-in.md), [system-controls](../../processes/system-controls.md), [picker](../../processes/picker.md), [checker](../../processes/checker.md)
- Source: [system/views.py](../../../backend/core/system/views.py), [warehouse/views.py](../../../backend/core/warehouse/views.py)
