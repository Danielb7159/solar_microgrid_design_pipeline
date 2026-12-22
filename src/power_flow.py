from pathlib import Path
import pandas as pd


CABLE_LADDER = [
    ("ABC-35", 115.0, 0.87),
    ("ABC-50", 140.0, 0.64),
    ("ABC-70", 175.0, 0.44),
    ("ABC-95", 210.0, 0.32),
    ("XLPE-120", 260.0, 0.25),
    ("XLPE-185", 330.0, 0.16),
]


def recommend_cable(current_a: float, length_km: float, kv: float = 0.4, max_vdrop_pct: float = 5.0) -> tuple[str, float]:
    req_r = (max_vdrop_pct / 100.0 * kv * 1000.0) / max(current_a * length_km * 1.732, 1e-6)
    for name, ampacity, r_ohm_km in CABLE_LADDER:
        if ampacity >= current_a * 1.25 and r_ohm_km <= req_r:
            return name, ampacity
    return CABLE_LADDER[-1][0], CABLE_LADDER[-1][1]


def run_power_flow(project_root: Path, ambient_c: float = 35.0, pf: float = 0.92) -> pd.DataFrame:
    feeders = pd.read_csv(project_root / "data" / "feeder_network.csv").copy()
    derate = max(0.65, 1.0 - max(0.0, ambient_c - 30.0) * 0.012)
    sin_phi = (max(0.0, 1.0 - pf ** 2)) ** 0.5

    rows = []
    for _, row in feeders.iterrows():
        length_km = float(row.get("length_km", 0.5))
        current_a = float(row.get("current_a", 60.0))
        kv = float(row.get("voltage_kv", 0.4))
        base_amp = float(row.get("ampacity_a", 150.0))
        r_ohm = float(row.get("resistance_ohm_km", 0.44))
        x_ohm = float(row.get("reactance_ohm_km", 0.09))

        eff_amp = base_amp * derate
        loading_pct = (current_a / max(eff_amp, 1e-6)) * 100.0
        vdrop_v = 1.732 * current_a * length_km * (r_ohm * pf + x_ohm * sin_phi)
        vdrop_pct = (vdrop_v / max(kv * 1000.0, 1e-6)) * 100.0

        status = "OK" if (loading_pct <= 85.0 and vdrop_pct <= 5.0) else "UPGRADE_RECOMMENDED"
        rec_cable, rec_amp = recommend_cable(current_a, length_km, kv=kv)

        rows.append({
            "feeder_id": row.get("feeder_id", f"F-{len(rows)+1}"),
            "length_km": length_km,
            "current_a": current_a,
            "derated_ampacity_a": round(eff_amp, 1),
            "loading_pct": round(loading_pct, 1),
            "vdrop_pct": round(vdrop_pct, 2),
            "status": status,
            "recommended_cable": rec_cable if status != "OK" else str(row.get("cable_type", "AS-IS")),
            "recommended_ampacity_a": rec_amp if status != "OK" else round(eff_amp, 1),
        })

    out_df = pd.DataFrame(rows)
    out_path = project_root / "outputs" / "reports" / "power_flow_audit.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out_path, index=False)
    return out_df


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    df = run_power_flow(root)
    print(df.to_string(index=False))
