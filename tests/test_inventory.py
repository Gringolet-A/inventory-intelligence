import unittest

import numpy as np
import pandas as pd

from inventory_intelligence.analytics import analyze, classify_abc, safe_divide
from inventory_intelligence.simulation import Simulation, simulate


class InventoryTests(unittest.TestCase):
    def test_simulation_reproducibility_and_stock_conservation(self):
        a = simulate(50, 26, 42)
        b = simulate(50, 26, 42)
        pd.testing.assert_frame_equal(a.items, b.items)
        pd.testing.assert_frame_equal(a.movements, b.movements)
        m = a.movements
        self.assertTrue((m.closing_stock == m.opening_stock + m.receipts - m.shipped_units).all())
        self.assertTrue((m.demand_units == m.shipped_units + m.unmet_units).all())
        self.assertTrue(m.closing_stock.ge(0).all())
        last = m.groupby("sku").tail(1).set_index("sku").closing_stock.sort_index()
        pd.testing.assert_series_equal(last, a.items.set_index("sku").on_hand.sort_index(), check_names=False)
        self.assertEqual(len(m), 50 * 26)
        self.assertEqual(int(m.ordered_units.sum() - m.receipts.sum()), int(a.open_orders.quantity.sum()))

    def test_abc_and_zero_denominator(self):
        result = classify_abc(pd.Series([80., 15., 5., 0.], index=list("abcd")))
        self.assertEqual(result.tolist(), ["A", "B", "C", "C"])
        self.assertTrue(np.isnan(safe_divide(1, 0)))

    def test_late_receipt_does_not_hide_earlier_shortage(self):
        # 10 units/week; 5 on hand; 30 arrive in week 3, too late to prevent week 1 shortage.
        dates = pd.date_range(end="2026-12-27", periods=13, freq="W-SUN")
        items = pd.DataFrame({"sku": ["X"], "category": ["Components"], "unit_cost_eur": [2.],
                              "lead_time_weeks": [3], "pack_size": [1], "on_hand": [5]})
        movements = pd.DataFrame({"week_ending": dates, "sku": "X", "opening_stock": 15, "receipts": 0,
                                  "demand_units": 10, "shipped_units": 10, "unmet_units": 0, "closing_stock": 5})
        orders = pd.DataFrame({"sku": ["X"], "due_in_weeks": [3], "quantity": [30]})
        row = analyze(Simulation(items, movements, orders, dates[-1])).sku.iloc[0]
        self.assertEqual(int(row.first_shortage_week), 1)
        self.assertEqual(row.lead_time_shortfall_units, 15)
        self.assertEqual(row.action, "Expedite / review receipts")

    def test_aggregate_is_weighted_and_outputs_are_consistent(self):
        result = analyze(simulate(100, 52, 7))
        s = result.sku
        self.assertEqual(len(s), 100)
        self.assertAlmostEqual(result.kpis["fill_rate"], s.shipped_units.sum() / s.demand_units.sum())
        self.assertAlmostEqual(result.kpis["stock_value_eur"], s.stock_value_eur.sum())
        self.assertEqual(result.kpis["risk_skus"], int(s.lead_time_shortfall_units.gt(0).sum()))
        self.assertTrue(s.excess_value_eur.le(s.stock_value_eur).all())
        self.assertTrue((s.suggested_order_units % s.pack_size == 0).all())
        self.assertTrue(s.xyz.isin(list("XYZ")).all())


if __name__ == "__main__":
    unittest.main()
