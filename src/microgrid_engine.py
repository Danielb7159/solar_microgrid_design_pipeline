from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
import numpy as np
import pandas as pd


@dataclass(frozen=True)
class PipelineOutputs:
    hourly_path: Path
    feeders_path: Path
    boq_path: Path
    summary_path: Path


def _generate_8760_profiles(rng: np.random.Generator, pv_kw: float) -> tuple[np.ndarray, np.ndarray]:
    hours = np.arange(8760, dtype=float)
    day_of_year = np.floor(hours / 24.0)
    hour_of_day = hours % 24.0

    # Seasonal + diurnal solar curve
    seasonal = 0.88 + 0.12 * np.cos(2.0 * np.pi * (day_of_year - 15.0) / 365.0)
    diurnal = np.exp(-0.5 * ((hour_of_day - 12.5) / 3.1) ** 2)
    diurnal = np.where((hour_of_day >= 6.0) & (hour_of_day <= 19.0), diurnal, 0.0)
    cloud_noise = np.clip(rng.normal(1.0, 0.14, size=8760), 0.15, 1.15)
    pv_gen_kw = pv_kw * seasonal * diurnal * cloud_noise

    # Commercial/community load with evening peak
    weekday = (np.floor(day_of_year) % 7) < 5
    wk_scale = np.where(weekday, 1.0, 0.78)
    base_load = 75.0
    morning_peak = 95.0 * np.exp(-0.5 * ((hour_of_day - 10.0) / 2.6) ** 2)
    evening_peak = 165.0 * np.exp(-0.5 * ((hour_of_day - 19.8) / 2.4) ** 2)
    load_noise = rng.normal(0.0, 12.0, size=8760)
    load_kw = np.clip((base_load + morning_peak + evening_peak) * wk_scale + load_noise, 35.0, 340.0)
    return pv_gen_kw, load_kw


def _simulate_dispatch(cfg: pd.Series, pv_kw: np.ndarray, load_kw: np.ndarray) -> pd.DataFrame:
    bess_kwh = float(cfg["bess_capacity_kwh"])
    bess_max_kw = float(cfg["bess_max_kw"])
    rt_eff = float(cfg["bess_roundtrip_eff"])
    chg_eff = np.sqrt(rt_eff)
    dis_eff = np.sqrt(rt_eff)
    min_soc = float(cfg["bess_min_soc"])
    max_soc = float(cfg["bess_max_soc"])
    inv_kw = float(cfg["inverter_rating_kw"])

    soc_kwh = 0.65 * bess_kwh
    rows = []
    for h in range(8760):
        net_surplus = pv_kw[h] - load_kw[h]
        bess_charge_kw = 0.0
        bess_discharge_kw = 0.0
        unserved_kw = 0.0
        curtailed_kw = 0.0

        if net_surplus >= 0:
            avail_room = max(0.0, (max_soc * bess_kwh - soc_kwh) / chg_eff)
            bess_charge_kw = min(net_surplus, bess_max_kw, avail_room)
            soc_kwh += bess_charge_kw * chg_eff
            curtailed_kw = max(0.0, net_surplus - bess_charge_kw)
        else:
            deficit = -net_surplus
            avail_energy = max(0.0, (soc_kwh - min_soc * bess_kwh) * dis_eff)
            bess_discharge_kw = min(deficit, bess_max_kw, inv_kw, avail_energy)
            soc_kwh -= bess_discharge_kw / dis_eff
            unserved_kw = max(0.0, deficit - bess_discharge_kw)

        rows.append((h, pv_kw[h], load_kw[h], bess_charge_kw, bess_discharge_kw, soc_kwh / bess_kwh, unserved_kw, curtailed_kw))

    return pd.DataFrame(
        rows,
        columns=["hour", "pv_kw", "load_kw", "bess_charge_kw", "bess_discharge_kw", "soc_pct", "unserved_kw", "curtailed_kw"],
    )


def _evaluate_feeders(feeders: pd.DataFrame, voltage_kv: float, max_vdrop_pct: float) -> pd.DataFrame:
    df = feeders.copy()
    v_line = voltage_kv * 1000.0
    # Approximate 3-phase voltage drop: sqrt(3) * I * R * L / V
    vdrop_v = np.sqrt(3.0) * df["design_current_a"] * df["resistance_ohm_km"] * (df["length_m"] / 1000.0)
    df["vdrop_pct"] = (vdrop_v / v_line) * 100.0
    df["loading_pct"] = (df["design_current_a"] / df["ampacity_a"]) * 100.0
    df["cable_capex_usd"] = df["length_m"] * (df["unit_cost_usd_m"] + df["trench_cost_usd_m"])
    df["status"] = np.where(
        (df["vdrop_pct"] <= max_vdrop_pct) & (df["loading_pct"] <= 85.0),
        "PASS",
        "REVIEW",
    )
    return df


def _build_boq(cfg: pd.Series, catalog: pd.DataFrame, feeder_df: pd.DataFrame) -> pd.DataFrame:
    pv_kw = float(cfg["pv_capacity_kw"])
    bess_kwh = float(cfg["bess_capacity_kwh"])
    inv_kw = float(cfg["inverter_rating_kw"])

    qty_map = {
        "pv_panels": int(np.ceil((pv_kw * 1000.0) / 580.0)),
        "inverters": int(np.ceil(inv_kw / 125.0)),
        "bess_racks": int(np.ceil(bess_kwh / 240.0)),
        "transformers": 1,
        "switchgear": 2,
        "fixed_1": 1,
    }

    rows = []
    for _, item in catalog.iterrows():
        qty = qty_map.get(item["qty_basis"], 1)
        total = qty * float(item["unit_price_usd"])
        rows.append({
            "item_code": item["item_code"],
            "category": item["category"],
            "description": item["description"],
            "unit": item["unit"],
            "qty": qty,
            "unit_price_usd": float(item["unit_price_usd"]),
            "total_usd": total,
        })

    cable_total = float(feeder_df["cable_capex_usd"].sum())
    rows.append({
        "item_code": "CBL-TRENCH-PKG",
        "category": "Distribution",
        "description": "MV/LV Cables & Trenching (5 Feeders)",
        "unit": "pkg",
        "qty": 1,
        "unit_price_usd": cable_total,
        "total_usd": cable_total,
    })
    return pd.DataFrame(rows)


def _compute_financials(cfg: pd.Series, dispatch: pd.DataFrame, boq: pd.DataFrame) -> dict:
    equip_capex = float(boq["total_usd"].sum())
    bos_pct = float(cfg["capex_bos_pct"])
    total_capex = equip_capex * (1.0 + bos_pct)

    life = int(cfg["project_life_years"])
    r = float(cfg["discount_rate"])
    tariff = float(cfg["tariff_usd_kwh"])
    om_annual = float(cfg["om_annual_usd"])

    served_kwh_yr = float((dispatch["load_kw"] - dispatch["unserved_kw"]).sum())
    annual_rev = served_kwh_yr * tariff
    annual_cf = annual_rev - om_annual

    pv_factor = (1.0 - (1.0 + r) ** (-life)) / r
    npv_usd = -total_capex + annual_cf * pv_factor
    lcoe_usd_kwh = (total_capex + om_annual * pv_factor) / (served_kwh_yr * pv_factor)
    payback_yrs = total_capex / annual_cf if annual_cf > 0 else np.inf

    total_load_kwh = float(dispatch["load_kw"].sum())
    unserved_kwh = float(dispatch["unserved_kw"].sum())
    curtailed_kwh = float(dispatch["curtailed_kw"].sum())
    renewable_share = (served_kwh_yr - unserved_kwh * 0.0) / total_load_kwh

    return {
        "project_name": str(cfg["project_name"]),
        "pv_capacity_kw": float(cfg["pv_capacity_kw"]),
        "bess_capacity_kwh": float(cfg["bess_capacity_kwh"]),
        "equipment_capex_usd": round(equip_capex, 2),
        "total_capex_usd": round(total_capex, 2),
        "annual_served_mwh": round(served_kwh_yr / 1000.0, 2),
        "unserved_energy_pct": round((unserved_kwh / total_load_kwh) * 100.0, 3),
        "curtailment_pct": round((curtailed_kwh / max(float(dispatch["pv_kw"].sum()), 1.0)) * 100.0, 2),
        "renewable_reliability_pct": round(min(100.0, renewable_share * 100.0), 2),
        "annual_revenue_usd": round(annual_rev, 2),
        "annual_cashflow_usd": round(annual_cf, 2),
        "npv_usd": round(npv_usd, 2),
        "lcoe_usd_kwh": round(lcoe_usd_kwh, 4),
        "simple_payback_yrs": round(payback_yrs, 2),
    }


def run_pipeline(project_root: Path, seed: int = 42) -> PipelineOutputs:
    rng = np.random.default_rng(seed)
    cfg = pd.read_csv(project_root / "data" / "site_config.csv").iloc[0]
    feeders = pd.read_csv(project_root / "data" / "feeder_network.csv")
    catalog = pd.read_csv(project_root / "data" / "component_catalog.csv")

    pv_kw, load_kw = _generate_8760_profiles(rng, float(cfg["pv_capacity_kw"]))
    dispatch = _simulate_dispatch(cfg, pv_kw, load_kw)
    feeder_eval = _evaluate_feeders(feeders, float(cfg["system_voltage_kv"]), float(cfg["max_voltage_drop_pct"]))
    boq = _build_boq(cfg, catalog, feeder_eval)
    summary = _compute_financials(cfg, dispatch, boq)

    out_reports = project_root / "outputs" / "reports"
    out_reports.mkdir(parents=True, exist_ok=True)

    hourly_path = out_reports / "dispatch_8760.csv"
    feeders_path = out_reports / "feeder_analysis.csv"
    boq_path = out_reports / "boq_summary.csv"
    summary_path = out_reports / "kpi_summary.json"

    dispatch.to_csv(hourly_path, index=False)
    feeder_eval.to_csv(feeders_path, index=False)
    boq.to_csv(boq_path, index=False)
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    return PipelineOutputs(hourly_path, feeders_path, boq_path, summary_path)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    res = run_pipeline(root)
    print(f"Wrote: {res.summary_path}")
    print(res.summary_path.read_text(encoding="utf-8"))
