from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    quote_asset: str = "USDT"
    top_symbol_limit: int = 100
    scan_interval_seconds: int = 60
    monitor_interval_seconds: int = 10
    candidate_limit: int = 10
    kline_interval: str = "5m"
    kline_limit: int = 60

    min_quote_volume: float = 5_000_000.0
    max_spread_percent: float = 0.15
    min_opportunity_score: float = 65.0
    min_24h_change_pct: float = 1.0
    max_24h_change_pct: float = 20.0
    min_breadth_pct: float = 35.0
    rsi_max: float = 75.0

    starting_balance: float = 10_000.0
    risk_per_trade_pct: float = 0.50
    daily_loss_limit_pct: float = 2.0
    max_drawdown_pct: float = 10.0
    max_open_positions: int = 5
    max_position_value_pct: float = 10.0
    max_total_open_risk_pct: float = 2.0
    max_trades_per_day: int = 20
    min_notional: float = 10.0

    use_atr_stops: bool = True
    atr_stop_mult: float = 1.5
    atr_target_rr: float = 2.5
    min_stop_pct: float = 0.8
    max_stop_pct: float = 3.0
    stop_loss_pct: float = 1.0
    take_profit_pct: float = 2.5
    min_risk_reward: float = 1.5  # net of fees and slippage

    trailing_enabled: bool = True
    trail_trigger_r: float = 1.0
    trail_distance_r: float = 1.0

    consecutive_loss_limit: int = 3
    cooldown_minutes: int = 30
    recovery_rebound_pct: float = 1.0
    recovery_expiry_minutes: int = 240

    fee_pct_per_side: float = 0.10
    slippage_pct: float = 0.05

    def __post_init__(self):
        positive = ("starting_balance", "risk_per_trade_pct", "max_position_value_pct",
                    "stop_loss_pct", "take_profit_pct", "scan_interval_seconds",
                    "monitor_interval_seconds", "max_open_positions")
        for name in positive:
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be > 0")
        if self.take_profit_pct <= self.stop_loss_pct:
            raise ValueError("take_profit_pct must exceed stop_loss_pct")
        if not 0 <= self.max_position_value_pct <= 100:
            raise ValueError("max_position_value_pct must be within 0-100")
        if self.min_stop_pct > self.max_stop_pct:
            raise ValueError("min_stop_pct must not exceed max_stop_pct")


SETTINGS = Settings()
