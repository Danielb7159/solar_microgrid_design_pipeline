from __future__ import annotations

from pathlib import Path
import json
import ezdxf
import pandas as pd


def _add_title_block(msp, title: str, subtitle: str, sheet_no: str, origin_x: float = 0.0, origin_y: float = -35.0):
    w, h = 140.0, 22.0
    msp.add_lwpolyline(
        [(origin_x, origin_y), (origin_x + w, origin_y), (origin_x + w, origin_y + h), (origin_x, origin_y + h)],
        close=True,
        dxfattribs={"layer": "TITLEBLOCK"},
    )
    msp.add_line((origin_x + 95.0, origin_y), (origin_x + 95.0, origin_y + h), dxfattribs={"layer": "TITLEBLOCK"})
    msp.add_line((origin_x, origin_y + 11.0), (origin_x + 95.0, origin_y + 11.0), dxfattribs={"layer": "TITLEBLOCK"})

    t1 = msp.add_text(title, dxfattribs={"layer": "TITLEBLOCK", "height": 3.4})
    t1.set_placement((origin_x + 3.0, origin_y + 13.5))

    t2 = msp.add_text(subtitle, dxfattribs={"layer": "TITLEBLOCK", "height": 2.0})
    t2.set_placement((origin_x + 3.0, origin_y + 3.2))

    t3 = msp.add_text(f"SHEET: {sheet_no}  |  SCALE: NTS", dxfattribs={"layer": "TITLEBLOCK", "height": 2.4})
    t3.set_placement((origin_x + 99.0, origin_y + 13.5))

    t4 = msp.add_text("PROJECT: MALABA BORDER MICROGRID", dxfattribs={"layer": "TITLEBLOCK", "height": 2.0})
    t4.set_placement((origin_x + 99.0, origin_y + 3.5))


def build_site_layout_dxf(project_root: Path, out_path: Path) -> None:
    cfg = pd.read_csv(project_root / "data" / "site_config.csv").iloc[0]
    summary = json.loads((project_root / "outputs" / "reports" / "kpi_summary.json").read_text(encoding="utf-8"))

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    layers = {
        "BOUNDARY": 7,
        "PV_ARRAY": 3,
        "BESS": 4,
        "EQUIPMENT": 1,
        "TRENCH": 5,
        "TEXT": 2,
        "TITLEBLOCK": 7,
    }
    for name, color in layers.items():
        doc.layers.add(name, color=color)

    # Site perimeter
    msp.add_lwpolyline([(0, 0), (140, 0), (140, 85), (0, 85)], close=True, dxfattribs={"layer": "BOUNDARY"})

    # PV array blocks (6 rows)
    for row in range(6):
        y = 48.0 + row * 5.2
        msp.add_lwpolyline([(8, y), (88, y), (88, y + 3.2), (8, y + 3.2)], close=True, dxfattribs={"layer": "PV_ARRAY"})
        lbl = msp.add_text(f"PV-ROW-{row+1:02d}", dxfattribs={"layer": "TEXT", "height": 1.3})
        lbl.set_placement((10, y + 0.9))

    # BESS containers
    for i in range(3):
        x = 12.0 + i * 18.0
        msp.add_lwpolyline([(x, 12), (x + 13, 12), (x + 13, 24), (x, 24)], close=True, dxfattribs={"layer": "BESS"})
        lbl = msp.add_text(f"BESS-{i+1:02d}", dxfattribs={"layer": "TEXT", "height": 1.6})
        lbl.set_placement((x + 2.2, 17.2))

    # Inverter skid, MDB, and 11kV transformer pad
    pads = [
        ("INV-SKID-01", 72, 12, 16, 12),
        ("MDB-MAIN", 96, 12, 14, 12),
        ("TX-11KV", 118, 12, 15, 14),
    ]
    for name, x, y, w, h in pads:
        msp.add_lwpolyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], close=True, dxfattribs={"layer": "EQUIPMENT"})
        lbl = msp.add_text(name, dxfattribs={"layer": "TEXT", "height": 1.5})
        lbl.set_placement((x + 1.2, y + h / 2 - 0.7))

    # Underground trench corridors
    trenches = [
        [(48, 48), (48, 34), (80, 34), (80, 24)],
        [(18, 18), (96, 18)],
        [(110, 18), (118, 18)],
        [(133, 19), (140, 19)],
    ]
    for pts in trenches:
        msp.add_lwpolyline(pts, close=False, dxfattribs={"layer": "TRENCH"})

    # North arrow
    nx, ny = 131.0, 74.0
    msp.add_circle((nx, ny), radius=4.0, dxfattribs={"layer": "TEXT"})
    msp.add_line((nx, ny - 3.5), (nx, ny + 6.5), dxfattribs={"layer": "TEXT"})
    n_txt = msp.add_text("N", dxfattribs={"layer": "TEXT", "height": 2.4})
    n_txt.set_placement((nx - 0.9, ny + 7.2))

    subtitle = (
        f"PV: {cfg['pv_capacity_kw']} kW | BESS: {cfg['bess_capacity_kwh']} kWh | "
        f"CAPEX: ${summary['total_capex_usd']:,.0f} | LCOE: ${summary['lcoe_usd_kwh']:.3f}/kWh"
    )
    _add_title_block(msp, "SITE LAYOUT & ARRAY PLAN", subtitle, "C-101")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(out_path)


def build_sld_dxf(project_root: Path, out_path: Path) -> None:
    feeders = pd.read_csv(project_root / "outputs" / "reports" / "feeder_analysis.csv")

    doc = ezdxf.new("R2010")
    msp = doc.modelspace()

    for name, color in [("BUS", 1), ("BREAKER", 3), ("LINE", 5), ("TEXT", 7), ("TITLEBLOCK", 7)]:
        doc.layers.add(name, color=color)

    # 0.4kV Main Busbar
    msp.add_line((15, 55), (125, 55), dxfattribs={"layer": "BUS"})
    b1 = msp.add_text("0.4kV AC MAIN BUSBAR (MDB-MAIN)", dxfattribs={"layer": "TEXT", "height": 2.0})
    b1.set_placement((15, 57.5))

    # Upstream sources (PV Inverters & BESS)
    sources = [("PV INV-SKID (350kW)", 35), ("BESS LFP (1200kWh)", 75)]
    for label, x in sources:
        msp.add_line((x, 78), (x, 55), dxfattribs={"layer": "LINE"})
        msp.add_lwpolyline([(x - 6, 65), (x + 6, 65), (x + 6, 69), (x - 6, 69)], close=True, dxfattribs={"layer": "BREAKER"})
        t = msp.add_text(label, dxfattribs={"layer": "TEXT", "height": 1.8})
        t.set_placement((x - 14, 80.5))

    # Step-up Transformer to 11kV bus
    msp.add_line((110, 55), (110, 40), dxfattribs={"layer": "LINE"})
    msp.add_circle((110, 36), radius=4.0, dxfattribs={"layer": "BREAKER"})
    msp.add_circle((110, 30), radius=4.0, dxfattribs={"layer": "BREAKER"})
    msp.add_line((60, 22), (135, 22), dxfattribs={"layer": "BUS"})
    b2 = msp.add_text("11kV DISTRIBUTION BUS", dxfattribs={"layer": "TEXT", "height": 2.0})
    b2.set_placement((88, 17.5))

    # Feeder callouts
    for idx, row in feeders.tail(2).iterrows():
        x = 72.0 + (idx - 3) * 38.0
        msp.add_line((x, 22), (x, 4), dxfattribs={"layer": "LINE"})
        txt = (
            f"{row['feeder_id']} -> {row['to_node']} | {row['cable_spec']} | "
            f"VD:{row['vdrop_pct']:.2f}% | {row['status']}"
        )
        t = msp.add_text(txt, dxfattribs={"layer": "TEXT", "height": 1.5})
        t.set_placement((x - 14, 1.0))

    _add_title_block(msp, "SINGLE-LINE DIAGRAM (SLD)", "11kV / 0.4kV Microgrid Topology & Feeder Protection", "E-201")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(out_path)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    layout_out = root / "outputs" / "cad" / "site_layout_plan.dxf"
    sld_out = root / "outputs" / "cad" / "single_line_diagram.dxf"
    build_site_layout_dxf(root, layout_out)
    build_sld_dxf(root, sld_out)
    print(f"Generated: {layout_out}")
    print(f"Generated: {sld_out}")
