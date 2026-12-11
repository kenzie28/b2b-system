---
type: process
status: verified
verified: 2026-12-12 93ddb18
universe: live
description: After any post that adds sellable stock (receipt, cancel, agreement or delivery-edit returns, Pindah barang, Rusak / Lost kembali), give WAITING orders that are now covered a work order, oldest first
consumes: [../objects/outbound/outbound-orders.md, ../objects/stock/stock.md]
produces: [../objects/outbound/work-order.md, ../objects/stock/reservasi.md]
---

# Waiting retry

Releases waiting orders automatically when stock arrives. Not a screen: it runs inside other posts.

## Input → Movement → Output

Before a post adds sellable stock, it collects WAITING orders (`min_qty_ditunggu`, no WO, some line below `min_qty`) touching those barang. After the increase, each candidate, oldest `tanggal` first, gets a WO if every line now meets `min_qty` and the customer, barang and (for KO) [KonsinyasiLokasi](../objects/masters/konsinyasi-lokasi.md) are active. Promised qty is `min(qty, stock)`.

## Why this shape

Candidates are collected before the increase so only orders that were short are retried. Ordering by tanggal means the earliest order takes the stock first.

## Steps

1. `waiting_candidates`. `backend/core/sales/reserve.py:282`
2. `run_waiting_retry` → `create_work_order`. `backend/core/sales/reserve.py:314`
3. Triggers: PB receive and PE increase (`backend/core/purchasing/service.py:484`); WO cancel (`backend/core/sales/fulfillment.py:202`); agreement Salah Kirim returns (`backend/core/sales/fulfillment.py:698`); Salah Kirim returns on a delivery edit after close (`backend/core/sales/fulfillment.py:941`); Pindah barang into a sellable role (`backend/core/gudang/service.py:186`); Rusak / Lost kembali (`backend/core/gudang/writeoff.py:121`)

## If you change this

- **Hits:** every trigger above; the responses that report `work_orders_created`
- **Does not hit:** orders without `min_qty_ditunggu`; they never wait

## Surfaces

| Surface | Role |
|---|---|
| none directly | runs inside receive, cancel, agreement, Pindah barang, kembali |

## See

- Objects: [work-order](../objects/outbound/work-order.md), [outbound-orders](../objects/outbound/outbound-orders.md)
- Source: [reserve.py](../../backend/core/sales/reserve.py)
