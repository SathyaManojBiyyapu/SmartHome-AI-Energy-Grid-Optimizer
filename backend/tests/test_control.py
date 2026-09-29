"""Live control endpoint tests: toggles + voltage physics response."""

import main
from fastapi.testclient import TestClient

client = TestClient(main.app)


def test_control_snapshot_shape():
    r = client.get("/api/capstone/control")
    assert r.status_code == 200
    body = r.json()
    assert len(body["appliances"]) == 9
    ids = {a["appliance_id"] for a in body["appliances"]}
    assert "refrigerator" in ids and "ac" in ids
    assert body["totals"]["voltage_v"] > 200
    assert body["totals"]["on_count"] >= 1
    assert len(body["history"]) >= 1


def test_control_toggle_flips_state():
    before = client.get("/api/capstone/control").json()
    ac = next(a for a in before["appliances"] if a["appliance_id"] == "ac")
    r = client.post("/api/capstone/control/toggle",
                    json={"appliance_id": "ac"})
    assert r.status_code == 200
    after = r.json()
    ac_after = next(a for a in after["appliances"]
                    if a["appliance_id"] == "ac")
    assert ac_after["on"] != ac["on"]
    if ac_after["on"]:
        assert ac_after["watts"] > 0 and ac_after["current_a"] > 0


def test_voltage_sags_when_load_rises():
    """Physics check: everything ON must pull the voltage below idle level."""
    # Everything off -> near-nominal voltage.
    snap = client.get("/api/capstone/control").json()
    for a in snap["appliances"]:
        if a["on"]:
            client.post("/api/capstone/control/toggle",
                        json={"appliance_id": a["appliance_id"]})
    idle = client.get("/api/capstone/control").json()
    # Everything on -> measurable sag.
    for a in idle["appliances"]:
        client.post("/api/capstone/control/toggle",
                    json={"appliance_id": a["appliance_id"]})
    loaded = client.get("/api/capstone/control").json()
    assert loaded["totals"]["total_kw"] > idle["totals"]["total_kw"]
    assert loaded["totals"]["voltage_v"] < idle["totals"]["voltage_v"] - 3
    assert loaded["totals"]["status"] in ("VOLTAGE SAG", "LOW VOLTAGE")


def test_control_toggle_unknown_appliance():
    r = client.post("/api/capstone/control/toggle",
                    json={"appliance_id": "does-not-exist"})
    assert r.status_code == 404
