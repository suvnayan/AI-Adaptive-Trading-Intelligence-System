# AI Trading Market Analyser — reconstructed project

This package combines the recovered September 2026 source files with a clean,
modular, **paper-trading-only** implementation of the market analyser and risk
controls discussed in earlier project work.

## Safety status
- The runnable application fetches public Binance market data and simulates trades.
- It does **not** submit real orders and contains no live execution pathway.
- API credentials are optional for public market data. Never enable withdrawal
  permissions on exchange keys. Keep secrets in `.env`, never in source code.
- This is educational software, not a profitable or validated trading strategy.

## Windows setup
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python -m trading_bot
```

If PowerShell blocks activation, run:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

See `CHANGES.md` for the improvements over the first rebuild.

## What it does
1. Fetches Binance 24-hour ticker data.
2. Selects the highest quote-volume USDT pairs.
3. Filters by minimum liquidity and maximum estimated spread.
4. Scores candidates in two stages (24h ticker data, then 5m candle trend/RSI/ATR).
5. Checks the market-wide risk gate.
6. Checks trade risk, position size, exposure, daily loss, drawdown,
   consecutive-loss cooldown, and loss re-entry lockout.
7. Opens and manages simulated positions only.
8. Stores opportunities/trades in SQLite and writes logs.
9. Supports `stop` and `closeall` commands in the terminal.

## Important configuration
Edit `trading_bot/config.py`. Conservative defaults are examples, not finalized
historical settings:
- Starting paper balance: 10,000 USDT
- Risk per trade: 0.5% of equity
- Daily loss stop: 2%
- Maximum drawdown stop: 10%
- Maximum open positions: 5
- Maximum total open risk: 2% of equity
- Maximum position allocation: 10% of equity
- Minimum risk/reward: 1:2
- Three consecutive losses trigger a 30-minute cooldown
- A symbol closed at a loss is blocked until a recovery condition is met

## Commands
```text
python -m trading_bot
```
While running, enter:
- `status` — show paper account and open positions
- `closeall` — close all simulated positions at latest available prices
- `stop` — stop the scanner safely

## Project layout
- `trading_bot/market_data.py` — Binance public market data
- `trading_bot/analyser.py` — liquidity checks and opportunity scoring
- `trading_bot/risk_manager.py` — central risk permission and sizing
- `trading_bot/recovery_manager.py` — no immediate re-entry after a loss
- `trading_bot/paper_broker.py` — simulated entries/exits and P&L
- `trading_bot/storage.py` — SQLite persistence
- `trading_bot/alerts.py` — optional Telegram alerts
- `trading_bot/main.py` — main scanning loop and terminal controls
- `legacy_original/` — original recovered code, preserved unchanged

## Limitations and next validation work
The rebuilt package is a conservative baseline, not a byte-for-byte restoration of
every historical iteration. The original advanced file imports `market_filter`,
which was not found among the recovered files; that original file is preserved
under `legacy_original/` and may not run as-is. The new modular version includes
a replacement market-health gate. Backtesting, exchange outage testing, fee
calibration, and long-duration paper testing are still required before considering
any real-money use.
