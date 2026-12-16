import pandas as pd
from fastapi.testclient import TestClient

from swisshydro.config import get_settings


def test_api_status_and_missing_dataset():
    from swisshydro.api.app import app
    c = TestClient(app)
    assert c.get("/api/health").json() == {"ok": True}
    assert set(c.get("/api/status").json()) == {"sources", "steps"}
    r = c.get("/api/data/natural_inflows_monthly_ch")
    assert r.status_code == 404
    assert c.get("/api/data/..%2Fsecret").status_code in (400, 404)


def test_api_serves_processed_dataset_with_filters_and_exports():
    from swisshydro.api.app import app
    p = get_settings().paths.processed / "demo_synthetic.parquet"
    pd.DataFrame({"t0": pd.date_range("2024-01-01", periods=5, tz="UTC"), "region": ["CH"] * 5,
                  "value": range(5), "data_status": "synthetic"}).to_parquet(p, index=False)
    c = TestClient(app)
    j = c.get("/api/data/demo_synthetic?start=2024-01-02&end=2024-01-04").json()
    assert j["rows"] == 3
    assert c.get("/api/data/demo_synthetic?format=csv").text.startswith("t0,")
    assert c.get("/api/data/demo_synthetic?format=parquet").status_code == 200
    ds = c.get("/api/datasets").json()
    assert ds[0]["data_status"] == ["synthetic"]


def test_dashboard_page_served():
    from swisshydro.api.app import app
    r = TestClient(app).get("/")
    assert r.status_code == 200 and "Swiss Hydrology" in r.text


def test_cli_report_without_data_states_missing_results():
    import main
    assert main.main(["report"]) == 0
    txt = (get_settings().paths.reports / "research_report.md").read_text()
    assert "No result available" in txt
