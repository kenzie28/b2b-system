# Processes

Flows that actually run today, one card each. The list is generated: [_index.md](_index.md). A flow that was only planned in the old spec (opname counting, surat jalan; `git show 07c6a30:docs/gudang-flow.md`, `penjualan-flow.md`) gets a card once it is built.

| Area | Cards |
|---|---|
| platform | sign-in, master-registration, seed-test-data, system-controls |
| Pembelian | pembelian |
| Penjualan | order-csv-intake (allocates) → fulfillment; pending-reserve (admin holds stock for PENDING orders); pending-release (runs inside other posts); konsinyasi-penjualan |
| Gudang / Opname | pindah-barang, cetak-barcode, tugas-opname |
