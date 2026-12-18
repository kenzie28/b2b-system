# Objects

One card per noun. Open the cluster's `_index.md` first; it is generated.

| Cluster | Holds |
|---|---|
| [masters](masters/_index.md) | partners and their PIC, barang and its Kemasan, lokasi stock, lokasi customer, konsinyasi lokasi, online stores, shared base classes |
| [documents](documents/_index.md) | `ReferenceDocument` and the header base classes every document shares |
| [inbound](inbound/_index.md) | Pembelian: PO, PB, PE, Saran Purchase Order |
| [outbound](outbound/_index.md) | Penjualan: SO/KO/TO, OO, Order Ditolak, WO, Surat Jalan, DE, KP |
| [retur](retur/_index.md) | goods coming back from a customer (SR, OR, KR, TR) and going back to a supplier (PR) |
| [stock](stock/_index.md) | stock rows, reservasi (claims), Pindah barang, Barang Rusak / Hilang, opname, the log |
| [gudang](gudang/_index.md) | warehouse and Opname module tables: locks, barcode history, the Denah Gudang floor plan (in blok), Tugas Opname and the tries of its count, the Opname password |
| [platform](platform/_index.md) | sign-in session, who may use each app (admin, warehouse), API key, registration registry, pending CSV |

Detail lines (`*Detail`) live on their header's card. SO, KO and TO share one card (`outbound-orders.md`), SR, OR, KR and TR share one (`customer-retur.md`), and BR and BH (Barang Rusak, Barang Hilang) share one (`barang-rusak-hilang.md`): each group shares a base class or a quantity rule, so it is always edited together.
