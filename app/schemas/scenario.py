from pydantic import BaseModel, field_validator, model_validator

# All factor keys recognized by the platform.
VALID_FACTOR_KEYS: frozenset[str] = frozenset({
    "fed_rate", "us10y", "usd_index", "sp500", "market_sentiment",
    "btc", "network_activity", "global_demand", "opec_supply",
    "inventories", "geopolitical_risk", "real_yields", "inflation",
    "earnings_growth", "ai_sentiment", "brent", "kz_inflation",
    "nbrk_rate", "trade_balance", "ecb_rate", "us_inflation",
    "eu_growth", "inflation_expectations", "treasury_supply",
    "recession_risk", "unemployment", "wage_growth", "gdp_growth",
})

_MAX_OVERRIDES = 10
_MAX_DELTA = 0.50  # ±50 %


class ScenarioRequest(BaseModel):
    asset_symbol: str
    horizon_days: int
    overrides: dict[str, float]
    region_key: str = "global"

    @field_validator("asset_symbol")
    @classmethod
    def normalise_symbol(cls, v: str) -> str:
        v = v.strip().upper()
        if not v:
            raise ValueError("asset_symbol must not be blank")
        return v

    @field_validator("region_key")
    @classmethod
    def normalise_region(cls, v: str) -> str:
        return v.strip().lower() if v else "global"

    @model_validator(mode="after")
    def validate_overrides(self) -> "ScenarioRequest":
        if not self.overrides:
            raise ValueError("overrides must not be empty")
        if len(self.overrides) > _MAX_OVERRIDES:
            raise ValueError(f"overrides must contain at most {_MAX_OVERRIDES} keys")
        unknown = set(self.overrides) - VALID_FACTOR_KEYS
        if unknown:
            raise ValueError(f"Unknown factor key(s): {sorted(unknown)}")
        out_of_range = {k: v for k, v in self.overrides.items() if abs(v) > _MAX_DELTA}
        if out_of_range:
            raise ValueError(
                f"Override value(s) exceed ±{_MAX_DELTA * 100:.0f}% bound: {out_of_range}"
            )
        if self.horizon_days not in {7, 30, 90}:
            raise ValueError("horizon_days must be 7, 30, or 90")
        return self


class ForecastSnapshot(BaseModel):
    direction: str
    probability: float
    confidence: float
    expected_min_price: float | None
    expected_max_price: float | None


class ScenarioDelta(BaseModel):
    probability_change: float
    confidence_change: float
    direction_changed: bool


class ScenarioOut(BaseModel):
    asset_symbol: str
    horizon_days: int
    baseline: ForecastSnapshot
    scenario: ForecastSnapshot
    delta: ScenarioDelta
    applied_overrides: dict[str, float]
    impact_explanation: list[str]
