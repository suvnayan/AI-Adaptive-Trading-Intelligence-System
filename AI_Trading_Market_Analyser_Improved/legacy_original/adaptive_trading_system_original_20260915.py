# ==========================================================
# AI ADAPTIVE TRADING INTELLIGENCE SYSTEM
# INNOVATIVE BEGINNER VERSION
# ==========================================================

"""
NEW FEATURES ADDED:
- Opportunity Scoring Engine
- Liquidity Intelligence
- Market Regime Detection
- Trade Rejection System
- Explainable AI-Style Alerts
- Adaptive Filtering

THIS IS DIFFERENT FROM THE PREVIOUS VERSION.

OLD VERSION:
- Simple momentum scanner

NEW VERSION:
- Intelligent opportunity ranking system
"""

# ==========================================================
# IMPORTS
# ==========================================================

import os
import time
import sqlite3
import requests
import pandas as pd
import threading

from dotenv import load_dotenv
from binance.client import Client
from loguru import logger
from market_filter import evaluate_market

# ==========================================================
# LOAD ENVIRONMENT VARIABLES
# ==========================================================

load_dotenv()


# ==========================================================
# API KEYS
# INSERT KEYS INSIDE .env FILE
# ==========================================================

BINANCE_API_KEY = os.getenv("BINANCE_API_KEY")
BINANCE_SECRET_KEY = os.getenv("BINANCE_SECRET_KEY")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


# ==========================================================
# SYSTEM SETTINGS
# ==========================================================

TOP_SYMBOL_LIMIT = 100
SCAN_INTERVAL_SECONDS = 60
PRICE_CHANGE_THRESHOLD = 1.0
MAX_DAILY_LOSS_PERCENT = 1
MAX_TRADE_RISK_PERCENT = 0.5
STARTING_BALANCE = 10000
RISK_PER_TRADE_PERCENT = 0.5


# ==========================================================
# ADVANCED LIVE PAPER TRADING SETTINGS
# ==========================================================



STOP_LOSS_PERCENT = 0.13

TRAILING_TRIGGER_PERCENT = 0.3

TRAILING_LOCK_PERCENT = 0.15

TRAILING_DROP_PERCENT = 0.15

PRICE_CHECK_INTERVAL = 5

MAX_OPEN_TRADES = 25

DAILY_MAX_LOSS_PERCENT = 3

# ==========================================================
# OPPORTUNITY ENGINE SETTINGS
# ==========================================================

MIN_VOLUME_USDT = 20_000_000

MAX_ACCEPTABLE_SPREAD = 2

OPPORTUNITY_SCORE_THRESHOLD = 65


# ==========================================================
# LOGGER SETUP
# ==========================================================


from datetime import datetime

log_filename = (
    f"logs/trading_"
    f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
)

logger.add(
    log_filename,
    rotation="10 MB",
    retention="10 days",
    level="INFO"
)

logger.info("Adaptive trading system started")


# ==========================================================
# DATABASE SETUP
# ==========================================================

conn = sqlite3.connect(
    "adaptive_trading.db",
    check_same_thread=False
)

cursor = conn.cursor()

cursor.execute(
    """
    CREATE TABLE IF NOT EXISTS opportunities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        symbol TEXT,
        score REAL,
        change_percent REAL,
        volume REAL,
        spread REAL,
        volatility REAL,
        regime TEXT,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """
)

conn.commit()

logger.info("Database initialized")


# ==========================================================
# BINANCE CLIENT
# ==========================================================

try:

    client = Client(
        BINANCE_API_KEY,
        BINANCE_SECRET_KEY
    )

    logger.info("Connected to Binance")

except Exception as e:

    logger.error(f"Binance connection failed: {e}")

    client = None


# ==========================================================
# TELEGRAM ALERT FUNCTION
# ==========================================================

def send_telegram_message(message):

    try:

        url = (
            f"https://api.telegram.org/bot"
            f"{TELEGRAM_BOT_TOKEN}/sendMessage"
        )

        payload = {
            "chat_id": TELEGRAM_CHAT_ID,
            "text": message
        }

        response = requests.post(
            url,
            json=payload
        )

        logger.info("Telegram alert sent")

        return response.json()

    except Exception as e:

        logger.error(f"Telegram error: {e}")


# ==========================================================
# GET MARKET DATA
# ==========================================================

def get_all_tickers():

    try:

        return client.get_ticker()

    except Exception as e:

        logger.error(f"Ticker fetch error: {e}")

        return []


# ==========================================================
# GET TOP VOLUME PAIRS
# ==========================================================

def get_top_volume_symbols(limit=100):

    tickers = get_all_tickers()

    usdt_pairs = [
        ticker for ticker in tickers
        if ticker["symbol"].endswith("USDT")
    ]

    sorted_pairs = sorted(
        usdt_pairs,
        key=lambda x: float(x["quoteVolume"]),
        reverse=True
    )

    return sorted_pairs[:limit]


# ==========================================================
# LIQUIDITY HEALTH CHECK
# ==========================================================

def liquidity_health_check(volume, spread):

    if volume < MIN_VOLUME_USDT:

        return False, "Low liquidity"

    if spread > MAX_ACCEPTABLE_SPREAD:

        return False, "Spread too high"

    return True, "Healthy"


# ==========================================================
# MARKET REGIME DETECTOR
# ==========================================================

def detect_market_regime(change_percent):

    if abs(change_percent) >= 5:

        return "HIGH VOLATILITY"

    elif abs(change_percent) >= 2:

        return "TRENDING"

    else:

        return "RANGING"


# ==========================================================
# OPPORTUNITY SCORING ENGINE
# ==========================================================

def calculate_opportunity_score(
    change_percent,
    volume,
    spread,
    volatility
):

    score = 0

    # MOMENTUM SCORE

    momentum_score = min(
        abs(change_percent) * 10,
        30
    )

    score += momentum_score

    # LIQUIDITY SCORE

    if volume >= 50_000_000:

        score += 30

    elif volume >= 10_000_000:

        score += 20

    elif volume >= 5_000_000:

        score += 10

    # SPREAD SCORE

    if spread <= 0.1:

        score += 25

    elif spread <= 0.3:

        score += 15

    elif spread <= 0.5:

        score += 5

    # VOLATILITY SCORE

    if volatility < 1:
        volatility_score = 0

    elif volatility < 2:
        volatility_score = 10

    else:
        volatility_score = 15

    score += volatility_score
    return round(score, 2)


# ==========================================================
# HISTORICAL PATTERN COMPARISON ENGINE
# ==========================================================

def historical_pattern_confidence(
    symbol,
    change_percent,
    volume,
    spread,
    volatility
):

    try:

        # GET PREVIOUS DATA OF SAME SYMBOL

        cursor.execute(
            """
            SELECT
                change_percent,
                volume,
                spread,
                volatility,
                score
            FROM opportunities
            WHERE symbol = ?
            """,
            (symbol,)
        )

        rows = cursor.fetchall()

        # NOT ENOUGH DATA YET

        if len(rows) < 10:

            return 50

        similarities = []

        for row in rows:

            old_change = row[0]
            old_volume = row[1]
            old_spread = row[2]
            old_volatility = row[3]
            old_score = row[4]

            # MANHATTAN DISTANCE

            distance = (

                abs(change_percent - old_change)

                +

                abs((volume - old_volume) / 1_000_000)

                +

                abs(spread - old_spread) * 10

                +

                abs(volatility - old_volatility)

            )

            similarities.append({

                "distance": distance,
                "historical_score": old_score
            })

        # SORT MOST SIMILAR PATTERNS

        similarities = sorted(
            similarities,
            key=lambda x: x["distance"]
        )

        top_matches = similarities[:10]

        # AVERAGE HISTORICAL SCORE

        avg_score = sum(
            item["historical_score"]
            for item in top_matches
        ) / len(top_matches)

        return round(avg_score, 2)

    except Exception as e:

        logger.error(
            f"Historical pattern engine error: {e}"
        )

        return 50

# ==========================================================
# SAVE OPPORTUNITY
# ==========================================================

def save_opportunity(
    symbol,
    score,
    change_percent,
    volume,
    spread,
    volatility,
    regime
):

    try:

        cursor.execute(
            """
            INSERT INTO opportunities(
                symbol,
                score,
                change_percent,
                volume,
                spread,
                volatility,
                regime
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                symbol,
                score,
                change_percent,
                volume,
                spread,
                volatility,
                regime
            )
        )

        conn.commit()

        logger.info(f"Opportunity saved: {symbol}")

    except Exception as e:

        logger.error(f"Database error: {e}")


# ==========================================================
# ADVANCED OPPORTUNITY SCANNER
# ==========================================================

def find_opportunities():

    top_pairs = get_top_volume_symbols(
        TOP_SYMBOL_LIMIT
    )

    opportunities = []

    for ticker in top_pairs:

        try:

            symbol = ticker["symbol"]

            change_percent = float(
                ticker["priceChangePercent"]
            )

            volume = float(
                ticker["quoteVolume"]
            )

            high_price = float(
                ticker["highPrice"]
            )

            low_price = float(
                ticker["lowPrice"]
            )

            last_price = float(
                ticker["lastPrice"]
            )

            # SIMPLE VOLATILITY ESTIMATION

            volatility = (
                (high_price - low_price)
                / last_price
            ) * 100

            # SIMULATED SPREAD ESTIMATION

            spread = volatility * 0.1

            # MICROTRADING FILTERS

            if volatility < 0.15:
                continue
            
            if abs(change_percent) < 0.3:
                continue
            
            # LIQUIDITY CHECK

            valid_trade, reason = liquidity_health_check(
                volume,
                spread
            )

            if not valid_trade:

                logger.warning(
                    f"Rejected {symbol}: {reason}"
                )

                continue

            # MARKET REGIME

            regime = detect_market_regime(
                change_percent
            )

            # REAL-TIME OPPORTUNITY SCORE


            current_score = calculate_opportunity_score(
                change_percent,
                volume,
                spread,
                volatility
            )

            # HISTORICAL PATTERN CONFIDENCE


            historical_score = historical_pattern_confidence(
                symbol,
                change_percent,
                volume,
                spread,
                volatility
            )


            # FINAL HYBRID AI SCORE
                        
            score = (
            
                current_score * 0.7

                +

                historical_score * 0.3

            )

            score = round(score, 2)

            if score >= OPPORTUNITY_SCORE_THRESHOLD:

                opportunities.append({

                    "symbol": symbol,
                    "last_price": last_price,
                    "change": change_percent,
                    "volume": volume,
                    "spread": spread,
                    "volatility": volatility,
                    "score": score,
                    "regime": regime
                })

        except Exception as e:

            logger.error(f"Scanner error: {e}")

    opportunities = sorted(
        opportunities,
        key=lambda x: x["score"],
        reverse=True
    )

    return opportunities


# ==========================================================
# RISK MANAGER
# ==========================================================
class PaperAccount:

    def __init__(self):

        self.balance = STARTING_BALANCE

        self.start_balance = STARTING_BALANCE

        self.daily_loss_percent = 0

        self.open_positions = []

class RiskManager:

    def __init__(self, account):

        self.account = account

    def can_trade(self):

        if (
            self.account.daily_loss_percent
            >= MAX_DAILY_LOSS_PERCENT
        ):

            logger.warning(
                "Trading disabled due to daily loss"
            )

            return False

        return True

class TradeExecutor:

    def __init__(self, account):

        self.account = account

    def place_paper_trade(
        self,
        symbol,
        entry_price
    ):

        risk_amount = (
            self.account.balance
            * RISK_PER_TRADE_PERCENT
        ) / 100

        quantity = (risk_amount / entry_price)*5

        position = {

            "symbol": symbol,

            "entry_price": entry_price,

            "quantity": quantity
        }

        self.account.open_positions.append(
            position
        )

        logger.info(
            f"Paper trade opened: {symbol}"
        )

        return position

class PositionManager:

    def __init__(self, account):

        self.account = account

    def close_position(
        self,
        position,
        exit_price
    ):

        fee = (

            (
                position["entry_price"]
                * position["quantity"]
            )

            +

            (
                exit_price
                * position["quantity"]
            )

        ) * 0.001

        pnl = (
        
            (
                exit_price
                - position["entry_price"]
            )

            * position["quantity"]

        ) - fee

        if pnl < 0:

            RECOVERY_WATCHLIST[
                position["symbol"]
            ] = {
            
                "lowest_price": exit_price

            }

            logger.warning(
                f"{position['symbol']} added to recovery watchlist"
            )

        self.account.balance += pnl

        total_loss_percent = (

            (

                self.account.start_balance

                - self.account.balance

            )

            / self.account.start_balance

        ) * 100

        if total_loss_percent > 0:

            self.account.daily_loss_percent = (
                total_loss_percent
            )

        logger.info(
            f"Position closed. PnL: {pnl}"
        )

        self.account.open_positions.remove(
            position
        )


# ==========================================================
# PORTFOLIO TELEGRAM UPDATE
# ==========================================================

def send_portfolio_update(account):

    total_pnl = (
        account.balance
        - account.start_balance
    )

    message = (

        f"PORTFOLIO UPDATE\n\n"

        f"Current Balance: "
        f"{account.balance:.2f}\n"

        f"Starting Balance: "
        f"{account.start_balance:.2f}\n"

        f"Total PnL: "
        f"{total_pnl:.2f}\n"

        f"Open Trades: "
        f"{len(account.open_positions)}\n"

        f"Daily Loss %: "
        f"{account.daily_loss_percent:.2f}%"

    )

    send_telegram_message(message)


# ==========================================================
# ADVANCED LIVE POSITION MONITOR
# ==========================================================

def monitor_position(

    client,
    position_manager,
    account,
    position

):

    symbol = position["symbol"]

    entry_price = position["entry_price"]

    quantity = position["quantity"]

    

    stop_loss_price = (
        entry_price
        * (1 - STOP_LOSS_PERCENT / 100)
    )

    trailing_trigger_price = (
        entry_price
        * (1 + TRAILING_TRIGGER_PERCENT / 100)
    )

    trailing_active = False

    highest_price = entry_price

    logger.info(
        f"Monitoring {symbol}"
    )

    while True:

        try:

            ticker = client.get_symbol_ticker(
                symbol=symbol
            )

            current_price = float(
                ticker["price"]
            )
            if current_price > highest_price:
                highest_price = current_price

            trailing_stop_price = (
                highest_price
                * (1 - TRAILING_DROP_PERCENT / 100)
            )

            pnl_percent = (

                (
                    current_price
                    - entry_price
                )

                / entry_price

            ) * 100

            print(

                f"{symbol} | "
                f"Price: {current_price:.4f} | "
                f"PnL: {pnl_percent:.2f}% | "
                f"Balance: {account.balance:.2f}"

            )

            # ==============================================
            # TRAILING STOP ACTIVATION
            # ==============================================

            if (

                current_price

                >= trailing_trigger_price

                and not trailing_active

            ):

                trailing_active = True

                stop_loss_price = (

                    entry_price

                    * (

                        1

                        + TRAILING_LOCK_PERCENT / 100

                    )

                )

                logger.info(
                    f"{symbol} trailing stop activated"
                )

            
            # ==============================================
            # STOP LOSS
            # ==============================================

            if current_price <= stop_loss_price:

                pnl = (
                    (current_price - entry_price)
                    * quantity
                )

                position_manager.close_position(
                    position,
                    current_price
                )

                send_telegram_message(
                    f"STOP LOSS HIT\n\n"
                    f"Symbol: {symbol}\n"
                    f"PnL: {pnl:.2f}\n"
                    f"Balance: {account.balance:.2f}"
                )

                break
            # ==============================================
            # PROFIT TRAILING EXIT
            # ==============================================
            
            elif (
                current_price <= trailing_stop_price
                and highest_price > entry_price
            ):
            
                pnl = (
                    (current_price - entry_price)
                    * quantity
                )
            
                position_manager.close_position(
                    position,
                    current_price
                )
            
                send_telegram_message(
                    f"TRAILING PROFIT EXIT\n\n"
                    f"Symbol: {symbol}\n"
                    f"Highest Price: {highest_price:.4f}\n"
                    f"Exit Price: {current_price:.4f}\n"
                    f"PnL: {pnl:.2f}"
                )
            
                break
            time.sleep(
                PRICE_CHECK_INTERVAL
            )

        except Exception as e:

            logger.error(
                f"Monitor error: {e}"
            )
            time.sleep(5)
# ==========================================================
# BOT CONTROL SYSTEM
# ==========================================================

BOT_RUNNING = True

# ==========================================================
# MANUAL CONTROL SYSTEM
# ==========================================================

def manual_stop_listener(
    account,
    position_manager,
    client
):

    global BOT_RUNNING

    while True:

        command = input()

        # ==============================================
        # STOP ENTIRE BOT
        # ==============================================

        if command.lower() == "stop":

            BOT_RUNNING = False

            logger.warning(
                "Manual stop activated"
            )

            print("\nStopping bot safely...")

            break

        # ==============================================
        # CLOSE ALL OPEN POSITIONS
        # ==============================================

        elif command.lower() == "closeall":

            logger.warning(
                "Close all positions activated"
            )

            print("\nClosing all open trades...")

            try:

                for position in account.open_positions[:]:

                    ticker = client.get_symbol_ticker(
                        symbol=position["symbol"]
                    )

                    current_price = float(
                        ticker["price"]
                    )

                    pnl = (

                        (
                            current_price
                            - position["entry_price"]
                        )

                        * position["quantity"]

                    )

                    position_manager.close_position(
                        position,
                        current_price
                    )

                    print(
                        f"Closed "
                        f"{position['symbol']} "
                        f"| PnL: {pnl:.2f}"
                    )

                send_portfolio_update(account)

                print("\nAll positions closed.")

            except Exception as e:

                logger.error(
                    f"Close all error: {e}"
                )

# ==========================================================
# RECOVERY RE-ENTRY SYSTEM
# ==========================================================

def recovery_signal(
    symbol,
    current_price
):

    if symbol not in RECOVERY_WATCHLIST:
        return True

    data = RECOVERY_WATCHLIST[symbol]

    if current_price < data["lowest_price"]:

        data["lowest_price"] = current_price

        return False

    rebound_percent = (

        (
            current_price
            - data["lowest_price"]
        )

        / data["lowest_price"]

    ) * 100

    if rebound_percent >= RECOVERY_REBOUND_PERCENT:

        logger.info(
            f"{symbol} recovered"
        )

        del RECOVERY_WATCHLIST[symbol]

        return True

    return False

# ==========================================================
# MAIN MARKET LOOP
# ==========================================================

def run_scanner():

    logger.info("Opportunity scanner started")

    
    while BOT_RUNNING:

        try:

    

            if not risk_manager.can_trade():

                time.sleep(60)

                continue

            # ===========================
            # MARKET FILTER
            # ===========================
            market = evaluate_market(client)

            logger.info(
                f"Market Score: {market['score']} | {market['reason']}"
            )

            if not market["allow_trading"]:

                logger.warning(
                    "Market unhealthy. Waiting 5 minutes..."
                )

                time.sleep(300)

                continue

            # ===========================
            # START SCANNING
            # ===========================
            opportunities = find_opportunities()

            

            print("\n===================================")
            print("TOP AI OPPORTUNITIES")
            print("===================================")

            for asset in opportunities[:25]:

                symbol = asset["symbol"]
                entry_price = asset["last_price"]
                if not recovery_signal(
                    symbol,
                    entry_price
                ):

                    print(
                        f"{symbol} waiting for recovery"
                    )

                    continue
                
                
                score = asset["score"]
                change = asset["change"]
                volume = asset["volume"]
                spread = asset["spread"]
                volatility = asset["volatility"]
                regime = asset["regime"]

                print(
                    f"\n{symbol}"
                    f"\nScore: {score}"
                    f"\nChange: {change:.2f}%"
                    f"\nVolume: {volume:.2f}"
                    f"\nSpread: {spread:.4f}"
                    f"\nVolatility: {volatility:.2f}%"
                    f"\nRegime: {regime}"
                )

                # AI-STYLE EXPLANATION

                explanation = (
                    f"AI Opportunity Analysis\n\n"
                    f"Symbol: {symbol}\n"
                    f"Opportunity Score: {score}\n"
                    f"24h Change: {change:.2f}%\n"
                    f"Volume: {volume:.2f}\n"
                    f"Spread: {spread:.4f}\n"
                    f"Volatility: {volatility:.2f}%\n"
                    f"Market Regime: {regime}\n\n"
                    f"Reason:\n"
                    f"- Strong liquidity\n"
                    f"- Controlled spread\n"
                    f"- Momentum detected\n"
                    f"- Volatility acceptable"
                )

                send_telegram_message(explanation)

                # LIMIT MAX OPEN TRADES

                if len(account.open_positions) >= MAX_OPEN_TRADES:
                
                    logger.warning(
                        "Maximum open trades reached"
                    )
                
                    continue
                
                position = executor.place_paper_trade(
                symbol,
                entry_price
                )

                monitor_thread = threading.Thread(
                
                    target=monitor_position,

                    args=(
                    
                        client,
                        position_manager,
                        account,
                        position

                    )

                )
            
                monitor_thread.start()

                save_opportunity(
                    symbol,
                    score,
                    change,
                    volume,
                    spread,
                    volatility,
                    regime
                )

            print(
                f"\nWaiting {SCAN_INTERVAL_SECONDS} seconds..."
            )

            time.sleep(SCAN_INTERVAL_SECONDS)

        except Exception as e:

            logger.error(f"Main loop error: {e}")

            time.sleep(10)


# ==========================================================
# VIEW RECENT OPPORTUNITIES
# ==========================================================

def show_recent_opportunities():

    try:

        query = (
            "SELECT * FROM opportunities "
            "ORDER BY timestamp DESC LIMIT 20"
        )

        df = pd.read_sql(query, conn)

        print("\n===================================")
        print("RECENT OPPORTUNITIES")
        print("===================================")

        print(df)

    except Exception as e:

        logger.error(f"View error: {e}")

# ==========================================================
# GLOBAL TRADING OBJECTS
# ==========================================================

account = PaperAccount()

risk_manager = RiskManager(account)

executor = TradeExecutor(account)

position_manager = PositionManager(account)

RECOVERY_WATCHLIST = {}

RECOVERY_REBOUND_PERCENT = 0.50


# ==========================================================
# MAIN PROGRAM
# ==========================================================

if __name__ == "__main__":

    print("\n===================================")
    print("AI ADAPTIVE TRADING INTELLIGENCE")
    print("===================================")

    print("\n1. Run Opportunity Scanner")
    print("2. View Recent Opportunities")

    choice = input("\nEnter choice: ")

    if choice == "1":

        stop_thread = threading.Thread(

            target=manual_stop_listener,

            args=(
                account,
                position_manager,
                client
            )

        )

        stop_thread.daemon = True

        stop_thread.start()

        run_scanner()

    elif choice == "2":

        show_recent_opportunities()

    else:

        print("Invalid choice")
