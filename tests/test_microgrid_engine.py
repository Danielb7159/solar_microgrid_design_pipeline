from pathlib import Path
import json
from src.microgrid_engine import run_pipeline


def test_pipeline_outputs_and_physics(tmp_path: Path):
    project_root = Path(__file__).resolve().parents[1]
    res = run_pipeline(project_root, seed=123)

    assert res.hourly_path.exists()
    assert res.feeders_path.exists()
    assert res.boq_path.exists()
    assert res.summary_path.exists()

    summary = json.loads(res.summary_path.read_text(encoding="utf-8"))
    assert summary["total_capex_usd"] > summary["equipment_capex_usd"]
    assert 0.0 <= summary["unserved_energy_pct"] < 25.0
    assert summary["lcoe_usd_kwh"] > 0.0
