from pathlib import Path
import json
import pandas as pd
from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]


def test_monte_carlo_outputs_exist_and_valid():
    summary_path = ROOT / "outputs" / "reports" / "mc_summary.json"
    trials_path = ROOT / "outputs" / "reports" / "mc_trials.csv"
    assert summary_path.exists()
    assert trials_path.exists()

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["n_trials"] == 1000
    assert summary["npv_p10_usd"] <= summary["npv_p50_usd"] <= summary["npv_p90_usd"]

    trials = pd.read_csv(trials_path)
    assert len(trials) == 1000


def test_cad_previews_rendered():
    preview_dir = ROOT / "outputs" / "cad" / "previews"
    for name in ("site_layout_plan.png", "single_line_diagram.png"):
        p = preview_dir / name
        assert p.exists() and p.stat().st_size > 0


def test_power_flow_flags_weak_feeders():
    pf_path = ROOT / "outputs" / "reports" / "power_flow_audit.csv"
    assert pf_path.exists()
    df = pd.read_csv(pf_path)
    flagged = df[df["status"] == "UPGRADE_RECOMMENDED"]
    assert set(flagged["feeder_id"]) == {"FDR-04", "FDR-05"}


def test_excel_has_v2_sheets():
    xlsx_path = ROOT / "excel" / "Solar_Microgrid_Engineering_Workbook.xlsx"
    wb = load_workbook(xlsx_path, read_only=True)
    assert "Monte_Carlo_Risk" in wb.sheetnames
    assert "Feeder_Power_Flow" in wb.sheetnames
    wb.close()

def test_n1_contingency_audit_and_sheet():
    n1_path = ROOT / "outputs" / "reports" / "n1_contingency_audit.csv"
    assert n1_path.exists()
    df = pd.read_csv(n1_path)
    assert len(df) >= 2
    assert (df["lost_current_a"] > 0).all()
    assert (df["status"] == "FAIL").any()
    assert "mitigation_cable" in df.columns
    assert set(df.loc[df["status"] == "FAIL", "mitigation_cable"]).issubset({"ABC-95", "XLPE-CU-185"})

    xlsx_path = ROOT / "excel" / "Solar_Microgrid_Engineering_Workbook.xlsx"
    wb = load_workbook(xlsx_path, read_only=True)
    assert "N1_Contingency" in wb.sheetnames
    ws = wb["N1_Contingency"]
    headers = [cell for cell in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))]
    assert "mitigation_cable" in headers
    wb.close()


