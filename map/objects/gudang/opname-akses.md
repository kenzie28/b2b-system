---
type: object
cluster: gudang
universe: live
status: verified
verified: 2026-12-17 PENDING
entity: backend/core/models/gudang.py:111
description: The one Opname module password (hashed); unlock is per session with a lockout
---

# OpnameAkses

The password that opens the Opname module. Code: `OpnameAkses`.

## Why this shape

Opname duties are sensitive, so on top of sign-in the module needs a shared password, set on System Controls by the system admin, or with `manage.py set_opname_password`. Any password will do, however short (owner, 2026-12-18: no minimum length); it only may not be empty, and System Controls asks for it twice. Unlocking marks the session; repeated failures lock the user out for a while (counted in the cache). Every opname view of the admin app checks the unlock. The warehouse app's count does not ask for it: the worker's Tugas Opname is the gate there (owner, 2026-12-17).

## Shape

- password_hash, diubah. `backend/core/models/gudang.py:111`
- Rule on System Controls: not empty, typed the same twice. `backend/core/system/views.py:241`
- `set_password`, `unlock` (fail count, lockout), `is_unlocked`. `backend/core/opname/service.py:39`, `backend/core/opname/service.py:61`, `backend/core/opname/service.py:89`
- `opname_api` gate. `backend/core/opname/views.py:36`
- Command. `backend/core/management/commands/set_opname_password.py`

## Connected to

- **owns:** none
- **owned-by:** none
- **joins:** [hrd-session](../platform/hrd-session.md) (the unlock lives in the session)
- **looks-like-but-is-not:** a user password; it is one shared secret

## If you change this

- **Hits:** `OpnameGate.tsx`; every `/api/opname/` view
- **Does not hit:** HRD credentials

## Surfaces

| Surface | Role |
|---|---|
| Opname gate screen | unlock / lock |
| `set_opname_password` command | writes |
| System Controls | writes |

## See

- Source: [service.py](../../../backend/core/opname/service.py)
