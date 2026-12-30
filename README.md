# Inventory Intelligence

**An ERP-style inventory analysis in Python, pandas and NumPy.**

> Stock is cash with a warehouse address.

The business question is fairly simple: why can a company have too much inventory **and** still struggle to deliver on time? The answer is usually not "buy more". I wanted to build something that demonstrates how data analysis can separate a stock problem from a purchasing, planning or timing problem.

This project simulates a fictional manufacturing company, produces ERP-style data and calculates a reproducible operational decision queue. No actual company data or API credentials are involved.

## The case

| Scope | Description |
|---|---|
| Item master | 5,000 raw materials, components, packaging items and spare parts |
| History | 52 weeks · 260,000 weekly SKU movement records |
| Purchasing | Existing replenishment policies, pack sizes, lead times and open POs |
| Demand | Stable, seasonal, intermittent and trending patterns |
| Tooling | Python, NumPy, pandas · no external services required |

## What came out of it?

Default reproducible run: 5,000 SKUs, 52 weeks, seed 42, as of 27 December 2026.

| KPI | Baseline result |
|---|---:|
| Inventory value | €13.20M |
| On-hand inventory above modelled target | €3.09M |
| Historical unit fill rate | 90.7% |
| Annualized cost-based turnover | 10.83× |
| SKUs with a projected lead-time shortage | 1,117 |
| Historical unmet demand | 544,148 units |

These are **simulated outcomes**, not savings claims or the results of a real implementation. The underlying data deliberately contains both lean and overstocked purchasing policies.

## How it works

```text
NumPy demand model            Item master / purchase policy
         |                                  |
         +--------> Weekly inventory simulation
                              |
                 Stock movements + open orders
                              |
                     pandas analytics layer
                              |
            SKU decision queue + management report
```

1. **Generate.** NumPy creates demand patterns, unit costs, lead times and purchase pack sizes. A vectorized weekly simulation reconciles opening inventory, receipts, shipments and closing stock.
2. **Analyze.** pandas joins master and movement data, aggregates demand and cost, calculates operational KPIs, and classifies items by ABC and XYZ.
3. **Project.** NumPy evaluates weekly stock positions over each SKU's replenishment lead time. Receipts are credited only when due. A PO arriving next month does not solve a shortage next week.
4. **Recommend.** Flag potential shortages, stock above the target and replenishment needs. Suggested quantities are rounded to the item’s purchase pack size.
5. **Communicate.** Export a spreadsheet-friendly decision queue and a standalone management HTML report.

## Run it

From the project directory (Python 3.11+ recommended; tested on 3.14.5):

```powershell
python -m pip install -r requirements.txt
python -m inventory_intelligence --items 5000 --weeks 52 --seed 42 --export-data
```

To try a smaller case, use `--items 100 --weeks 26`. Change `--lookback` to adjust the rolling demand window (default 13 weeks). All outputs are written to `outputs/` by default.

Open the report:

```powershell
Start-Process .\outputs\inventory_report.html
```

Run the built-in tests:

```powershell
python -m unittest discover -s tests -v
```

## Output files

| File | Purpose |
|---|---|
| `inventory_report.html` | Self-contained operational dashboard, no BI login needed |
| `sku_analysis.csv` | SKU-level KPIs, ABC/XYZ, shortage timing, suggested order, excess value and action |
| `category_summary.csv` | Inventory, risk and fill rate by category |
| `weekly_summary.csv` | Demand and shipment history by week |
| `item_master.csv`* | Synthetic master data |
| `weekly_movements.csv`* | Generated demand, stock, receipts and purchase orders |
| `open_purchase_orders.csv`* | Outstanding quantities and expected receipt weeks |

\* Exported only with `--export-data`. Generated datasets are excluded from Git so the repository remains lightweight; the same seed reproduces them in the tested environment.

## KPI definitions

| Metric | Business logic |
|---|---|
| Fill rate | Total units shipped / total units requested. Not the mean of item fill rates. |
| Inventory turnover | Annualized cost of shipped units / average weekly inventory value; beginning/end stock average is an approximation. |
| ABC | Cumulative share of observed requested quantity × unit cost; 80% and 95% boundaries. Zero-demand items are C. |
| XYZ | Trailing demand coefficient of variation: X ≤ 0.5, Y ≤ 1.0, Z otherwise; zero-demand items are Z. |
| Safety stock | `z × demand_std × sqrt(lead_time_weeks)`; z defaults to 1.645. |
| Shortage risk | Largest projected deficit within lead time; the first projected shortage week is retained. |
| Excess stock | On-hand units above a target of lead-time demand + one review week + safety stock. |
| Suggested order | Top up inventory position to target when at or below reorder point, rounded up to purchase pack size. Review, don't blindly execute. |

## Assumptions & limitations

The model is deliberately interpretable rather than sophisticated. It assumes fixed lead times, on-time receipts, exact weekly demand visibility, unit costs held constant, and lost unmet demand rather than backorders. A normal safety-stock approximation is imperfect for intermittent demand; `z=1.645` is not a guaranteed 95% service level. The rolling mean is a baseline, not a validated production forecast. The shortfall cost proxy uses unit cost rather than lost margin, and excess valuation is not equivalent to cash recovered.

The next step would be evaluating alternative replenishment policies on a held-out period, rather than congratulating ourselves for creating a collection of red cells.

## Project structure

```text
inventory-intelligence/
├── inventory_intelligence/
│   ├── __main__.py       # Command-line entry point
│   ├── simulation.py    # Synthetic ERP data and weekly stock simulation
│   ├── analytics.py     # KPIs, classification and projected availability
│   └── report.py        # Standalone HTML report
├── tests/
│   └── test_inventory.py
├── example/             # Example report from the default run
├── requirements.txt
├── .gitignore
└── README.md
```

**Status:** working baseline / portfolio case study. Not a real-time ERP integration or production planning engine.
