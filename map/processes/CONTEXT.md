# Processes

Flows that actually run today, one card each. The list is generated: [_index.md](_index.md). A flow that was only planned in the old spec (`git show 07c6a30:docs/gudang-flow.md`, `penjualan-flow.md`) gets a card once it is built. On 2026-12-17 the Surat Jalan was built as part of the [checker](checker.md), and opname counting as [opname](opname.md).

| Area | Cards |
|---|---|
| platform | sign-in, master-registration, seed-test-data, system-controls |
| Pembelian | pembelian; retur-pembelian (PR, posted directly) |
| Penjualan | order-csv-intake (allocates) → picker → checker (warehouse app) → fulfillment; pending-reserve (admin holds stock for PENDING orders); pending-release (runs inside other posts); konsinyasi-penjualan |
| Retur | retur-customer (admin enters SR / OR / KR / TR → warehouse app's Retur counts it; shares a cap with fulfillment's Delivery Edit) |
| Gudang / Opname | pindah-barang, cetak-barcode, tugas-opname → opname (warehouse app; can decide orders again) |
