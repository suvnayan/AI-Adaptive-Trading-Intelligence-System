import os
import queue
import threading
import time

from dotenv import load_dotenv
from loguru import logger

from .alerts import telegram_alert
from .analyser import analyse_ticker, market_health, refine_with_candles
from .config import SETTINGS as cfg
from .market_data import BinanceMarketData, spread_pct
from .paper_broker import PaperBroker
from .recovery_manager import RecoveryManager
from .risk_manager import RiskManager
from .storage import Store


class Engine:
    def __init__(self, cfg, data, store, alert=telegram_alert):
        self.cfg, self.data, self.store, self.alert = cfg, data, store, alert
        self.recovery = RecoveryManager(cfg.recovery_rebound_pct, cfg.recovery_expiry_minutes)
        self.broker = PaperBroker(cfg, store, self.recovery)
        self.risk = RiskManager(cfg, self.broker.equity())

    def equity(self, book):
        return self.broker.equity({s: book[s][0] for s in self.broker.positions if s in book})

    def open_risk(self):
        return sum(self.risk.position_risk(p) for p in self.broker.positions.values())

    def _levels(self, opp, entry):
        c = self.cfg
        if c.use_atr_stops and opp.atr_pct > 0:
            stop_pct = min(max(c.atr_stop_mult * opp.atr_pct, c.min_stop_pct), c.max_stop_pct)
            target_pct = stop_pct * c.atr_target_rr
        else:
            stop_pct, target_pct = c.stop_loss_pct, c.take_profit_pct
        return entry * (1 - stop_pct / 100), entry * (1 + target_pct / 100)

    def monitor(self, book):
        bids = {s: b for s, (b, _) in book.items()}
        self.recovery.update(bids)
        for symbol, reason, pnl in self.broker.check_exits(bids):
            self.risk.record_trade_close(pnl)
            logger.info(f"Exit {symbol} ({reason}): net P&L={pnl:.4f}")
            self.alert(f"Paper EXIT {symbol} ({reason}) P&L={pnl:.2f}")

    def scan(self, tickers, book):
        c, broker, risk = self.cfg, self.broker, self.risk
        healthy, breadth, market_reason = market_health(tickers, c.min_breadth_pct)
        equity = self.equity(book)
        can_trade, gate_reason = risk.can_open(equity, broker.positions, self.open_risk())
        logger.info(f"Breadth={breadth:.1f} equity={equity:.2f} cash={broker.cash:.2f} "
                    f"positions={len(broker.positions)}")
        if not (healthy and can_trade):
            logger.info(f"New entries paused: {market_reason if not healthy else gate_reason}")
            return

        stage1 = []
        for row in tickers:
            sym = row.get("symbol")
            if sym in broker.positions or sym not in book:
                continue
            bid, ask = book[sym]
            opp, _ = analyse_ticker(row, spread_pct(bid, ask), c.min_quote_volume, c.max_spread_percent)
            if opp and c.min_24h_change_pct <= opp.change_pct <= c.max_24h_change_pct:
                stage1.append(opp)
        # Final = mean(stage1, technical<=100), so stage1 below this floor can never reach the threshold.
        floor = 2 * c.min_opportunity_score - 100
        stage1 = sorted((o for o in stage1 if o.score >= floor), key=lambda o: -o.score)[:c.candidate_limit]

        final = []
        for opp in stage1:
            allowed, why = self.recovery.allow_entry(opp.symbol, opp.price)
            if not allowed:
                logger.info(f"{opp.symbol} blocked: {why}")
                continue
            try:
                kl = self.data.klines(opp.symbol, c.kline_interval, c.kline_limit)
            except Exception as exc:
                logger.warning(f"Klines failed for {opp.symbol}: {exc}")
                continue
            refined, why = refine_with_candles(opp, kl, c)
            if refined:
                final.append(refined)
        final.sort(key=lambda o: -o.score)
        if final:
            self.store.opportunities(final)

        for opp in final:
            if opp.score < c.min_opportunity_score:
                break
            equity = self.equity(book)
            open_risk = self.open_risk()
            allowed, gate_reason = risk.can_open(equity, broker.positions, open_risk)
            if not allowed:
                logger.info(f"Entry blocked: {gate_reason}")
                break
            ask = book[opp.symbol][1]
            stop, target = self._levels(opp, ask)
            qty, sizing = risk.size_position(equity, broker.cash, ask, stop, target, open_risk)
            if qty <= 0:
                logger.info(f"{opp.symbol} skipped: {sizing}")
                continue
            ok, msg = broker.open_position(opp.symbol, ask, qty, stop, target)
            if ok:
                risk.record_trade_open()
                logger.info(f"{msg} | score={opp.score} | {opp.reason} | {sizing}")
                self.alert(f"{msg}\nScore: {opp.score}\nStop: {stop:.6f}\nTarget: {target:.6f}")

    def close_all(self):
        book = self.data.book()
        for sym in list(self.broker.positions):
            if sym not in book:
                print(f"No price for {sym}")
                continue
            pnl = self.broker.close_position(sym, book[sym][0])
            self.risk.record_trade_close(pnl)
            print(f"Closed {sym}; net P&L={pnl:.4f}")

    def status(self, book):
        b = self.broker
        print(f"Equity: {self.equity(book):.2f} | cash: {b.cash:.2f} | positions: {len(b.positions)} "
              f"| halt: {self.risk.halted_reason}")
        for p in b.positions.values():
            print(f"{p.symbol}: entry={p.entry:.6f} qty={p.quantity:.6f} SL={p.stop:.6f} TP={p.target:.6f}")

    def handle(self, command, book):
        if command == "stop":
            print("Scanner stopping safely...")
            return True
        if command == "closeall":
            self.close_all()
        elif command == "status":
            self.status(book)
        elif command == "resume":
            self.risk.reset_halt_manually(self.equity(book))
            print("Halts cleared")
        else:
            print("Commands: status | closeall | resume | stop")
        return False

    def run(self, commands: queue.Queue, max_cycles=None):
        next_scan, book, cycles = 0.0, {}, 0
        while max_cycles is None or cycles < max_cycles:
            cycles += 1
            try:
                book = self.data.book()
                self.monitor(book)
                if time.monotonic() >= next_scan:
                    self.scan(self.data.top_tickers(self.cfg.top_symbol_limit), book)
                    next_scan = time.monotonic() + self.cfg.scan_interval_seconds
            except KeyboardInterrupt:
                break
            except Exception as exc:
                logger.exception(f"Main loop error: {exc}")
                time.sleep(10)
            try:
                if self.handle(commands.get(timeout=self.cfg.monitor_interval_seconds), book):
                    break
            except queue.Empty:
                pass
            except KeyboardInterrupt:
                break


def _read_commands(commands):
    while True:
        try:
            commands.put(input().strip().lower())
        except EOFError:
            return


def main():
    load_dotenv()
    os.makedirs("logs", exist_ok=True)
    logger.add("logs/analyser_{time}.log", rotation="5 MB", retention="10 days")
    engine = Engine(cfg, BinanceMarketData(cfg.quote_asset), Store())
    commands = queue.Queue()
    threading.Thread(target=_read_commands, args=(commands,), daemon=True).start()
    logger.info("Paper-only market analyser started. No live orders are sent.")
    print("AI Trading Market Analyser running in PAPER mode. Commands: status, closeall, resume, stop")
    engine.run(commands)
    logger.info("Scanner stopped. Open paper positions are saved and restored on next start.")
    print("Scanner stopped.")


if __name__ == "__main__":
    main()
