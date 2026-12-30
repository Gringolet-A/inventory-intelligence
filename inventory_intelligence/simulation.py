"""Generate synthetic ERP-style inventory, demand, purchasing and movement data."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Simulation:
    items: pd.DataFrame
    movements: pd.DataFrame
    open_orders: pd.DataFrame
    as_of: pd.Timestamp


def simulate(n_items: int = 5_000, weeks: int = 52, seed: int = 42) -> Simulation:
    """Simulate a weekly periodic-review purchasing policy.

    Demand that cannot be shipped is lost within the model (not backordered).
    Receipts arrive at the beginning of their scheduled week. Orders are
    placed at the end of the week and can take 1–8 weeks to arrive.
    """
    if n_items < 1 or weeks < 13:
        raise ValueError("Use at least one item and 13 weeks of history.")
    rng = np.random.default_rng(seed)
    sku = np.array([f"SKU-{i:05d}" for i in range(1, n_items + 1)])
    category = rng.choice(["Raw materials", "Components", "Packaging", "Spare parts"], n_items,
                          p=[.30, .35, .22, .13])
    cost_scale = pd.Series(category).map({"Raw materials": 12, "Components": 28,
                                         "Packaging": 2.5, "Spare parts": 58}).to_numpy()
    unit_cost = np.round(np.clip(rng.lognormal(np.log(cost_scale), .8), .5, 800), 2)
    typical_demand = np.clip(rng.lognormal(2.6, 1.0, n_items), .3, 250)
    lead = rng.integers(1, 9, n_items)
    pack = rng.choice([1, 5, 10, 25, 50], n_items, p=[.35, .25, .20, .15, .05])
    pattern = rng.choice(["Stable", "Seasonal", "Intermittent", "Trending"], n_items,
                         p=[.45, .22, .23, .10])
    policy = rng.choice(["Balanced", "Lean", "Overstocked"], n_items, p=[.67, .18, .15])
    policy_bias = pd.Series(policy).map({"Balanced": 1.25, "Lean": .60, "Overstocked": 3.2}).to_numpy()
    # Forecasting is not clairvoyance. The legacy policy uses a static baseline.
    reorder = np.ceil(typical_demand * lead * policy_bias).astype(int)
    target = np.ceil(typical_demand * (lead + 2) * policy_bias).astype(int)
    on_hand = np.ceil(target / pack).astype(int) * pack

    # Weekly demand (latent demand is observed in this synthetic ERP, unlike in many real exports).
    t = np.arange(weeks)[:, None]
    seasonal = 1 + .55 * np.sin(2 * np.pi * t / 52 + rng.uniform(0, 2 * np.pi, n_items))
    trend = .65 + .9 * t / max(weeks - 1, 1)
    multiplier = np.ones((weeks, n_items))
    multiplier[:, pattern == "Seasonal"] = seasonal[:, pattern == "Seasonal"]
    multiplier[:, pattern == "Trending"] = np.broadcast_to(trend, multiplier.shape)[:, pattern == "Trending"]
    noise = rng.lognormal(-.5 * .25**2, .25, (weeks, n_items))
    rate = np.clip(typical_demand * multiplier * noise, 0, None)
    intermittent = pattern == "Intermittent"
    rate[:, intermittent] *= (rng.random((weeks, intermittent.sum())) < .25) * 4
    demand = rng.poisson(rate)

    scheduled = np.zeros((weeks + int(lead.max()) + 1, n_items), dtype=np.int64)
    outstanding = np.zeros(n_items, dtype=np.int64)
    columns = np.arange(n_items)
    records: list[pd.DataFrame] = []
    dates = pd.date_range(end="2026-12-27", periods=weeks, freq="W-SUN")
    for w, date in enumerate(dates):
        opening = on_hand.copy()
        receipts = scheduled[w].copy()
        outstanding -= receipts
        available = opening + receipts
        shipped = np.minimum(demand[w], available)
        on_hand = available - shipped
        position = on_hand + outstanding
        order_qty = np.where(position <= reorder, np.ceil(np.maximum(target - position, 0) / pack) * pack, 0).astype(np.int64)
        scheduled[w + lead, columns] += order_qty
        outstanding += order_qty
        records.append(pd.DataFrame({"week_ending": date, "sku": sku, "opening_stock": opening,
                                     "receipts": receipts, "demand_units": demand[w],
                                     "shipped_units": shipped, "unmet_units": demand[w] - shipped,
                                     "closing_stock": on_hand.copy(), "ordered_units": order_qty}))

    items = pd.DataFrame({"sku": sku, "category": category, "unit_cost_eur": unit_cost,
                          "lead_time_weeks": lead, "pack_size": pack,
                          "demand_pattern": pattern, "legacy_policy": policy,
                          "on_hand": on_hand})
    future_w, item_idx = np.nonzero(scheduled[weeks:])
    open_orders = pd.DataFrame({"sku": sku[item_idx], "due_in_weeks": future_w + 1,
                                "quantity": scheduled[weeks + future_w, item_idx]})
    return Simulation(items, pd.concat(records, ignore_index=True), open_orders, dates[-1])
