from pathlib import Path
import pandas as pd


def _pick_current_series(feeders: pd.DataFrame, project_root: Path) -> pd.Series:
    for col in ("current_a", "design_current_a", "load_a", "operating_current_a"):
        if col in feeders.columns:
            s = pd.to_numeric(feeders[col], errors="coerce").fillna(0.0)
            if (s > 0).any():
                return s

    audit_path = project_root / "outputs" / "reports" / "power_flow_audit.csv"
    if audit_path.exists() and "feeder_id" in feeders.columns:
        audit = pd.read_csv(audit_path)
        if "current_a" in audit.columns and "feeder_id" in audit.columns:
            mapped = feeders["feeder_id"].map(audit.set_index("feeder_id")["current_a"])
            s = pd.to_numeric(mapped, errors="coerce").fillna(0.0)
            if (s > 0).any():
                return s

    return pd.Series(60.0, index=feeders.index)


def _length_km_series(feeders: pd.DataFrame) -> pd.Series:
    if "length_km" in feeders.columns:
        s = pd.to_numeric(feeders["length_km"], errors="coerce")
        if s.notna().any():
            return s.fillna(0.5)
    if "length_m" in feeders.columns:
        s_m = pd.to_numeric(feeders["length_m"], errors="coerce")
        if s_m.notna().any():
            return (s_m / 1000.0).fillna(0.5)
    return pd.Series(0.5, index=feeders.index)


def _recommend_mitigation(violations: list[str], worst_loading: float) -> str:
    if not violations:
        return "NONE"
    has_overload = any(v.endswith(":OVERLOAD") for v in violations)
    if has_overload and worst_loading >= 110.0:
        return "XLPE-CU-185"
    return "ABC-95"


def run_n1_contingency(project_root: Path, ambient_c: float = 35.0, pf: float = 0.92) -> pd.DataFrame:
    feeders = pd.read_csv(project_root / "data" / "feeder_network.csv").copy()
    feeders["_current_a"] = _pick_current_series(feeders, project_root)
    feeders["_length_km"] = _length_km_series(feeders)

    derate = max(0.65, 1.0 - max(0.0, ambient_c - 30.0) * 0.012)
    sin_phi = (max(0.0, 1.0 - pf ** 2)) ** 0.5

    results = []
    n = len(feeders)

    for idx_out, out_row in feeders.iterrows():
        out_id = str(out_row.get("feeder_id", f"F-{idx_out+1}"))
        lost_current = float(out_row["_current_a"])
        remaining = feeders.drop(index=idx_out)

        total_rem_amp = max(pd.to_numeric(remaining["ampacity_a"], errors="coerce").fillna(150.0).sum(), 1e-6)
        worst_loading = -1.0
        worst_vdrop = 0.0
        worst_feeder = "NONE"
        violations = []

        for idx_rem, rem in remaining.iterrows():
            base_i = float(rem["_current_a"])
            base_amp = float(rem.get("ampacity_a", 150.0))
            eff_amp = base_amp * derate
            length_km = float(rem["_length_km"])
            kv = float(rem.get("voltage_kv", 0.4))
            r_ohm = float(rem.get("resistance_ohm_km", 0.44))
            x_ohm = float(rem.get("reactance_ohm_km", 0.09))

            share = base_amp / total_rem_amp
            new_i = base_i + lost_current * share
            loading_pct = (new_i / max(eff_amp, 1e-6)) * 100.0

            vdrop_v = 1.732 * new_i * length_km * (r_ohm * pf + x_ohm * sin_phi)
            vdrop_pct = (vdrop_v / max(kv * 1000.0, 1e-6)) * 100.0

            if loading_pct > worst_loading:
                worst_loading = loading_pct
                worst_feeder = str(rem.get("feeder_id", f"F-{idx_rem+1}"))
            if vdrop_pct > worst_vdrop:
                worst_vdrop = vdrop_pct

            if loading_pct > 100.0:
                violations.append(f"{rem.get('feeder_id')}:OVERLOAD")
            if vdrop_pct > 5.0:
                violations.append(f"{rem.get('feeder_id')}:VDROP")

        status = "PASS" if not violations else "FAIL"
        results.append({
            "outage_feeder": out_id,
            "lost_current_a": round(lost_current, 1),
            "remaining_feeders": max(n - 1, 0),
            "worst_feeder": worst_feeder,
            "max_loading_pct": round(max(worst_loading, 0.0), 1),
            "max_vdrop_pct": round(worst_vdrop, 2),
            "status": status,
            "mitigation_cable": _recommend_mitigation(violations, worst_loading),
            "violations": ";".join(violations) if violations else "NONE",
        })

    out_df = pd.DataFrame(results)
    out_path = project_root / "outputs" / "reports" / "n1_contingency_audit.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(out_path, index=False)
    return out_df


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    df = run_n1_contingency(root)
    print(df.to_string(index=False))
