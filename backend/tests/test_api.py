"""API route tests through FastAPI's TestClient.

Covers the capstone surface, the legacy endpoints, validation errors and
the demo-mode workflow (seed -> simulate -> detect -> recommend).
"""

import main
from fastapi.testclient import TestClient

client = TestClient(main.app)


def test_health_reports_collections(seeded_home):
    r = client.get("/api/capstone/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["collections"]["appliance_readings"] > 0


def test_energy_summary_shape(seeded_home):
    r = client.get("/api/capstone/energy/summary")
    assert r.status_code == 200
    s = r.json()
    assert s["home_id"] == seeded_home["home_id"]
    assert s["today_kwh"] >= 0
    assert s["today_cost"] >= 0
    assert s["peak_load_kw"] > 0
    assert s["grid"]["demand_level"] in (
        "LOW_DEMAND", "NORMAL", "HIGH_DEMAND", "CRITICAL")
    assert 0.0 <= s["forecast_confidence"] <= 1.0


def test_energy_series_endpoints(seeded_home):
    for path in (
        "/api/capstone/energy/hourly?hours=24",
        "/api/capstone/energy/daily?days=7",
        "/api/capstone/energy/appliance?days=7",
        "/api/capstone/energy/peak?days=7",
        "/api/capstone/analytics/summary?days=30",
    ):
        r = client.get(path)
        assert r.status_code == 200, path
        assert r.json(), path


def test_appliances_listing(seeded_home):
    r = client.get("/api/capstone/appliances")
    assert r.status_code == 200
    apps = r.json()["appliances"]
    assert len(apps) >= 8
    first = apps[0]
    for field in ("name", "category", "rated_power", "today_kwh",
                  "week_kwh", "month_kwh", "today_cost"):
        assert field in first


def test_forecast_endpoint_and_validation(seeded_home):
    r = client.get("/api/capstone/forecast?horizon=24")
    assert r.status_code == 200
    assert len(r.json()["points"]) == 24
    # Invalid horizon must be rejected.
    r = client.get("/api/capstone/forecast?horizon=13")
    assert r.status_code == 400


def test_anomaly_endpoints(seeded_home):
    r = client.post("/api/capstone/anomalies/detect")
    assert r.status_code == 200
    assert r.json()["total_anomalies"] >= 0
    r = client.get("/api/capstone/anomalies")
    assert r.status_code == 200
    assert "anomalies" in r.json()


def test_recommendation_endpoints(seeded_home):
    r = client.post("/api/capstone/recommendations/generate")
    assert r.status_code == 200
    assert r.json()["count"] >= 3
    r = client.get("/api/capstone/recommendations")
    assert r.status_code == 200


def test_grid_state_and_simulation(seeded_home):
    r = client.get("/api/capstone/grid")
    assert r.status_code == 200
    assert r.json()["current"]["demand_level"]
    for level in ("LOW_DEMAND", "HIGH_DEMAND", "CRITICAL"):
        r = client.post("/api/capstone/grid/simulate", json={"level": level})
        assert r.status_code == 200
        assert r.json()["current"]["demand_level"] == level
    # Invalid level rejected.
    r = client.post("/api/capstone/grid/simulate", json={"level": "WARP"})
    assert r.status_code == 400 or r.status_code == 422


def test_simulation_modes(seeded_home):
    for mode in ("meter", "hours24"):
        r = client.post("/api/capstone/simulation/generate", json={"mode": mode})
        assert r.status_code == 200
    r = client.post("/api/capstone/simulation/generate", json={"mode": "bogus"})
    assert r.status_code == 400 or r.status_code == 422


def test_demo_anomaly_injection(seeded_home):
    r = client.post("/api/capstone/simulation/anomaly?appliance_id=water-heater")
    assert r.status_code == 200


def test_csv_export(seeded_home):
    r = client.get("/api/capstone/energy/export?days=7")
    assert r.status_code == 200
    body = r.json()
    assert body["csv"].startswith("date,total_kwh")


def test_legacy_endpoints_still_work(seeded_home):
    assert client.get("/api/current").status_code == 200
    assert client.get("/api/history").status_code == 200
    assert client.get("/api/forecast").status_code == 200
    assert client.get("/api/appliances").status_code == 200


def test_unknown_route_404():
    assert client.get("/api/capstone/does-not-exist").status_code == 404
