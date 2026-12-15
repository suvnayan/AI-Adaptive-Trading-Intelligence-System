from datetime import datetime, timedelta, timezone


def _now():
    return datetime.now(timezone.utc)


class RiskManager:
    """Central pre-trade and portfolio risk gate for paper trading."""

    def __init__(self, cfg, starting_equity: float):
        self.cfg = cfg
        self.equity_peak = starting_equity
        self.day_start_equity = starting_equity
        self.day_key = _now().date()
        self.consecutive_losses = 0
        self.cooldown_until = None
        self.trades_today = 0
        self.daily_halt = None
        self.drawdown_halt = None

    @property
    def halted_reason(self):
        return self.drawdown_halt or self.daily_halt

    def _roll_day(self, equity):
        today = _now().date()
        if today != self.day_key:
            self.day_key, self.day_start_equity = today, equity
            self.trades_today, self.daily_halt = 0, None

    def update_equity(self, equity):
        self._roll_day(equity)
        self.equity_peak = max(self.equity_peak, equity)
        daily_loss = max(0.0, (self.day_start_equity - equity) / self.day_start_equity * 100)
        drawdown = max(0.0, (self.equity_peak - equity) / self.equity_peak * 100)
        if daily_loss >= self.cfg.daily_loss_limit_pct:
            self.daily_halt = f"Daily loss limit reached ({daily_loss:.2f}%)"
        if drawdown >= self.cfg.max_drawdown_pct:
            self.drawdown_halt = f"Maximum drawdown reached ({drawdown:.2f}%)"
        return daily_loss, drawdown

    def can_open(self, equity, open_positions, open_risk):
        self.update_equity(equity)
        if self.halted_reason:
            return False, self.halted_reason
        if self.cooldown_until and _now() < self.cooldown_until:
            return False, "Consecutive-loss cooldown active"
        if self.trades_today >= self.cfg.max_trades_per_day:
            return False, "Maximum trades per day reached"
        if len(open_positions) >= self.cfg.max_open_positions:
            return False, "Maximum simultaneous positions reached"
        if open_risk >= equity * self.cfg.max_total_open_risk_pct / 100:
            return False, "Portfolio open-risk limit reached"
        return True, "Risk checks passed"

    def _costs(self):
        return self.cfg.fee_pct_per_side / 100, self.cfg.slippage_pct / 100

    def loss_per_unit(self, entry, stop):
        """Cash lost per unit if the stop fills, including slippage and both fees."""
        fee, slip = self._costs()
        buy = entry * (1 + slip)
        sell = stop * (1 - slip)
        return max(0.0, buy - sell + fee * (buy + sell))

    def gain_per_unit(self, entry, target):
        fee, slip = self._costs()
        buy = entry * (1 + slip)
        sell = target * (1 - slip)
        return sell - buy - fee * (buy + sell)

    def position_risk(self, position):
        return position.quantity * self.loss_per_unit(position.entry / (1 + self._costs()[1]), position.stop)

    def size_position(self, equity, cash, entry, stop, target, open_risk):
        """Returns (quantity, reason). Quantity 0 means the trade is rejected."""
        if not (0 < stop < entry < target):
            return 0.0, "Invalid long entry/stop/target"
        loss = self.loss_per_unit(entry, stop)
        gain = self.gain_per_unit(entry, target)
        if loss <= 0 or gain <= 0:
            return 0.0, "Non-positive net reward"
        rr = gain / loss
        if rr < self.cfg.min_risk_reward:
            return 0.0, f"Net reward/risk {rr:.2f} below {self.cfg.min_risk_reward:.2f}"

        fee, slip = self._costs()
        fill = entry * (1 + slip)
        risk_cash = equity * self.cfg.risk_per_trade_pct / 100
        room = equity * self.cfg.max_total_open_risk_pct / 100 - open_risk
        qty = min(
            risk_cash / loss,
            room / loss,
            equity * self.cfg.max_position_value_pct / 100 / fill,
            cash / (fill * (1 + fee)),
        )
        if qty * fill < self.cfg.min_notional:
            return 0.0, "Position below minimum notional"
        return qty, f"risk={qty * loss:.2f} value={qty * fill:.2f} netRR={rr:.2f}"

    def record_trade_open(self):
        self.trades_today += 1

    def record_trade_close(self, pnl):
        if pnl < 0:
            self.consecutive_losses += 1
            if self.consecutive_losses >= self.cfg.consecutive_loss_limit:
                self.cooldown_until = _now() + timedelta(minutes=self.cfg.cooldown_minutes)
                self.consecutive_losses = 0
        else:
            self.consecutive_losses = 0

    def reset_halt_manually(self, equity):
        """Operator action: clears halts and re-bases the drawdown peak."""
        self.daily_halt = self.drawdown_halt = None
        self.equity_peak = self.day_start_equity = equity
