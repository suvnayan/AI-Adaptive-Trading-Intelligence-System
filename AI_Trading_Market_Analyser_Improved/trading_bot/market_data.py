import os
import time

from binance.client import Client
from binance.exceptions import BinanceAPIException, BinanceRequestException

STABLE_BASES = {"USDC", "FDUSD", "TUSD", "USDP", "DAI", "BUSD", "USDD", "EUR", "AEUR", "USD1"}


def spread_pct(bid: float, ask: float) -> float:
    mid = (bid + ask) / 2
    return (ask - bid) / mid * 100 if bid > 0 and ask > 0 else 999.0


class BinanceMarketData:
    def __init__(self, quote_asset: str = "USDT", retries: int = 3):
        self.quote = quote_asset
        self.retries = retries
        self.client = Client(
            os.getenv("BINANCE_API_KEY") or None,
            os.getenv("BINANCE_SECRET_KEY") or None,
            requests_params={"timeout": 10},
        )

    def _call(self, fn, *args, **kwargs):
        for attempt in range(self.retries):
            try:
                return fn(*args, **kwargs)
            except (BinanceAPIException, BinanceRequestException) as exc:
                if attempt == self.retries - 1:
                    raise RuntimeError(f"Binance request failed: {exc}") from exc
                time.sleep(2 ** attempt)
            except Exception as exc:
                if attempt == self.retries - 1:
                    raise RuntimeError(f"Network error: {exc}") from exc
                time.sleep(2 ** attempt)

    def top_tickers(self, limit: int):
        rows = self._call(self.client.get_ticker)
        q = self.quote
        out = [r for r in rows
               if r.get("symbol", "").endswith(q)
               and r["symbol"][:-len(q)] not in STABLE_BASES
               and float(r.get("quoteVolume") or 0) > 0]
        out.sort(key=lambda r: float(r["quoteVolume"]), reverse=True)
        return out[:limit]

    top_usdt_tickers = top_tickers

    def book(self) -> dict:
        """One call: {symbol: (bid, ask)} for every pair."""
        rows = self._call(self.client.get_orderbook_tickers)
        return {r["symbol"]: (float(r["bidPrice"]), float(r["askPrice"]))
                for r in rows if float(r["bidPrice"]) > 0 and float(r["askPrice"]) > 0}

    def klines(self, symbol: str, interval: str, limit: int):
        return self._call(self.client.get_klines, symbol=symbol, interval=interval, limit=limit)
