from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


NAVY = "1B365D"
SLATE = "2E5B88"
LIGHT_BG = "F2F5F9"
ACCENT = "0F766E"
PASS_BG = "DCFCE7"
PASS_TXT = "166534"
REV_BG = "FEF3C7"
REV_TXT = "92400E"

THIN = Side(border_style="thin", color="CBD5E1")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _style_header(cell, bg=NAVY, size=10):
    cell.font = Font(name="Calibri", size=size, bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor=bg)
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell.border = BORDER


def _autofit(ws, min_w=12, max_w=42):
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            val = "" if cell.value is None else str(cell.value)
            if val.startswith("="):
                continue
            max_len = max(max_len, len(val))
        ws.column_dimensions[col_letter].width = max(min_w, min(max_w, max_len + 3))


def build_workbook(project_root: Path, out_path: Path) -> None:
    cfg = pd.read_csv(project_root / "data" / "site_config.csv").iloc[0]
    dispatch = pd.read_csv(project_root / "outputs" / "reports" / "dispatch_8760.csv")
    feeders = pd.read_csv(project_root / "outputs" / "reports" / "feeder_analysis.csv")
    boq = pd.read_csv(project_root / "outputs" / "reports" / "boq_summary.csv")
    summary = json.loads((project_root / "outputs" / "reports" / "kpi_summary.json").read_text(encoding="utf-8"))

    # Monthly aggregation from 8,760 hourly rows
    dispatch["month"] = (dispatch["hour"] // 730).clip(upper=11) + 1
    monthly = (
        dispatch.groupby("month", as_index=False)[
            ["pv_kw", "load_kw", "bess_charge_kw", "bess_discharge_kw", "unserved_kw", "curtailed_kw"]
        ]
        .sum()
        .rename(
            columns={
                "pv_kw": "pv_mwh",
                "load_kw": "load_mwh",
                "bess_charge_kw": "bess_charge_mwh",
                "bess_discharge_kw": "bess_discharge_mwh",
                "unserved_kw": "unserved_mwh",
                "curtailed_kw": "curtailed_mwh",
            }
        )
    )
    for c in monthly.columns:
        if c != "month":
            monthly[c] = (monthly[c] / 1000.0).round(2)

    wb = Workbook()

    # 1. Executive Dashboard
    ws_dash = wb.active
    ws_dash.title = "Executive_Dashboard"
    ws_dash.views.sheetView[0].showGridLines = False

    ws_dash.merge_cells("B2:K2")
    title = ws_dash["B2"]
    title.value = f"{summary['project_name'].replace('_', ' ')} — Microgrid Engineering Dashboard"
    title.font = Font(name="Calibri", size=16, bold=True, color="FFFFFF")
    title.fill = PatternFill("solid", fgColor=NAVY)
    title.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_dash.row_dimensions[2].height = 34

    kpis = [
        ("B", "TOTAL CAPEX (USD)", summary["total_capex_usd"], "$#,##0"),
        ("D", "NPV (USD)", summary["npv_usd"], "$#,##0"),
        ("F", "LCOE (USD/kWh)", summary["lcoe_usd_kwh"], "$0.000"),
        ("H", "PAYBACK (YEARS)", summary["simple_payback_yrs"], "0.00"),
        ("J", "RELIABILITY (%)", summary["renewable_reliability_pct"] / 100.0, "0.0%"),
    ]
    for col, label, val, num_fmt in kpis:
        end_col = get_column_letter(ws_dash[f"{col}4"].column + 1)
        ws_dash.merge_cells(f"{col}4:{end_col}4")
        ws_dash.merge_cells(f"{col}5:{end_col}5")
        lbl_cell = ws_dash[f"{col}4"]
        val_cell = ws_dash[f"{col}5"]
        lbl_cell.value = label
        lbl_cell.font = Font(name="Calibri", size=9, bold=True, color="FFFFFF")
        lbl_cell.fill = PatternFill("solid", fgColor=SLATE)
        lbl_cell.alignment = Alignment(horizontal="center", vertical="center")
        val_cell.value = val
        val_cell.number_format = num_fmt
        val_cell.font = Font(name="Calibri", size=14, bold=True, color=NAVY)
        val_cell.fill = PatternFill("solid", fgColor=LIGHT_BG)
        val_cell.alignment = Alignment(horizontal="center", vertical="center")
        val_cell.border = BORDER
    ws_dash.row_dimensions[4].height = 20
    ws_dash.row_dimensions[5].height = 28

    # 2. Monthly_Energy
    ws_m = wb.create_sheet("Monthly_Energy")
    m_headers = ["Month", "PV Gen (MWh)", "Load (MWh)", "BESS Charge (MWh)", "BESS Discharge (MWh)", "Unserved (MWh)", "Curtailed (MWh)"]
    for idx, h in enumerate(m_headers, start=1):
        c = ws_m.cell(row=1, column=idx, value=h)
        _style_header(c)
    for r_idx, row in enumerate(monthly.itertuples(index=False), start=2):
        for c_idx, val in enumerate(row, start=1):
            cell = ws_m.cell(row=r_idx, column=c_idx, value=val)
            cell.border = BORDER
            if c_idx >= 2:
                cell.number_format = "#,##0.00"
    tot_r = len(monthly) + 2
    ws_m.cell(row=tot_r, column=1, value="TOTAL").font = Font(bold=True)
    for c_idx in range(2, 8):
        cl = get_column_letter(c_idx)
        tc = ws_m.cell(row=tot_r, column=c_idx, value=f"=SUM({cl}2:{cl}{tot_r-1})")
        tc.font = Font(bold=True)
        tc.number_format = "#,##0.00"
        tc.border = BORDER
    _autofit(ws_m)

    # 3. Feeder_Schedule
    ws_f = wb.create_sheet("Feeder_Schedule")
    f_cols = [
        ("feeder_id", "Feeder ID"),
        ("from_node", "From Node"),
        ("to_node", "To Node"),
        ("length_m", "Length (m)"),
        ("design_current_a", "Current (A)"),
        ("cable_spec", "Cable Spec"),
        ("ampacity_a", "Ampacity (A)"),
        ("vdrop_pct", "Volt Drop (%)"),
        ("loading_pct", "Loading (%)"),
        ("cable_capex_usd", "Cable + Trench (USD)"),
        ("status", "Status"),
    ]
    for idx, (_, label) in enumerate(f_cols, start=1):
        _style_header(ws_f.cell(row=1, column=idx, value=label))
    for r_idx, row in enumerate(feeders.to_dict("records"), start=2):
        for c_idx, (key, _) in enumerate(f_cols, start=1):
            cell = ws_f.cell(row=r_idx, column=c_idx, value=row[key])
            cell.border = BORDER
            if key in ("vdrop_pct", "loading_pct"):
                cell.number_format = "0.00"
            elif key == "cable_capex_usd":
                cell.number_format = "$#,##0"
    status_range = f"K2:K{len(feeders)+1}"
    ws_f.conditional_formatting.add(
        status_range,
        CellIsRule(operator="equal", formula=['"PASS"'], fill=PatternFill("solid", fgColor=PASS_BG), font=Font(color=PASS_TXT, bold=True)),
    )
    ws_f.conditional_formatting.add(
        status_range,
        CellIsRule(operator="equal", formula=['"REVIEW"'], fill=PatternFill("solid", fgColor=REV_BG), font=Font(color=REV_TXT, bold=True)),
    )
    _autofit(ws_f)

    # 4. BoQ_Pricing
    ws_b = wb.create_sheet("BoQ_Pricing")
    b_headers = ["Item Code", "Category", "Description", "Unit", "Qty", "Unit Price (USD)", "Total Cost (USD)"]
    for idx, h in enumerate(b_headers, start=1):
        _style_header(ws_b.cell(row=1, column=idx, value=h))
    for r_idx, row in enumerate(boq.to_dict("records"), start=2):
        ws_b.cell(row=r_idx, column=1, value=row["item_code"]).border = BORDER
        ws_b.cell(row=r_idx, column=2, value=row["category"]).border = BORDER
        ws_b.cell(row=r_idx, column=3, value=row["description"]).border = BORDER
        ws_b.cell(row=r_idx, column=4, value=row["unit"]).border = BORDER
        q_c = ws_b.cell(row=r_idx, column=5, value=row["qty"])
        q_c.border = BORDER
        q_c.number_format = "#,##0"
        u_c = ws_b.cell(row=r_idx, column=6, value=row["unit_price_usd"])
        u_c.border = BORDER
        u_c.number_format = "$#,##0.00"
        t_c = ws_b.cell(row=r_idx, column=7, value=f"=E{r_idx}*F{r_idx}")
        t_c.border = BORDER
        t_c.number_format = "$#,##0.00"

    sub_r = len(boq) + 2
    ws_b.cell(row=sub_r, column=6, value="Equipment Subtotal").font = Font(bold=True)
    sc = ws_b.cell(row=sub_r, column=7, value=f"=SUM(G2:G{sub_r-1})")
    sc.number_format = "$#,##0.00"
    sc.font = Font(bold=True)
    sc.border = BORDER

    bos_r = sub_r + 1
    ws_b.cell(row=bos_r, column=6, value=f"BoS & Contingency ({float(cfg['capex_bos_pct'])*100:.0f}%)").font = Font(bold=True)
    bc = ws_b.cell(row=bos_r, column=7, value=f"=G{sub_r}*{float(cfg['capex_bos_pct'])}")
    bc.number_format = "$#,##0.00"
    bc.border = BORDER

    grand_r = bos_r + 1
    ws_b.cell(row=grand_r, column=6, value="GRAND TOTAL CAPEX").font = Font(bold=True, color=NAVY)
    gc = ws_b.cell(row=grand_r, column=7, value=f"=G{sub_r}+G{bos_r}")
    gc.number_format = "$#,##0.00"
    gc.font = Font(bold=True, color=NAVY)
    gc.fill = PatternFill("solid", fgColor=LIGHT_BG)
    gc.border = BORDER
    _autofit(ws_b)

    # 5. Sensitivity_Matrix (NPV vs Tariff & Discount Rate)
    ws_s = wb.create_sheet("Sensitivity_Matrix")
    ws_s.cell(row=1, column=1, value="NPV Sensitivity (USD) — Tariff vs. Discount Rate").font = Font(bold=True, size=12, color=NAVY)
    tariffs = [0.15, 0.17, 0.19, 0.21, 0.23]
    rates = [0.06, 0.08, 0.09, 0.11, 0.13]
    served_kwh = summary["annual_served_mwh"] * 1000.0
    capex = summary["total_capex_usd"]
    om = float(cfg["om_annual_usd"])
    life = int(cfg["project_life_years"])

    _style_header(ws_s.cell(row=3, column=1, value="Tariff \\ Discount Rate"), bg=ACCENT)
    for j, r_val in enumerate(rates, start=2):
        hc = ws_s.cell(row=3, column=j, value=r_val)
        _style_header(hc, bg=SLATE)
        hc.number_format = "0.0%"

    for i, t_val in enumerate(tariffs, start=4):
        tc = ws_s.cell(row=i, column=1, value=t_val)
        tc.number_format = "$0.00"
        tc.font = Font(bold=True)
        tc.fill = PatternFill("solid", fgColor=LIGHT_BG)
        tc.border = BORDER
        for j, r_val in enumerate(rates, start=2):
            pv_factor = (1.0 - (1.0 + r_val) ** (-life)) / r_val
            npv = -capex + (served_kwh * t_val - om) * pv_factor
            nc = ws_s.cell(row=i, column=j, value=round(npv, 0))
            nc.number_format = "$#,##0"
            nc.border = BORDER
    _autofit(ws_s)

    # Charts on Executive_Dashboard
    c1 = BarChart()
    c1.title = "Monthly PV Generation vs Load (MWh)"
    c1.y_axis.title = "MWh"
    data_ref = Reference(ws_m, min_col=2, max_col=3, min_row=1, max_row=13)
    cats = Reference(ws_m, min_col=1, min_row=2, max_row=13)
    c1.add_data(data_ref, titles_from_data=True)
    c1.set_categories(cats)
    c1.width = 16
    c1.height = 9
    ws_dash.add_chart(c1, "B7")

    c2 = BarChart()
    c2.title = "BoQ Cost Breakdown (USD)"
    c2.y_axis.title = "USD"
    boq_ref = Reference(ws_b, min_col=7, min_row=1, max_row=len(boq) + 1)
    boq_cats = Reference(ws_b, min_col=1, min_row=2, max_row=len(boq) + 1)
    c2.add_data(boq_ref, titles_from_data=True)
    c2.set_categories(boq_cats)
    c2.width = 16
    c2.height = 9
    ws_dash.add_chart(c2, "G7")

    _autofit(ws_dash, min_w=13, max_w=24)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    out = root / "excel" / "Solar_Microgrid_Engineering_Workbook.xlsx"
    build_workbook(root, out)
    print(f"Generated workbook: {out}")
