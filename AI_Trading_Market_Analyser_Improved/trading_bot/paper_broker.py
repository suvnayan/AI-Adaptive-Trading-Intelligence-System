from dataclasses import dataclass


@dataclass
class Position:
    trade_id: int
    symbol: str
    entry: float
    quantity: float
    stop: float
    target: float
    highest: float
    initial_stop: float


class PaperBroker:
    def __init__(self, cfg, store, recovery):
        self.cfg, self.store, self.recovery = cfg, store, recovery
        self.cash = cfg.starting_balance
        self.positions = {}
        self._restore()

    def _restore(self):
        closed_pnl, _ = self.store.closed_summary()
        self.cash = self.cfg.starting_balance + closed_pnl
        fee = self.cfg.fee_pct_per_side / 100
        for r in self.store.open_trades():
            p = Position(*r)
            self.positions[p.symbol] = p
            self.cash -= p.entry * p.quantity * (1 + fee)

    def equity(self, marks=None):
        marks = marks or {}
        return self.cash + sum(marks.get(s, p.entry) * p.quantity for s, p in self.positions.items())

    def open_position(self, symbol, price, qty, stop, target):
        slip, fee = self.cfg.slippage_pct / 100, self.cfg.fee_pct_per_side / 100
        fill = price * (1 + slip)
        cost = fill * qty * (1 + fee)
        if symbol in self.positions:
            return False, "Position already open"
        if cost > self.cash:
            return False, "Insufficient paper cash"
        self.cash -= cost
        tid = self.store.trade_open(symbol, fill, qty, stop, target)
        self.positions[symbol] = Position(tid, symbol, fill, qty, stop, target, fill, stop)
        return True, f"Paper BUY {symbol} qty={qty:.6f} fill={fill:.6f}"

    def close_position(self, symbol, price):
        p = self.positions.pop(symbol, None)
        if not p:
            return None
        slip, fee = self.cfg.slippage_pct / 100, self.cfg.fee_pct_per_side / 100
        fill = price * (1 - slip)
        proceeds = fill * p.quantity * (1 - fee)
        pnl = proceeds - p.entry * p.quantity * (1 + fee)
        self.cash += proceeds
        self.store.trade_close(p.trade_id, fill, pnl)
        if pnl < 0:
            self.recovery.record_loss(symbol, fill)
        return pnl

    def _trail(self, p):
        if not self.cfg.trailing_enabled:
            return
        r = p.entry - p.initial_stop
        if r > 0 and p.highest >= p.entry + self.cfg.trail_trigger_r * r:
            new_stop = p.highest - self.cfg.trail_distance_r * r
            if new_stop > p.stop:
                p.stop = new_stop
                self.store.update_stop(p.trade_id, new_stop, p.highest)

    def check_exits(self, bids: dict):
        """Marks positions at the bid. Stops fill at the current bid if it gapped through."""
        closed = []
        for symbol, p in list(self.positions.items()):
            bid = bids.get(symbol)
            if not bid:
                continue
            p.highest = max(p.highest, bid)
            self._trail(p)
            if bid <= p.stop:
                reason, px = "stop", bid
            elif bid >= p.target:
                reason, px = "target", p.target
            else:
                continue
            closed.append((symbol, reason, self.close_position(symbol, px)))
        return closed
