import math
from dataclasses import dataclass, replace


@dataclass
class Opportunity:
    symbol: str
    price: float
    change_pct: float
    quote_volume: float
    spread_pct: float
    score: float
    reason: str
    atr_pct: float = 0.0


def ema_last(values, period):
    if len(values) < period:
        return None
    e = sum(values[:period]) / period
    k = 2 / (period + 1)
    for v in values[period:]:
        e += k * (v - e)
    return e


def rsi(closes, period=14):
    if len(closes) <= period:
        return None
    diffs = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    ag = sum(max(d, 0) for d in diffs[:period]) / period
    al = sum(max(-d, 0) for d in diffs[:period]) / period
    for d in diffs[period:]:
        ag = (ag * (period - 1) + max(d, 0)) / period
        al = (al * (period - 1) + max(-d, 0)) / period
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def atr(highs, lows, closes, period=14):
    trs = [max(h - l, abs(h - pc), abs(l - pc))
           for h, l, pc in zip(highs[1:], lows[1:], closes[:-1])]
    if len(trs) < period:
        return None
    a = sum(trs[:period]) / period
    for tr in trs[period:]:
        a = (a * (period - 1) + tr) / period
    return a


def _clip(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def analyse_ticker(row, spread_pct: float, min_volume: float, max_spread: float):
    """Stage 1: cheap screen on 24h ticker data. Score is 0-100."""
    try:
        symbol = row["symbol"]
        price = float(row["lastPrice"])
        change = float(row["priceChangePercent"])
        volume = float(row["quoteVolume"])
        high, low = float(row["highPrice"]), float(row["lowPrice"])
    except (KeyError, TypeError, ValueError):
        return None, "Rejected: malformed ticker"

    if price <= 0:
        return None, "Rejected: invalid price"
    if volume < min_volume:
        return None, "Rejected: quote volume below minimum"
    if spread_pct > max_spread:
        return None, "Rejected: spread above maximum"

    # Momentum peaks around +8%, then fades so extended moves are not chased.
    m = _clip(change / 8.0) if change <= 8 else _clip(1 - (change - 8) / 8.0)
    range_pos = _clip((price - low) / (high - low)) if high > low else 0.5
    liquidity = _clip(math.log10(volume / min_volume))
    spread_q = _clip(1 - spread_pct / max(max_spread, 1e-4))

    score = round(30 * m + 15 * range_pos + 30 * liquidity + 25 * spread_q, 2)
    direction = "positive momentum" if change > 0 else "negative/weak momentum"
    return Opportunity(symbol, price, change, volume, spread_pct, score, direction), "Passed liquidity checks"


def refine_with_candles(opp: Opportunity, klines, cfg):
    """Stage 2: short-term trend, RSI and ATR from closed candles. Final score = mean of both stages."""
    rows = klines[:-1]  # last candle is still forming
    if len(rows) < 30:
        return None, "Rejected: not enough candles"
    highs = [float(r[2]) for r in rows]
    lows = [float(r[3]) for r in rows]
    closes = [float(r[4]) for r in rows]

    fast, slow = ema_last(closes, 9), ema_last(closes, 21)
    r, a = rsi(closes), atr(highs, lows, closes)
    if None in (fast, slow, r, a):
        return None, "Rejected: indicator unavailable"
    if fast <= slow or opp.price < slow:
        return None, "Rejected: short-term trend not up"
    if r > cfg.rsi_max:
        return None, f"Rejected: overbought (RSI {r:.0f})"

    trend = 40 * _clip((fast / slow - 1) * 100 / 0.5)
    if r <= 50:
        rsi_pts = 30 * _clip((r - 40) / 10)
    elif r <= 65:
        rsi_pts = 30
    else:
        rsi_pts = 30 * _clip((cfg.rsi_max - r) / (cfg.rsi_max - 65))
    ret6 = (closes[-1] / closes[-7] - 1) * 100
    tech = trend + rsi_pts + 30 * _clip(ret6 / 0.5)

    final = round(0.5 * opp.score + 0.5 * tech, 2)
    reason = f"trend+{(fast / slow - 1) * 100:.2f}% RSI={r:.0f} ATR={a / opp.price * 100:.2f}%"
    return replace(opp, score=final, reason=reason, atr_pct=a / opp.price * 100), "Passed technical checks"


def market_health(tickers, min_breadth_pct: float = 35.0):
    changes = []
    for t in tickers or []:
        try:
            changes.append(float(t["priceChangePercent"]))
        except (KeyError, TypeError, ValueError):
            continue
    if not changes:
        return False, 0.0, "No market data"
    score = round(sum(x > 0 for x in changes) / len(changes) * 100, 1)
    allowed = score >= min_breadth_pct
    return allowed, score, "Market breadth acceptable" if allowed else "Weak market breadth: entries paused"
