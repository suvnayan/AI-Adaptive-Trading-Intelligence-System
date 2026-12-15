import sqlite3
import threading
from datetime import datetime, timezone


def _ts():
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path="trading_bot.db"):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("""CREATE TABLE IF NOT EXISTS opportunities(
            ts TEXT, symbol TEXT, score REAL, change_pct REAL, volume REAL, spread_pct REAL, reason TEXT)""")
        self.conn.execute("""CREATE TABLE IF NOT EXISTS trades(
            id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, entry REAL, exit REAL,
            quantity REAL, pnl REAL, status TEXT, opened_at TEXT, closed_at TEXT)""")
        have = {r[1] for r in self.conn.execute("PRAGMA table_info(trades)")}
        for col in ("stop", "target", "highest", "initial_stop"):
            if col not in have:
                self.conn.execute(f"ALTER TABLE trades ADD COLUMN {col} REAL")
        self.conn.execute("UPDATE trades SET status='ABANDONED' WHERE status='OPEN' AND stop IS NULL")
        self.conn.execute("CREATE INDEX IF NOT EXISTS ix_trades_status ON trades(status)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS ix_opp_ts ON opportunities(ts)")
        self.conn.commit()

    def _run(self, sql, args=(), many=False):
        with self.lock:
            cur = self.conn.executemany(sql, args) if many else self.conn.execute(sql, args)
            self.conn.commit()
            return cur

    def opportunities(self, opps):
        ts = _ts()
        self._run("INSERT INTO opportunities VALUES(?,?,?,?,?,?,?)",
                  [(ts, o.symbol, o.score, o.change_pct, o.quote_volume, o.spread_pct, o.reason) for o in opps],
                  many=True)

    def trade_open(self, symbol, entry, qty, stop, target):
        cur = self._run(
            "INSERT INTO trades(symbol,entry,quantity,status,opened_at,stop,target,highest,initial_stop)"
            " VALUES(?,?,?,?,?,?,?,?,?)", (symbol, entry, qty, "OPEN", _ts(), stop, target, entry, stop))
        return cur.lastrowid

    def update_stop(self, trade_id, stop, highest):
        self._run("UPDATE trades SET stop=?, highest=? WHERE id=?", (stop, highest, trade_id))

    def trade_close(self, trade_id, exit_price, pnl):
        self._run("UPDATE trades SET exit=?,pnl=?,status='CLOSED',closed_at=? WHERE id=?",
                  (exit_price, pnl, _ts(), trade_id))

    def open_trades(self):
        with self.lock:
            return self.conn.execute(
                "SELECT id,symbol,entry,quantity,stop,target,highest,initial_stop FROM trades WHERE status='OPEN'"
            ).fetchall()

    def closed_summary(self):
        with self.lock:
            pnl, n = self.conn.execute(
                "SELECT COALESCE(SUM(pnl),0), COUNT(*) FROM trades WHERE status='CLOSED'").fetchone()
        return pnl, n
