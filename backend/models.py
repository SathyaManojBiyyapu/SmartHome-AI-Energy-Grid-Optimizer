"""Pydantic response models for the FastAPI backend."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class CurrentReading(BaseModel):
    timestamp: str
    power_kw: float = Field(description="Total home consumption in kW")
    solar_kw: float = Field(description="Solar generation in kW")
    battery_pct: float = Field(description="Battery state of charge 0-100")
    battery_flow_kw: float = Field(description="+ charging, - discharging (kW)")
    grid_kw: float = Field(description="+ importing, - exporting (kW)")
    peak_warning: bool
    peak_message: Optional[str] = None
    # Stabilizer readings (voltage stabilizer protecting the home)
    voltage_v: float
    current_a: float
    frequency_hz: float
    load_pct: float
    stabilizer_status: str


class HistoryPoint(BaseModel):
    timestamp: str
    power_kw: float
    solar_kw: float
    battery_pct: float
    grid_kw: float


class ForecastPoint(BaseModel):
    timestamp: str
    power_kw: float


class Recommendation(BaseModel):
    type: str  # appliance | battery | peak | solar
    title: str
    message: str
    priority: str  # high | medium | low
    estimated_savings_kwh: Optional[float] = None


class OptimizeResponse(BaseModel):
    generated_at: str
    peak_hour: Optional[int] = None
    peak_expected_kw: Optional[float] = None
    recommendations: List[Recommendation]


class StabilizerReading(BaseModel):
    timestamp: str
    voltage_v: float
    current_a: float
    frequency_hz: float
    load_pct: float
    status: str


class Appliance(BaseModel):
    id: str
    name: str
    power_kw: float
    on: bool
    essential: bool


class AutoMode(BaseModel):
    enabled: bool


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    name: str
    role: Literal["user", "guest"]
    token: str