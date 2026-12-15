# What changed vs the original rebuild

Architecture is unchanged: same modules, same roles, same commands (`status`, `closeall`, `stop`; new: `resume`).

## Bugs fixed
| Where | Problem | Fix |
|---|---|---|
| main / recovery | Symbols on the loss watchlist were skipped before `allow_entry` ran, so a losing symbol was blocked **forever** | Lockout is checked inside the scan; low is tracked every cycle; lockout also expires (4 h) |
| risk_manager | `min_risk_reward` was configured but never enforced; at 1%/2% the real net R:R (after 0.3% costs) is only 1.31 | Net R:R (after fees + slippage) is now a hard gate |
| risk_manager | Position size ignored fees and slippage, so real loss at the stop exceeded the 0.5% budget | Sizing uses exact cost-adjusted loss per unit |
| risk_manager | Open-risk limit only checked *before* a trade, never with the new trade included | Remaining risk room caps the new quantity |
| risk_manager | Daily-loss halt never reset on a new day; loss-streak cooldown re-triggered after one loss | Daily halt resets at UTC midnight (drawdown halt stays); streak counter resets on cooldown |
| broker | A gap through the stop was filled at the stop price (too optimistic) | Stops fill at the current bid |
| broker | `highest` was tracked but never used; `check_exits` was dead code | Trailing stop (breakeven at +1R, trails 1R behind) and `check_exits` is the only exit path |
| main | `closeall` ran on the input thread and mutated state while the loop ran; `pnl:.4f` crashed on `None` | Commands go through a queue and run on the main thread |
| market_data | Leveraged-token filter `"UPUSDT"` also removed real coins such as JUPUSDT; stablecoin pairs polluted the list | Replaced by a stablecoin exclusion list |
| requirements | `loguru` was imported but not listed | Added |

## Efficiency
- Old: 1 order-book call per symbol per scan (~100 calls/min). New: **1** `get_orderbook_tickers` call gives every bid/ask, used for spreads, marks and exits.
- Candle data is fetched only for the top 10 stage-1 candidates.
- Positions are monitored every 10 s (was 60 s), the full scan stays at 60 s.
- SQLite: WAL mode, indexes, batched inserts, a lock for thread safety, and only evaluated candidates are stored.
- API calls retry with exponential back-off.

## Accuracy
- Two-stage score. Stage 1 (24h data): momentum (fades above +8% so extended moves are not chased), position in the day's range, log-scaled liquidity, spread quality. Stage 2 (5m candles): EMA9/EMA21 trend, Wilder RSI, 6-candle momentum. Final = average of both.
- Entries are ranked best-first instead of first-come in volume order.
- ATR-based stop (1.5 x ATR, clamped 0.8-3%) with target at 2.5 x stop; fixed 1%/2.5% is the fallback (`use_atr_stops=False`).
- Entry reference is the ask, not the last price.
- Open positions and cash are restored from SQLite after a restart.
- Config is validated on start.

## Default changes
`max_spread_percent` 0.50 -> 0.15, `take_profit_pct` 2.0 -> 2.5, `min_risk_reward` 2.0 (gross) -> 1.5 (net of costs).

## Tests
`pip install -r requirements-dev.txt && python -m pytest tests` (16 tests: RSI/ATR values, sizing, cost-adjusted R:R, halts, cooldown, recovery, broker accounting, restart, end-to-end simulation invariants).
