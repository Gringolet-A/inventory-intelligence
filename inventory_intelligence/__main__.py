"""CLI: python -m inventory_intelligence --items 5000 --seed 42"""

import argparse
from pathlib import Path

from .analytics import analyze
from .report import write_report
from .simulation import simulate


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthetic manufacturing inventory case study")
    parser.add_argument("--items", type=int, default=5_000, help="Number of SKUs")
    parser.add_argument("--weeks", type=int, default=52, help="History length in weeks")
    parser.add_argument("--seed", type=int, default=42, help="Reproducible random seed")
    parser.add_argument("--lookback", type=int, default=13, help="Forecast window, in weeks")
    parser.add_argument("--output", type=Path, default=Path("outputs"), help="Local report directory")
    parser.add_argument("--export-data", action="store_true", help="Also export all generated input tables")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = simulate(args.items, args.weeks, args.seed)
    result = analyze(data, args.lookback)
    result.sku.to_csv(args.output / "sku_analysis.csv", index=False, float_format="%.4f")
    result.weekly.to_csv(args.output / "weekly_summary.csv", index=False, float_format="%.4f")
    result.categories.to_csv(args.output / "category_summary.csv", index=False, float_format="%.4f")
    write_report(result, args.output / "inventory_report.html", data.as_of, args.seed, args.lookback)
    if args.export_data:
        data.items.to_csv(args.output / "item_master.csv", index=False)
        data.movements.to_csv(args.output / "weekly_movements.csv", index=False)
        data.open_orders.to_csv(args.output / "open_purchase_orders.csv", index=False)
    print(f"Analyzed {len(result.sku):,} SKUs across {args.weeks} weeks.")
    print(f"Fill rate: {result.kpis['fill_rate']:.1%} | At-risk SKUs: {result.kpis['risk_skus']:,}")
    print(f"Report: {(args.output / 'inventory_report.html').resolve()}")


if __name__ == "__main__":
    main()
