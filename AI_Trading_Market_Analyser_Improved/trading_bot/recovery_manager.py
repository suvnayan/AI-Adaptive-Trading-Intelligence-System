from datetime import datetime, timedelta, timezone


class RecoveryManager:
    """After a losing exit, blocks the symbol until price rebounds from its post-loss low."""

    def __init__(self, rebound_pct: float, expiry_minutes: int = 240):
        self.rebound_pct = rebound_pct
        self.expiry = timedelta(minutes=expiry_minutes)
        self.watch = {}

    def record_loss(self, symbol: str, exit_price: float):
        if exit_price > 0:
            self.watch[symbol] = {"low": exit_price, "since": datetime.now(timezone.utc)}

    def update(self, prices: dict):
        """Track the post-loss low every cycle, not only when the symbol is a candidate."""
        for sym, item in self.watch.items():
            if sym in prices and prices[sym] > 0:
                item["low"] = min(item["low"], prices[sym])

    def allow_entry(self, symbol: str, price: float):
        item = self.watch.get(symbol)
        if not item:
            return True, "No loss lockout"
        if datetime.now(timezone.utc) - item["since"] > self.expiry:
            del self.watch[symbol]
            return True, "Lockout expired"
        item["low"] = min(item["low"], price)
        rebound = (price - item["low"]) / item["low"] * 100
        if rebound >= self.rebound_pct:
            del self.watch[symbol]
            return True, f"Recovery confirmed ({rebound:.2f}% rebound)"
        return False, f"Loss lockout ({rebound:.2f}% rebound; need {self.rebound_pct:.2f}%)"
