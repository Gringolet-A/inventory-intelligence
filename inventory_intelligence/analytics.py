"""Turn ERP-style tables into decision-support metrics; no hidden magic."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .simulation import Simulation


@dataclass(frozen=True)
class Analysis:
    sku: pd.DataFrame
    weekly: pd.DataFrame
    categories: pd.DataFrame
    kpis: dict[str, float | int]


def safe_divide(numerator, denominator):
    """Zero denominator means no meaningful ratio, not infinite performance."""
    a, b = np.broadcast_arrays(np.asarray(numerator, dtype=float), np.asarray(denominator, dtype=float))
    result = np.full(a.shape, np.nan)
    return np.divide(a, b, out=result, where=b != 0)


def classify_abc(value: pd.Series) -> pd.Series:
    """ABC by descending consumption value; crossing item stays in prior class."""
    ordered = value.sort_values(ascending=False, kind="stable")
    total = ordered.sum()
    if total <= 0:
        return pd.Series("C", index=value.index, dtype="str")
    before = (ordered.cumsum() - ordered) / total
    result = pd.Series(np.select([before < .80, before < .95], ["A", "B"], default="C"), index=ordered.index)
    result.loc[ordered.eq(0)] = "C"
    return result.reindex(value.index)


def analyze(data: Simulation, lookback: int = 13, service_z: float = 1.645) -> Analysis:
    """Calculate stock, turnover, demand variability and time-phased risk.

    Safety stock is a normal approximation, not a guarantee of service level.
    Weekly forecast = trailing observed demand mean. Open orders are assumed
    to arrive as scheduled. Future unmet demand is projected, not simulated.
    """
    if lookback < 2 or lookback > data.movements.week_ending.nunique():
        raise ValueError("Lookback must be within the available history and at least two weeks.")
    if not np.isfinite(service_z) or service_z < 0:
        raise ValueError("Safety-stock multiplier must be finite and non-negative.")
    items = data.items.set_index("sku").copy()
    if not items.index.is_unique:
        raise ValueError("The item master must contain exactly one row per SKU.")
    moves = data.movements.copy()
    moves["avg_stock"] = (moves.opening_stock + moves.closing_stock) / 2
    moves["cogs_eur"] = moves.shipped_units * moves.sku.map(items.unit_cost_eur)
    moves["avg_stock_value_eur"] = moves.avg_stock * moves.sku.map(items.unit_cost_eur)
    agg = moves.groupby("sku").agg(demand_units=("demand_units", "sum"),
        shipped_units=("shipped_units", "sum"), unmet_units=("unmet_units", "sum"),
        cogs_eur=("cogs_eur", "sum"), avg_stock_value_eur=("avg_stock_value_eur", "mean"))
    sku = items.join(agg)
    recent = moves.loc[moves.week_ending > (data.as_of - pd.Timedelta(weeks=lookback))]
    forecast = recent.groupby("sku").demand_units.agg(["mean", "std"]).rename(columns={"mean": "weekly_demand", "std": "demand_std"})
    sku = sku.join(forecast)
    sku["annualized_cogs_eur"] = sku.cogs_eur * 52 / moves.week_ending.nunique()
    sku["turnover"] = safe_divide(sku.annualized_cogs_eur, sku.avg_stock_value_eur)
    sku["fill_rate"] = safe_divide(sku.shipped_units, sku.demand_units)
    sku["stock_value_eur"] = sku.on_hand * sku.unit_cost_eur
    sku["coverage_weeks"] = safe_divide(sku.on_hand, sku.weekly_demand)
    sku["abc"] = classify_abc(sku.demand_units * sku.unit_cost_eur)
    sku["demand_cv"] = safe_divide(sku.demand_std, sku.weekly_demand)
    sku["xyz"] = np.select([sku.demand_cv <= .50, sku.demand_cv <= 1.0], ["X", "Y"], default="Z")
    sku["abc_xyz"] = sku.abc + sku.xyz

    lead = sku.lead_time_weeks.to_numpy()
    weekly_demand = sku.weekly_demand.to_numpy()
    safety = np.ceil(service_z * sku.demand_std * np.sqrt(lead))
    sku["safety_stock"] = safety.astype(int)
    sku["reorder_point"] = np.ceil(lead * weekly_demand + safety).astype(int)
    sku["target_stock"] = np.ceil((lead + 1) * weekly_demand + safety).astype(int)
    receipts = data.open_orders.pivot_table(index="sku", columns="due_in_weeks", values="quantity", aggfunc="sum", fill_value=0)
    max_lead = int(lead.max())
    receipts = receipts.reindex(index=sku.index, columns=range(1, max_lead + 1), fill_value=0)
    receipt_values = receipts.to_numpy(dtype=float)
    horizon = np.arange(1, max_lead + 1)
    projected_balance = sku.on_hand.to_numpy()[:, None] + np.cumsum(receipt_values - weekly_demand[:, None], axis=1)
    within_lead = horizon[None, :] <= lead[:, None]
    deficits = np.where(within_lead, np.maximum(-projected_balance, 0), 0)
    sku["lead_time_shortfall_units"] = np.ceil(deficits.max(axis=1)).astype(int)
    sku["first_shortage_week"] = pd.array(np.where((deficits > 0).any(axis=1), np.argmax(deficits > 0, axis=1) + 1, np.nan), dtype="Int64")
    sku["risk_value_eur"] = sku.lead_time_shortfall_units * sku.unit_cost_eur
    sku["open_po_units"] = data.open_orders.groupby("sku").quantity.sum().reindex(sku.index, fill_value=0)
    sku["inventory_position"] = sku.on_hand + sku.open_po_units
    # Don't order a whole truck simply because a single cell is red.
    gap = (sku.target_stock - sku.inventory_position).clip(lower=0)
    sku["suggested_order_units"] = np.where(sku.inventory_position <= sku.reorder_point,
        np.ceil(gap / sku.pack_size) * sku.pack_size, 0).astype(int)
    sku["excess_units"] = (sku.on_hand - sku.target_stock).clip(lower=0)
    sku["excess_value_eur"] = sku.excess_units * sku.unit_cost_eur
    sku["action"] = np.select([sku.lead_time_shortfall_units > 0,
        sku.excess_units > 0, sku.suggested_order_units > 0],
        ["Expedite / review receipts", "Review excess", "Replenish"], default="Monitor")

    weekly = moves.groupby("week_ending", as_index=False).agg(demand_units=("demand_units", "sum"),
        shipped_units=("shipped_units", "sum"), unmet_units=("unmet_units", "sum"), cogs_eur=("cogs_eur", "sum"))
    weekly["fill_rate"] = safe_divide(weekly.shipped_units, weekly.demand_units)
    categories = sku.groupby("category", as_index=False).agg(skus=("stock_value_eur", "size"),
        stock_value_eur=("stock_value_eur", "sum"), excess_value_eur=("excess_value_eur", "sum"),
        demand_units=("demand_units", "sum"), shipped_units=("shipped_units", "sum"),
        risk_skus=("lead_time_shortfall_units", lambda s: int(s.gt(0).sum())))
    categories["fill_rate"] = safe_divide(categories.shipped_units, categories.demand_units)
    kpis = {"skus": len(sku), "stock_value_eur": float(sku.stock_value_eur.sum()),
        "excess_value_eur": float(sku.excess_value_eur.sum()), "risk_skus": int(sku.lead_time_shortfall_units.gt(0).sum()),
        "fill_rate": float(safe_divide(sku.shipped_units.sum(), sku.demand_units.sum())),
        "turnover": float(safe_divide(sku.annualized_cogs_eur.sum(), sku.avg_stock_value_eur.sum())),
        "unmet_units": int(sku.unmet_units.sum())}
    return Analysis(sku.reset_index(), weekly, categories, kpis)
