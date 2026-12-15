import math
import queue
import random
from datetime import timedelta

import pytest

from trading_bot.analyser import analyse_ticker, atr, ema_last, market_health, refine_with_candles, rsi
from trading_bot.config import Settings
from trading_bot.main import Engine
from trading_bot.paper_broker import PaperBroker
from trading_bot.recovery_manager import RecoveryManager
from trading_bot.risk_manager import RiskManager
from trading_bot.storage import Store

CFG = Settings()


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path / "t.db"))


def test_rsi_extremes_and_known_value():
    assert rsi(list(range(1, 40))) == 100.0
    assert rsi(list(range(40, 1, -1))) == pytest.approx(0.0)
    closes = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08,
              45.89, 46.03, 45.61, 46.28, 46.28]
    assert rsi(closes) == pytest.approx(70.46, abs=0.1)


def test_ema_and_atr():
    assert ema_last([5.0] * 30, 9) == pytest.approx(5.0)
    assert atr([11] * 20, [9] * 20, [10] * 20) == pytest.approx(2.0)


def test_sizing_includes_costs_and_caps():
    rm = RiskManager(CFG, 10_000)
    qty, _ = rm.size_position(10_000, 10_000, 100, 99, 102.5, 0)
    loss = rm.loss_per_unit(100, 99)
    assert qty * 100.05 <= 1000 + 1e-6  # 10% value cap binds
    assert qty * loss <= 50 + 1e-9  # never exceeds 0.5% risk
    cfg = Settings(max_position_value_pct=100)
    rm = RiskManager(cfg, 10_000)
    qty, _ = rm.size_position(10_000, 10_000, 100, 99, 102.5, 0)
    assert qty * rm.loss_per_unit(100, 99) == pytest.approx(50.0)


def test_rr_gate_rejects_thin_reward():
    rm = RiskManager(CFG, 10_000)
    assert rm.size_position(10_000, 10_000, 100, 99, 101.2, 0)[0] == 0
    assert rm.size_position(10_000, 10_000, 100, 101, 102, 0)[0] == 0


def test_open_risk_room_limits_size():
    rm = RiskManager(Settings(max_position_value_pct=100), 10_000)
    room_only = 200 - 190
    qty, _ = rm.size_position(10_000, 10_000, 100, 99, 102.5, 190)
    assert qty * rm.loss_per_unit(100, 99) == pytest.approx(room_only)


def test_daily_halt_clears_on_new_day_drawdown_does_not():
    rm = RiskManager(CFG, 10_000)
    rm.update_equity(9_790)
    assert rm.daily_halt
    rm.day_key -= timedelta(days=1)
    rm.update_equity(9_790)
    assert rm.daily_halt is None
    rm.update_equity(8_900)
    assert rm.drawdown_halt
    rm.day_key -= timedelta(days=1)
    rm.update_equity(8_900)
    assert rm.drawdown_halt


def test_cooldown_triggers_and_counter_resets():
    rm = RiskManager(CFG, 10_000)
    for _ in range(3):
        rm.record_trade_close(-1)
    assert rm.can_open(10_000, {}, 0) == (False, "Consecutive-loss cooldown active")
    assert rm.consecutive_losses == 0


def test_recovery_lock_clears_after_rebound_and_tracks_low():
    rec = RecoveryManager(1.0)
    rec.record_loss("AAAUSDT", 100)
    rec.update({"AAAUSDT": 98})
    assert not rec.allow_entry("AAAUSDT", 98.5)[0]
    assert rec.allow_entry("AAAUSDT", 99.1)[0]  # 1.12% above low 98
    assert "AAAUSDT" not in rec.watch


def test_broker_accounting_roundtrip(store):
    rec = RecoveryManager(1.0)
    b = PaperBroker(CFG, store, rec)
    ok, _ = b.open_position("AAAUSDT", 100, 10, 99, 102.5)
    assert ok
    pnl = b.close_position("AAAUSDT", 100)
    expected = 10 * (100 * 0.9995 - 100 * 1.0005) - 10 * 0.001 * (100 * 0.9995 + 100 * 1.0005)
    assert pnl == pytest.approx(expected)
    assert b.cash == pytest.approx(CFG.starting_balance + pnl)
    assert rec.watch  # losing exit registered


def test_gap_through_stop_fills_at_bid_and_trailing_moves_stop(store):
    b = PaperBroker(CFG, store, RecoveryManager(1.0))
    b.open_position("AAAUSDT", 100, 10, 99, 105)
    p = b.positions["AAAUSDT"]
    b.check_exits({"AAAUSDT": 101.5})
    assert p.stop > p.initial_stop  # trailed
    sym, reason, pnl = b.check_exits({"AAAUSDT": 97.0})[0]
    assert reason == "stop"
    assert store.closed_summary()[0] == pytest.approx(pnl)
    assert pnl < -25  # filled near 97, not at the stop level


def test_restart_restores_positions_and_cash(tmp_path):
    path = str(tmp_path / "r.db")
    s1 = Store(path)
    b1 = PaperBroker(CFG, s1, RecoveryManager(1.0))
    b1.open_position("AAAUSDT", 100, 10, 99, 102.5)
    b2 = PaperBroker(CFG, Store(path), RecoveryManager(1.0))
    assert b2.cash == pytest.approx(b1.cash)
    assert b2.positions["AAAUSDT"].stop == 99


def test_analyse_ticker_rejections_and_score_bounds():
    row = dict(symbol="AAAUSDT", lastPrice="100", priceChangePercent="4", quoteVolume="20000000",
               highPrice="102", lowPrice="96")
    opp, _ = analyse_ticker(row, 0.05, 5e6, 0.15)
    assert opp and 0 <= opp.score <= 100
    assert analyse_ticker(row, 0.5, 5e6, 0.15)[0] is None
    assert analyse_ticker({**row, "quoteVolume": "1"}, 0.05, 5e6, 0.15)[0] is None
    assert analyse_ticker({"symbol": "X"}, 0.05, 5e6, 0.15)[0] is None


def _klines(closes, wiggle=0.002):
    return [[0, c, c * (1 + wiggle), c * (1 - wiggle), c, 1] for c in closes] + [[0, 0, 0, 0, closes[-1], 0]]


def test_refine_accepts_uptrend_rejects_downtrend_and_overbought():
    row = dict(symbol="AAAUSDT", lastPrice="100", priceChangePercent="4", quoteVolume="20000000",
               highPrice="102", lowPrice="96")
    opp, _ = analyse_ticker(row, 0.05, 5e6, 0.15)
    rng = random.Random(1)
    up = [97 + 3 * i / 59 + rng.uniform(-.5, .5) for i in range(60)]
    r, _ = refine_with_candles(opp, _klines(up), CFG)
    assert r and r.atr_pct > 0 and r.score <= 100
    assert refine_with_candles(opp, _klines(up[::-1]), CFG)[0] is None
    assert refine_with_candles(opp, _klines([100 + i for i in range(60)]), CFG)[0] is None  # RSI 100


def test_market_health():
    ts = [{"priceChangePercent": "1"}, {"priceChangePercent": "-1"}, {"priceChangePercent": "bad"}]
    assert market_health(ts)[:2] == (True, 50.0)
    assert market_health([])[0] is False


class FakeData:
    """Random-walk exchange with a mild positive drift in a few trending coins."""

    def __init__(self, seed=7, n=30):
        self.rng = random.Random(seed)
        self.syms = [f"C{i}USDT" for i in range(n)]
        self.px = {s: 10 + i for i, s in enumerate(self.syms)}
        self.hist = {s: [self.px[s] * 0.95] for s in self.syms}
        self.drift = {s: self.rng.choice([0.0004, 0.0, -0.0003]) for s in self.syms}
        for _ in range(100):
            self.step()

    def step(self):
        for s in self.syms:
            self.px[s] *= 1 + self.drift[s] + self.rng.gauss(0, 0.0015)
            self.hist[s].append(self.px[s])

    def book(self):
        return {s: (p * 0.9998, p * 1.0002) for s, p in self.px.items()}

    def top_tickers(self, limit):
        return [dict(symbol=s, lastPrice=str(self.px[s]), priceChangePercent=str((self.px[s] / self.hist[s][-100] - 1) * 100),
                     quoteVolume="30000000", highPrice=str(max(self.hist[s][-100:])), lowPrice=str(min(self.hist[s][-100:])))
                for s in self.syms][:limit]

    def klines(self, s, interval, limit):
        h = self.hist[s][-limit * 3::3][-limit:]
        return _klines(h)


def test_engine_end_to_end_invariants(store):
    cfg = Settings(monitor_interval_seconds=1, scan_interval_seconds=1)
    data = FakeData()
    eng = Engine(cfg, data, store, alert=lambda m: None)
    for _ in range(400):
        data.step()
        book = data.book()
        eng.monitor(book)
        eng.scan(data.top_tickers(100), book)
        eq = eng.equity(book)
        assert len(eng.broker.positions) <= cfg.max_open_positions
        assert eng.broker.cash >= -1e-6
        for p in eng.broker.positions.values():
            assert p.quantity * p.entry <= eq * cfg.max_position_value_pct / 100 * 1.002
    pnl, n = store.closed_summary()
    assert n > 0
    assert eng.broker.cash + sum(p.entry * p.quantity * (1 + .001) for p in eng.broker.positions.values()) \
        == pytest.approx(cfg.starting_balance + pnl)


def test_engine_run_handles_commands(store, capsys):
    cfg = Settings(monitor_interval_seconds=1)
    eng = Engine(cfg, FakeData(), store, alert=lambda m: None)
    q = queue.Queue()
    q.put("status")
    q.put("stop")
    eng.run(q, max_cycles=5)
    assert "Equity" in capsys.readouterr().out
