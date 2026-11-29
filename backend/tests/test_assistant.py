"""Tests for the conversational energy assistant endpoint.

Runs the real intent engine against a seeded demo home through the API,
covering read-only intents (live, cost, appliances, peak, forecast,
anomalies, grid) and the safe action intents (detection, recommendations).
"""

import main
from fastapi.testclient import TestClient

client = TestClient(main.app)


def _ask(text: str) -> dict:
    r = client.post("/api/capstone/assistant", json={"message": text})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["reply"], "reply must never be empty"
    assert isinstance(body["cards"], list)
    assert isinstance(body["suggestions"], list) and body["suggestions"]
    return body


def test_assistant_greeting_and_help(seeded_home):
    assert _ask("hello")["intent"] == "greeting"
    body = _ask("what can you do")
    assert body["intent"] == "help"
    assert "anomal" in body["reply"].lower()


def test_assistant_live_intent(seeded_home):
    body = _ask("what's my current usage?")
    assert body["intent"] == "live"
    assert "kW" in body["reply"]
    assert any("Instant power" in c["label"] for c in body["cards"])


def test_assistant_cost_intent(seeded_home):
    body = _ask("bill this month?")
    assert body["intent"] == "cost"
    assert "\u20b9" in body["reply"]


def test_assistant_top_and_appliance(seeded_home):
    body = _ask("which appliance uses the most?")
    assert body["intent"] == "top_appliance"
    # Drill-down on a specific appliance via id and via the "fridge" alias.
    assert _ask("how much does the ac use?")["intent"] == "appliance"
    assert _ask("what about the fridge?")["intent"] == "appliance"


def test_assistant_peak_forecast_grid(seeded_home):
    assert _ask("when is my peak hour?")["intent"] == "peak"
    assert _ask("what will tomorrow's consumption be?")["intent"] == "forecast"
    assert _ask("how is the grid doing?")["intent"] == "grid"


def test_assistant_anomalies_read(seeded_home):
    body = _ask("any anomalies?")
    assert body["intent"] == "anomalies"
    assert body["reply"]


def test_assistant_detect_action(seeded_home):
    body = _ask("run anomaly detection")
    assert body["intent"] == "run_detection"
    assert body["cards"][0]["value"].isdigit()


def test_assistant_recommendations_flow(seeded_home):
    body = _ask("generate recommendations")
    assert body["intent"] == "generate_recommendations"
    body = _ask("how can I save energy?")
    assert body["intent"] == "recommendations"
    assert "\u20b9" in body["reply"]


def test_assistant_unknown_message_falls_back(seeded_home):
    body = _ask("what is the capital of France?")
    assert body["intent"] == "fallback"
    assert "current usage" in body["reply"]


def test_assistant_empty_message_rejected(seeded_home):
    r = client.post("/api/capstone/assistant", json={"message": ""})
    assert r.status_code in (400, 422)
