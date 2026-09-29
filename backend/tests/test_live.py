"""Live-meter ticker tests: real-time readings for switched-on appliances."""

import main
from fastapi.testclient import TestClient

import live_meter

client = TestClient(main.app)


def test_live_status_endpoint():
    r = client.get("/api/capstone/live")
    assert r.status_code == 200
    body = r.json()
    assert "meter" in body and "switches" in body
    assert body["meter"]["tick_seconds"] >= 0
    assert body["switches"]["on_count"] >= 1


def test_tick_writes_reading_per_running_appliance(seeded_home):
    report = live_meter.tick_once()
    snap_on = client.get("/api/capstone/control").json()["totals"]["on_count"]
    assert report["readings_written"] == snap_on
    assert len(report["appliances"]) == snap_on
    assert report["kwh_added"] > 0
    assert 200.0 <= report["voltage_v"] <= 235.0


def test_tick_with_everything_off_writes_nothing(seeded_home):
    snap = client.get("/api/capstone/control").json()
    for a in snap["appliances"]:
        if a["on"]:
            client.post("/api/capstone/control/toggle",
                        json={"appliance_id": a["appliance_id"]})
    report = live_meter.tick_once()
    assert report["readings_written"] == 0
    assert report["appliances"] == []
    client.post("/api/capstone/control/reset")


def test_tick_endpoint_forces_sample():
    client.post("/api/capstone/control/reset")
    before = live_meter.status()["ticks"]
    r = client.post("/api/capstone/live/tick")
    assert r.status_code == 200
    assert r.json()["readings_written"] >= 1
    assert live_meter.status()["ticks"] == before + 1
