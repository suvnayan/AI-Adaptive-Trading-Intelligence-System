# ==========================================================
# AI MICRO TRADING ASSISTANT
# BEGINNER VERSION
# ==========================================================

import os
import time
import sqlite3
import requests
import pandas as pd

from dotenv import load_dotenv
from binance.client import Client
from loguru import logger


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
PRICE_CHANGE_THRESHOLD = 1.0
SCAN_INTERVAL_SECONDS = 60

MAX_DAILY_LOSS_PERCENT = 2
MAX_TRADE_RISK_PERCENT = 1


# ==========================================================
# LOGGER SETUP
# ==========================================================

logger.add(
    "trading.log",
    rotation="10 MB",
    retention="10 days",
    level="INFO"
)

logger.info("System started")


# ==========================================================
# DATABASE SETUP
# ==========================================================

conn = sqlite3.connect(
    "trading.db",
    check_same_thread=False
)

cursor = conn.cursor()

cursor.execute(
    """
    CREATE TABLE IF NOT EXISTS signals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        symbol TEXT,
        signal TEXT,
        change_percent REAL,
        volume REAL,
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
# GET ALL MARKET DATA
# ==========================================================

def get_all_tickers():

    try:

        tickers = client.get_ticker()

        return tickers

    except Exception as e:

        logger.error(f"Market fetch error: {e}")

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

    top_pairs = sorted_pairs[:limit]

    logger.info(f"Scanned top {limit} volume pairs")

    return top_pairs


# ==========================================================
# MOMENTUM SCANNER
# ==========================================================

def find_momentum_assets():

    top_pairs = get_top_volume_symbols(
        TOP_SYMBOL_LIMIT
    )

    strong_assets = []

    for ticker in top_pairs:

        try:

            symbol = ticker["symbol"]

            change_percent = float(
                ticker["priceChangePercent"]
            )

            volume = float(
                ticker["quoteVolume"]
            )

            if abs(change_percent) >= PRICE_CHANGE_THRESHOLD:

                strong_assets.append({
                    "symbol": symbol,
                    "change": change_percent,
                    "volume": volume
                })

        except Exception as e:

            logger.error(f"Momentum scan error: {e}")

    strong_assets = sorted(
        strong_assets,
        key=lambda x: abs(x["change"]),
        reverse=True
    )

    return strong_assets


# ==========================================================
# SAVE SIGNAL TO DATABASE
# ==========================================================

def save_signal(
    symbol,
    signal,
    change_percent,
    volume
):

    try:

        cursor.execute(
            """
            INSERT INTO signals(
                symbol,
                signal,
                change_percent,
                volume
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                symbol,
                signal,
                change_percent,
                volume
            )
        )

        conn.commit()

        logger.info(f"Signal saved: {symbol}")

    except Exception as e:

        logger.error(f"Database save error: {e}")


# ==========================================================
# RISK MANAGER
# ==========================================================

class RiskManager:

    def __init__(self):

        self.daily_loss_percent = 0

        self.max_daily_loss = MAX_DAILY_LOSS_PERCENT

        self.max_trade_risk = MAX_TRADE_RISK_PERCENT

    def can_trade(self):

        if self.daily_loss_percent >= self.max_daily_loss:

            logger.warning(
                "Trading stopped due to daily loss limit"
            )

            return False

        return True

    def calculate_position_size(
        self,
        capital,
        stop_loss_percent
    ):

        risk_amount = (
            capital * self.max_trade_risk
        ) / 100

        position_size = (
            risk_amount / stop_loss_percent
        )

        return round(position_size, 2)


# ==========================================================
# MARKET SCANNER LOOP
# ==========================================================

def run_market_scanner():

    logger.info("Market scanner started")

    risk_manager = RiskManager()

    while True:

        try:

            if not risk_manager.can_trade():

                logger.warning("Trading disabled")

                time.sleep(60)

                continue

            momentum_assets = find_momentum_assets()

            print("\n===================================")
            print("TOP MOMENTUM ASSETS")
            print("===================================")

            for asset in momentum_assets[:10]:

                symbol = asset["symbol"]
                change = asset["change"]
                volume = asset["volume"]

                print(
                    f"{symbol} | "
                    f"Change: {change:.2f}% | "
                    f"Volume: {volume:.2f}"
                )

                message = (
                    f"🚀 Momentum Alert\n\n"
                    f"Symbol: {symbol}\n"
                    f"24h Change: {change:.2f}%\n"
                    f"Volume: {volume:.2f}"
                )

                send_telegram_message(message)

                save_signal(
                    symbol=symbol,
                    signal="momentum",
                    change_percent=change,
                    volume=volume
                )

            print(
                f"\nWaiting {SCAN_INTERVAL_SECONDS} seconds..."
            )

            time.sleep(SCAN_INTERVAL_SECONDS)

        except Exception as e:

            logger.error(f"Main loop error: {e}")

            time.sleep(10)


# ==========================================================
# VIEW RECENT SIGNALS
# ==========================================================

def show_recent_signals():

    try:

        query = (
            "SELECT * FROM signals "
            "ORDER BY timestamp DESC LIMIT 20"
        )

        df = pd.read_sql(query, conn)

        print("\n===================================")
        print("RECENT SIGNALS")
        print("===================================")

        print(df)

    except Exception as e:

        logger.error(f"Dashboard error: {e}")


# ==========================================================
# MAIN PROGRAM
# ==========================================================

if __name__ == "__main__":

    print("\n===================================")
    print("AI MICRO TRADING ASSISTANT")
    print("===================================")

    print("\n1. Market Scanner")
    print("2. View Recent Signals")

    choice = input("\nEnter choice: ")

    if choice == "1":

        run_market_scanner()

    elif choice == "2":

        show_recent_signals()

    else:

        print("Invalid choice")
