# Objects

One card per noun. Open the cluster's `_index.md` first; it is generated.

| Cluster | Holds | Universe |
|---|---|---|
| [masters](masters/_index.md) | partners, barang, lokasi, online stores, shared base classes | live |
| [documents](documents/_index.md) | `ReferenceDocument` and the header base classes every document shares | schema-only |
| [inbound](inbound/_index.md) | PO, PB, PE | schema-only |
| [outbound](outbound/_index.md) | SO/KO/TO, OO, KP, WO, DE | schema-only |
| [stock](stock/_index.md) | stock rows, claims, moves, opname, the log | schema-only |
| [platform](platform/_index.md) | auth, API key, registration registry, pending CSV | live |

Detail lines (`*Detail`) live on their header's card. SO, KO and TO share one card (`outbound-orders.md`), and SR, BR and RP share one (`reservasi.md`): each group shares a base class or a quantity rule, so it is always edited together.
