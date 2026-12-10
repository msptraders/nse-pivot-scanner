import json
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
import yfinance as yf

DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK", "")
IST = ZoneInfo("Asia/Kolkata")
MONTH_KEY = datetime.now(IST).strftime("%Y-%m")

# Current Nifty 50 constituents (December 2026).
WATCHLIST = [
    "ADANIENT", "ADANIPORTS", "APOLLOHOSP", "ASIANPAINT", "AXISBANK",
    "BAJAJ-AUTO", "BAJFINANCE", "BAJAJFINSV", "BEL", "BHARTIARTL",
    "BSE", "CIPLA", "COALINDIA", "DRREDDY", "EICHERMOT",
    "ETERNAL", "GRASIM", "HCLTECH", "HDFCBANK", "HDFCLIFE",
    "HINDALCO", "HINDUNILVR", "ICICIBANK", "INFY", "INDIGO",
    "ITC", "JIOFIN", "JSWSTEEL", "KOTAKBANK", "LT",
    "M&M", "MARUTI", "MAXHEALTH", "NESTLEIND", "NTPC",
    "ONGC", "POWERGRID", "RELIANCE", "SBILIFE", "SHRIRAMFIN",
    "SBIN", "SUNPHARMA", "TCS", "TATACONSUM", "TMPV",
    "TATASTEEL", "TECHM", "TITAN", "TRENT", "ULTRACEMCO",
]

STATE_FILE = "alerted.json"
CPR_GROUP = {"TC", "BC", "CP"}
ALL_LEVELS = ["BC", "CP", "TC", "PrevHigh", "PrevLow", "R125", "S125", "H3", "L3"]
SMA_KEY = "SMA200_1H"

def calculate_levels(prev_high, prev_low, prev_close):
    pivot = (prev_high + prev_low + prev_close) / 3
    bc = (prev_high + prev_low) / 2
    tc = (2 * pivot) - bc
    price_range = prev_high - prev_low
    return {
        "BC": bc,
        "CP": pivot,
        "TC": tc,
        "PrevHigh": prev_high,
        "PrevLow": prev_low,
        "R125": prev_high + price_range * 0.25,
        "S125": prev_low - price_range * 0.25,
        "H3": prev_close + price_range * 1.1 / 4,
        "L3": prev_close - price_range * 1.1 / 4,
    }

def get_monthly_levels(symbol):
    history = yf.Ticker(f"{symbol}.NS").history(period="5mo", interval="1mo")
    if len(history) < 2:
        return None

    last_bar = history.index[-1]
    now = datetime.now(IST)
    if last_bar.year == now.year and last_bar.month == now.month:
        previous_month = history.iloc[-2]
    else:
        previous_month = history.iloc[-1]

    return calculate_levels(
        float(previous_month["High"]),
        float(previous_month["Low"]),
        float(previous_month["Close"]),
    )

def get_live_price(symbol):
    history = yf.Ticker(f"{symbol}.NS").history(period="1d", interval="1m")
    if history.empty:
        return None
    return float(history["Close"].iloc[-1])

def get_sma200_cross(symbol):
    # 60 days of 1h candles = enough for 200 SMA.
    history = yf.Ticker(f"{symbol}.NS").history(period="60d", interval="60m")
    if len(history) < 203:
        return None

    closes = history["Close"]
    sma200 = closes.rolling(200).mean()

    # Use last 2 CLOSED 1h candles.
    # -1 = live forming candle, -2 = last closed, -3 = previous closed.
    prev_close = float(closes.iloc[-3])
    curr_close = float(closes.iloc[-2])
    prev_sma = float(sma200.iloc[-3])
    curr_sma = float(sma200.iloc[-2])

    if prev_close < prev_sma and curr_close >= curr_sma:
        return ("UP", curr_close, curr_sma)
    if prev_close > prev_sma and curr_close <= curr_sma:
        return ("DOWN", curr_close, curr_sma)
    return None

def send_alert(symbol, level, direction):
    title = f"{symbol} has tested monthly {level}."
    embed = {
        "title": title,
        "color": 0x2ECC71 if direction == "UP" else 0xE74C3C,
    }
    payload = {"username": "MSP Pivot Scanner", "embeds": [embed]}
    print(title)

    if DISCORD_WEBHOOK:
        response = requests.post(DISCORD_WEBHOOK, json=payload, timeout=15)
        response.raise_for_status()

def send_sma_alert(symbol, direction, price, sma_value):
    title = f"{symbol} has crossed 1H 200 SMA {direction}."
    embed = {
        "title": title,
        "color": 0x2ECC71 if direction == "UP" else 0xE74C3C,
    }
    payload = {"username": "MSP Pivot Scanner", "embeds": [embed]}
    print(title)

    if DISCORD_WEBHOOK:
        response = requests.post(DISCORD_WEBHOOK, json=payload, timeout=15)
        response.raise_for_status()

def load_state():
    if not os.path.exists(STATE_FILE):
        return {}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as state_file:
            return json.load(state_file)
    except (OSError, json.JSONDecodeError):
        return {}

def main():
    state = load_state()

    for symbol in WATCHLIST:
        try:
            levels = get_monthly_levels(symbol)
            if not levels:
                print(f"No monthly data for {symbol}")
                continue

            live_price = get_live_price(symbol)
            if live_price is None:
                print(f"No live price for {symbol}")
                continue

            symbol_state = state.get(symbol, {})

            # If any CPR level has alerted this month, all other CPR levels
            # remain muted for this stock until the next calendar month.
            cpr_hit = next(
                (
                    level for level in CPR_GROUP
                    if symbol_state.get(level, {}).get("last_alert_month") == MONTH_KEY
                ),
                None,
            )

            for level in ALL_LEVELS:
                level_price = levels[level]
                level_state = symbol_state.get(level, {})
                previous_side = level_state.get("side")
                last_alert_month = level_state.get("last_alert_month")
                current_side = "above" if live_price >= level_price else "below"

                # First observation establishes a baseline; it does not alert.
                if previous_side is None:
                    symbol_state[level] = {
                        "side": current_side,
                        "last_alert_month": last_alert_month,
                    }
                    continue

                if current_side != previous_side:
                    if last_alert_month == MONTH_KEY:
                        print(f"{symbol} {level}: already alerted in {MONTH_KEY}")
                    elif level in CPR_GROUP and cpr_hit is not None:
                        print(f"{symbol} {level}: muted; CPR {cpr_hit} already alerted in {MONTH_KEY}")
                    else:
                        direction = "UP" if current_side == "above" else "DOWN"
                        send_alert(symbol, level, direction)
                        last_alert_month = MONTH_KEY
                        if level in CPR_GROUP:
                            cpr_hit = level

                symbol_state[level] = {
                    "side": current_side,
                    "last_alert_month": last_alert_month,
                }

            # --- NEW: 1H 200 SMA cross, only first cross per month ---
            sma_state = symbol_state.get(SMA_KEY, {})
            if sma_state.get("last_alert_month") == MONTH_KEY:
                print(f"{symbol} SMA200_1H: already alerted in {MONTH_KEY}")
            else:
                cross = get_sma200_cross(symbol)
                if cross is not None:
                    direction, price, sma_value = cross
                    send_sma_alert(symbol, direction, price, sma_value)
                    sma_state = {"last_alert_month": MONTH_KEY}
                symbol_state[SMA_KEY] = sma_state

            new_symbol_state = {
                level: symbol_state[level]
                for level in ALL_LEVELS
                if level in symbol_state
            }
            if SMA_KEY in symbol_state:
                new_symbol_state[SMA_KEY] = symbol_state[SMA_KEY]
            state[symbol] = new_symbol_state
            time.sleep(0.3)

        except Exception as error:
            print(f"Error scanning {symbol}: {error}")

    with open(STATE_FILE, "w", encoding="utf-8") as state_file:
        json.dump(state, state_file, indent=2, sort_keys=True)

    print(f"Scanner complete: {MONTH_KEY} IST")

if __name__ == "__main__":
    main()
