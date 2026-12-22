from pathlib import Path
import json
import numpy as np
import pandas as pd


def run_monte_carlo(project_root: Path, n_trials: int = 1000, seed: int = 2026) -> dict:
    rng = np.random.default_rng(seed)
    cfg = pd.read_csv(project_root / "data" / "site_config.csv").iloc[0]
    summary = json.loads(
        (project_root / "outputs" / "reports" / "kpi_summary.json").read_text(encoding="utf-8")
    )

    base_capex = float(summary["total_capex_usd"])
    base_mwh = float(summary["annual_served_mwh"])
    base_tariff = float(cfg["tariff_usd_kwh"])
    base_om = float(cfg["om_annual_usd"])
    base_r = float(cfg["discount_rate"])
    life = int(cfg["project_life_years"])

    yield_mult = np.clip(rng.normal(1.0, 0.08, n_trials), 0.72, 1.25)
    tariff_mult = np.clip(rng.normal(1.0, 0.11, n_trials), 0.65, 1.35)
    om_mult = np.clip(rng.normal(1.0, 0.14, n_trials), 0.75, 1.50)
    r_shock = np.clip(rng.normal(base_r, 0.015, n_trials), 0.04, 0.18)

    annual_kwh = base_mwh * 1000.0 * yield_mult
    annual_rev = annual_kwh * (base_tariff * tariff_mult)
    annual_cf = annual_rev - (base_om * om_mult)

    pv_factor = (1.0 - (1.0 + r_shock) ** (-life)) / r_shock
    npv_trials = -base_capex + annual_cf * pv_factor
    lcoe_trials = (base_capex + (base_om * om_mult) * pv_factor) / (annual_kwh * pv_factor)

    df = pd.DataFrame({
        "trial": np.arange(1, n_trials + 1),
        "yield_mult": np.round(yield_mult, 4),
        "tariff_mult": np.round(tariff_mult, 4),
        "om_mult": np.round(om_mult, 4),
        "discount_rate": np.round(r_shock, 4),
        "npv_usd": np.round(npv_trials, 2),
        "lcoe_usd_kwh": np.round(lcoe_trials, 4),
    })

    out_dir = project_root / "outputs" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_dir / "mc_trials.csv", index=False)

    risk_summary = {
        "n_trials": n_trials,
        "npv_p10_usd": round(float(np.percentile(npv_trials, 10)), 2),
        "npv_p50_usd": round(float(np.percentile(npv_trials, 50)), 2),
        "npv_p90_usd": round(float(np.percentile(npv_trials, 90)), 2),
        "lcoe_p10_usd_kwh": round(float(np.percentile(lcoe_trials, 10)), 4),
        "lcoe_p50_usd_kwh": round(float(np.percentile(lcoe_trials, 50)), 4),
        "lcoe_p90_usd_kwh": round(float(np.percentile(lcoe_trials, 90)), 4),
        "prob_negative_npv_pct": round(float((npv_trials < 0).mean() * 100.0), 2),
    }

    (out_dir / "mc_summary.json").write_text(
        json.dumps(risk_summary, indent=2), encoding="utf-8"
    )
    return risk_summary


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    res = run_monte_carlo(root)
    print(json.dumps(res, indent=2))
