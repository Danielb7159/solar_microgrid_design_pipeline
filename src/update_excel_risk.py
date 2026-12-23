from pathlib import Path
import json
import pandas as pd
from openpyxl import load_workbook


def write_df_sheet(wb, title: str, df: pd.DataFrame) -> None:
    if title in wb.sheetnames:
        del wb[title]
    ws = wb.create_sheet(title=title)
    ws.append(list(df.columns))
    for row in df.itertuples(index=False):
        ws.append([None if pd.isna(v) else v for v in row])


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    xlsx_path = root / "excel" / "Solar_Microgrid_Engineering_Workbook.xlsx"
    reports = root / "outputs" / "reports"

    mc = json.loads((reports / "mc_summary.json").read_text(encoding="utf-8"))
    mc_df = pd.DataFrame([{"metric": k, "value": v} for k, v in mc.items()])
    pf_df = pd.read_csv(reports / "power_flow_audit.csv")

    wb = load_workbook(xlsx_path)
    write_df_sheet(wb, "Monte_Carlo_Risk", mc_df)
    write_df_sheet(wb, "Feeder_Power_Flow", pf_df)

    n1_path = reports / "n1_contingency_audit.csv"
    if n1_path.exists():
        n1_df = pd.read_csv(n1_path)
        write_df_sheet(wb, "N1_Contingency", n1_df)

    wb.save(xlsx_path)
    print(f"Updated workbook: {xlsx_path}")


if __name__ == "__main__":
    main()
