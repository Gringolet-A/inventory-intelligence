"""A dependency-light HTML report: all the useful bits, none of the BI login screens."""

from __future__ import annotations

from html import escape
from pathlib import Path

import pandas as pd

from .analytics import Analysis


def money(x: float) -> str:
    return f"€{x:,.0f}"


def pct(x: float) -> str:
    return f"{x:.1%}" if pd.notna(x) else "—"


def table(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(v))}</td>" for v in row) + "</tr>" for row in rows)
    return f"<div class='table-scroll'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def write_report(result: Analysis, path: Path, as_of: pd.Timestamp, seed: int, lookback: int) -> None:
    k = result.kpis
    sku = result.sku
    cards = [("Inventory value", money(k["stock_value_eur"]), "Stock is cash with a warehouse address."),
             ("Estimated excess value", money(k["excess_value_eur"]), "Stock above the modelled target."),
             ("Demand fill rate", pct(k["fill_rate"]), "Units shipped / units requested."),
             ("Annualized turnover", f"{k['turnover']:.2f}×", "Annualized cost of shipments / average inventory value."),
             ("SKUs at projected risk", f"{k['risk_skus']:,}", "Potential shortage before replenishment lead time ends."),
             ("Historical unmet demand", f"{k['unmet_units']:,}", "Units not shipped in the simulation.")]
    kpi_cards = "".join(f"<div class='metric'><div class='label'>{escape(label)}</div><strong>{escape(value)}</strong><p>{escape(note)}</p></div>" for label, value, note in cards)
    category_rows = [[r.category, f"{r.skus:,}", money(r.stock_value_eur), money(r.excess_value_eur), pct(r.fill_rate), f"{r.risk_skus:,}"] for r in result.categories.itertuples()]
    risk = sku.loc[sku.lead_time_shortfall_units.gt(0)].sort_values(["first_shortage_week", "risk_value_eur"], ascending=[True, False]).head(12)
    risk_rows = [[r.sku, r.abc_xyz, r.category, f"{r.on_hand:,}", f"{r.open_po_units:,}", str(r.first_shortage_week), f"{r.lead_time_shortfall_units:,}", money(r.risk_value_eur)] for r in risk.itertuples()]
    excess = sku.loc[sku.excess_value_eur.gt(0)].nlargest(10, "excess_value_eur")
    excess_rows = [[r.sku, r.category, r.abc_xyz, f"{r.on_hand:,}", f"{r.target_stock:,}", money(r.excess_value_eur)] for r in excess.itertuples()]
    weekly = result.weekly
    weeks = "".join(f"<span class='bar' style='height:{max(0, min(100, (r.fill_rate if pd.notna(r.fill_rate) else 0)*100)):.2f}%' title='{r.week_ending:%Y-%m-%d}: {pct(r.fill_rate)}'></span>" for r in weekly.itertuples())
    matrix = sku.groupby(["abc", "xyz"]).size().unstack(fill_value=0).reindex(index=list("ABC"), columns=list("XYZ"), fill_value=0)
    matrix_rows = [[abc] + [f"{matrix.loc[abc, xyz]:,}" for xyz in "XYZ"] for abc in "ABC"]
    top_risk = f"Review the {k['risk_skus']:,} projected shortage SKUs; prioritize early shortages and A-class items." if k['risk_skus'] else "No shortages projected under the baseline forecast; continue monitoring."
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Inventory Intelligence | Operations brief</title><style>
:root{{--paper:#f5f4ef;--ink:#172b30;--muted:#607277;--line:#d5ddda;--accent:#0f6f65;--card:#fff;}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--paper);color:var(--ink);font:15px/1.6 system-ui,Segoe UI,sans-serif}}main{{max-width:1200px;margin:auto;padding:40px 30px 60px}}header{{padding:36px 0 25px;border-bottom:1px solid var(--line)}}.eyebrow{{font-size:12px;letter-spacing:2px;text-transform:uppercase;color:var(--accent);font-weight:750}}h1{{line-height:1.04;font-size:clamp(34px,5vw,62px);letter-spacing:-.05em;margin:10px 0 13px}}h2{{font-size:22px;letter-spacing:-.035em;margin:0 0 14px}}.lead{{color:var(--muted);max-width:760px;margin:0}}.metrics{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:13px;margin:24px 0}}.metric,.panel{{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:20px}}.metric strong{{font-size:30px;font-weight:700;letter-spacing:-.045em;line-height:1.25;color:var(--accent)}}.metric p,.small{{font-size:13px;color:var(--muted);margin:7px 0 0}}.label{{font-size:13px;font-weight:650;margin-bottom:8px}}.panel{{margin:15px 0}}.table-scroll{{overflow:auto}}table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;white-space:nowrap}}th,td{{text-align:left;padding:9px 10px;border-bottom:1px solid #e6ebe8}}th{{font-size:12px;color:var(--muted);font-weight:650;background:#eff4f1}}td{{font-size:13px}}.chart{{display:flex;align-items:flex-end;gap:3px;height:110px;padding:0 0 1px;border-bottom:1px solid var(--line);background:repeating-linear-gradient(to top,transparent 0,transparent calc(25% - 1px),#dde5e2 calc(25% - 1px),#dde5e2 25%)}}.bar{{display:block;background:var(--accent);min-width:2px;flex:1;border-radius:2px 2px 0 0}}.chart-labels{{display:flex;justify-content:space-between;font-size:12px;color:var(--muted)}}.split{{display:grid;grid-template-columns:2fr 1fr;gap:15px}}.split .panel{{min-width:0}}ul{{margin-bottom:0;padding-left:22px}}footer{{border-top:1px solid var(--line);margin-top:30px;padding-top:15px;color:var(--muted);font-size:12px}}@media(max-width:780px){{main{{padding:20px 14px}}.metrics,.split{{grid-template-columns:1fr 1fr}}.split{{display:block}}}}@media(max-width:470px){{.metrics{{grid-template-columns:1fr}}}}
</style></head><body><main><header><div class="eyebrow">Operations analytics · Synthetic case study</div><h1>Inventory<br>Intelligence.</h1><p class="lead">A closer look at availability, working capital and replenishment. The goal is not to make every KPI green. The goal is to make the decisions less wrong.</p><p class="small">As of {as_of:%d %B %Y} · {k['skus']:,} SKUs · {len(weekly)} weekly periods · EUR · Seed {seed}</p></header>
<section class="metrics" aria-label="Key performance indicators">{kpi_cards}</section>
<section class="panel"><h2>Decision queue</h2><ul><li>{escape(top_risk)}</li><li>Investigate the {money(k['excess_value_eur'])} of on-hand stock above the modelled target before reducing purchasing.</li><li>Validate the demand assumption, lead times and open-order dates before executing any order recommendations.</li></ul></section>
<div class="split"><section class="panel"><h2>Weekly demand fill rate</h2><p class="small">Each bar is one week; the grid shows 25, 50, 75 and 100%.</p><div class="chart" role="img" aria-label="Weekly fill rate bars from 0 to 100 percent">{weeks}</div><div class="chart-labels"><span>{weekly.week_ending.min():%d %b %Y}</span><span>{weekly.week_ending.max():%d %b %Y}</span></div></section><section class="panel"><h2>ABC / XYZ matrix</h2><p class="small">SKU counts by demand-value contribution and variation.</p>{table(['ABC / XYZ','X','Y','Z'],matrix_rows)}</section></div>
<section class="panel"><h2>Category breakdown</h2>{table(['Category','SKUs','Stock value','Excess value','Fill rate','Risk SKUs'],category_rows)}</section>
<section class="panel"><h2>Potential shortages · review first</h2><p class="small">Sorted by earliest shortage week, then estimated shortfall value. Open PO units show all outstanding orders, not just those received within a given SKU’s lead time.</p>{table(['SKU','Class','Category','On hand','Open PO','First week','Shortfall units','Cost exposure'],risk_rows) if risk_rows else '<p>No shortages identified by the model.</p>'}</section>
<section class="panel"><h2>Excess inventory · top 10</h2><p class="small">Value of on-hand units above target stock. This is potential excess, not guaranteed cash savings.</p>{table(['SKU','Category','Class','On hand','Target','Excess value'],excess_rows) if excess_rows else '<p>No excess identified by the model.</p>'}</section>
<section class="panel"><h2>Method and assumptions</h2><ul><li>Trailing {lookback}-week demand mean and standard deviation; simple baseline, no claim of optimal forecasting.</li><li>ABC: requested units × unit cost, cumulative 80/95% thresholds. XYZ: coefficient of variation at 0.5 and 1.0; zero-demand SKUs in Z.</li><li>Safety stock uses a normal approximation; future receipts are assumed on time. Shortfall considers each week separately rather than netting all open POs.</li><li>Historical unmet demand is lost, not backordered. Supply and demand are synthetic; use results to understand the method, not to infer performance of a real company.</li></ul></section>
<footer>Inventory Intelligence · Reproducible Python / pandas / NumPy case study · No real ERP data, credentials or company identifiers.</footer></main></body></html>"""
    path.write_text(html, encoding="utf-8")
