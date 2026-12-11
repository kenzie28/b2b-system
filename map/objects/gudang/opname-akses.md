---
type: object
cluster: gudang
universe: live
status: verified
verified: 2026-12-11 de84361
entity: backend/core/models/gudang.py:77
description: The one Opname module password (hashed); unlock is per session with a lockout
---

# OpnameAkses

The password that opens the Opname module. Code: `OpnameAkses`.

## Why this shape

Opname duties are sensitive, so on top of sign-in the module needs a shared password, set on System Controls by the system admin, or with `manage.py set_opname_password`. Unlocking marks the session; repeated failures lock the user out for a while (counted in the cache). Every opname view checks the unlock.

## Shape

- password_hash, diubah. `backend/core/models/gudang.py:77`
- `set_password`, `unlock` (fail count, lockout), `is_unlocked`. `backend/core/opname/service.py:36`, `backend/core/opname/service.py:58`, `backend/core/opname/service.py:86`
- `opname_api` gate. `backend/core/opname/views.py:32`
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
