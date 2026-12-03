import os
import json
import time
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf
import requests

# ========================================================
# JS MASTER CRYPTO FUTURES BOT (EMA 9/15 + S/R CHANNEL)
# Data: Binance Real-Time API (Primary) + Yahoo (Backup)
# ========================================================

BASE_DIR = Path(__file__).resolve().parent

TOKEN = os.getenv("TELEGRAM_TOKEN", "9221211203:AAFTZf2XXYeUOKQm8rKda-oghMwxUtTgtcA").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "8614440597").strip()

STATE_FILE = BASE_DIR / "crypto_state.json"
IST = timezone(timedelta(hours=5, minutes=30))

MAX_DAILY_SIGNALS = 6
COOLDOWN_HOURS = 6  # Ek coin par 6 ghante tak repeat signal nahi aayega

# Top 25 Liquid Crypto Futures Pairs (Pair_Name: Yahoo_Fallback_Symbol)
CRYPTO_PAIRS = {
    "BTCUSDT": "BTC-USD",
    "ETHUSDT": "ETH-USD",
    "SOLUSDT": "SOL-USD",
    "BNBUSDT": "BNB-USD",
    "XRPUSDT": "XRP-USD",
    "DOGEUSDT": "DOGE-USD",
    "ADAUSDT": "ADA-USD",
    "AVAXUSDT": "AVAX-USD",
    "LINKUSDT": "LINK-USD",
    "DOTUSDT": "DOT-USD",
    "SUIUSDT": "SUI20947-USD",
    "NEARUSDT": "NEAR-USD",
    "APTUSDT": "APT21794-USD",
    "ARBUSDT": "ARB11841-USD",
    "OPUSDT": "OP-USD",
    "INJUSDT": "INJ-USD",
    "RENDERUSDT": "RENDER-USD",
    "FETUSDT": "FET-USD",
    "LTCUSDT": "LTC-USD",
    "BCHUSDT": "BCH-USD",
    "UNIUSDT": "UNI7083-USD",
    "ATOMUSDT": "ATOM-USD",
    "FILUSDT": "FIL-USD",
    "TRXUSDT": "TRX-USD",
    "TONUSDT": "TON11419-USD"
}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)


# ========================================================
# TIME & STATE MANAGEMENT
# ========================================================

def now_ist():
    return datetime.now(IST)


def load_state():
    today_str = now_ist().strftime("%Y-%m-%d")
    default_state = {
        "date": today_str,
        "daily_count": 0,
        "cooldowns": {},
        "last_update_id": None
    }
    if not STATE_FILE.exists():
        return default_state
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if data.get("date") != today_str:
            data["date"] = today_str
            data["daily_count"] = 0
        data.setdefault("cooldowns", {})
        data.setdefault("last_update_id", None)
        return data
    except Exception:
        return default_state


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def is_in_cooldown(state, pair):
    last_ts = state["cooldowns"].get(pair)
    if last_ts is None:
        return False
    return (time.time() - last_ts) < (COOLDOWN_HOURS * 3600)


# ========================================================
# TELEGRAM
# ========================================================

def send_telegram(message):
    print(message)
    if not TOKEN or not CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    try:
        r = requests.post(
            url,
            json={"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"},
            timeout=15
        )
        r.raise_for_status()
    except Exception as e:
        logging.error("Telegram error: %s", e)


# ========================================================
# DUAL DATA ENGINE: BINANCE REAL-TIME + YAHOO BACKUP
# ========================================================

def fetch_binance_klines(symbol, interval="15m", limit=150):
    """Real-time crypto futures/spot candles directly from Binance API (0 delay)"""
    endpoints = [
        "https://fapi.binance.com/fapi/v1/klines",  # Futures API
        "https://api.binance.com/api/v3/klines"     # Spot API fallback
    ]
    for url in endpoints:
        try:
            r = requests.get(
                url,
                params={"symbol": symbol, "interval": interval, "limit": limit},
                timeout=8
            )
            if r.status_code != 200:
                continue
            raw = r.json()
            if not raw or len(raw) < 60:
                continue
            df = pd.DataFrame(raw, columns=[
                "open_time", "open", "high", "low", "close", "volume",
                "close_time", "qav", "trades", "tbbav", "tbqav", "ignore"
            ])
            for col in ["open", "high", "low", "close", "volume"]:
                df[col] = df[col].astype(float)
            df = df[["open", "high", "low", "close", "volume"]].iloc[:-1]  # Closed candles only
            return df.reset_index(drop=True), "Binance Live"
        except Exception:
            continue
    return None, None


def fetch_yahoo_klines(yf_symbol, interval="15m", period="7d"):
    """Backup data from Yahoo Finance"""
    try:
        df = yf.download(
            yf_symbol,
            interval=interval,
            period=period,
            progress=False,
            auto_adjust=True,
            threads=False
        )
        if df is None or df.empty:
            return None, None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.columns = [str(c).lower() for c in df.columns]
        req = ["open", "high", "low", "close", "volume"]
        if not all(c in df.columns for c in req):
            return None, None
        df = df[req].dropna()
        if len(df) > 2:
            df = df.iloc[:-1]
        if len(df) < 60:
            return None, None
        return df.reset_index(drop=True), "Yahoo Finance"
    except Exception:
        return None, None


def get_market_data(pair_name, yf_symbol, interval="15m"):
    df, src = fetch_binance_klines(pair_name, interval=interval, limit=150)
    if df is not None:
        return df, src
    period = "7d" if interval == "15m" else "30d"
    return fetch_yahoo_klines(yf_symbol, interval=interval, period=period)


# ========================================================
# INDICATORS: EMA 9/15 + S/R CHANNEL + ADX + VOLUME
# ========================================================

def add_indicators(df):
    c = df["close"]

    # EMA 9 & EMA 15 Crossover + Trend EMAs
    df["ema9"] = c.ewm(span=9, adjust=False).mean()
    df["ema15"] = c.ewm(span=15, adjust=False).mean()
    df["ema50"] = c.ewm(span=50, adjust=False).mean()

    # Support & Resistance Channel (20-candle Donchian/Price Channel)
    df["res_channel"] = df["high"].rolling(20).max().shift(1)
    df["sup_channel"] = df["low"].rolling(20).min().shift(1)
    df["mid_channel"] = (df["res_channel"] + df["sup_channel"]) / 2.0

    # RSI 14
    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi"] = 100 - (100 / (1 + rs))

    # ATR 14
    prev_c = c.shift(1)
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - prev_c).abs(),
        (df["low"] - prev_c).abs()
    ], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1/14, adjust=False).mean()

    # ADX 14 (Fake sideways market filter)
    up = df["high"].diff()
    dn = -df["low"].diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    pdi = 100 * pdm.ewm(alpha=1/14, adjust=False).mean() / df["atr"].replace(0, np.nan)
    mdi = 100 * mdm.ewm(alpha=1/14, adjust=False).mean() / df["atr"].replace(0, np.nan)
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    df["adx"] = dx.ewm(alpha=1/14, adjust=False).mean()

    # Volume Surge
    df["vol_ma"] = df["volume"].rolling(20).mean()
    df["vol_ratio"] = df["volume"] / df["vol_ma"].replace(0, np.nan)

    return df


def ema_9_15_crossed(df, direction="LONG", lookback=3):
    """Check if EMA 9 crossed EMA 15 within last 1-3 closed candles"""
    for i in range(1, lookback + 1):
        cur = df.iloc[-i]
        prev = df.iloc[-i - 1]
        if direction == "LONG":
            if prev["ema9"] <= prev["ema15"] and cur["ema9"] > cur["ema15"]:
                return True
        else:
            if prev["ema9"] >= prev["ema15"] and cur["ema9"] < cur["ema15"]:
                return True
    return False


def format_price(price):
    if price >= 1000:
        return f"{price:,.2f}"
    elif price >= 1:
        return f"{price:.4f}"
    else:
        return f"{price:.6f}"


# ========================================================
# PAKKA CONFIRMATION ENGINE (EMA 9/15 + S/R CHANNEL)
# ========================================================

def analyze_pair(pair_name, yf_symbol):
    df_15m, src = get_market_data(pair_name, yf_symbol, interval="15m")
    df_1h, _ = get_market_data(pair_name, yf_symbol, interval="1h")

    if df_15m is None or df_1h is None:
        return None

    df_15m = add_indicators(df_15m)
    df_1h = add_indicators(df_1h)

    c15 = df_15m.iloc[-1]
    c1h = df_1h.iloc[-1]

    req = ["ema9", "ema15", "ema50", "res_channel", "sup_channel", "rsi", "atr", "adx", "vol_ratio"]
    if any(pd.isna(c15[k]) for k in req) or pd.isna(c1h["ema50"]):
        return None

    # 1. Anti-Fake Trend & Volume Filter
    if c15["adx"] < 21.0 or c15["vol_ratio"] < 1.25:
        return None

    # 2. Candle Body Strength (Reject fake wicks)
    c_range = c15["high"] - c15["low"]
    c_body = abs(c15["close"] - c15["open"])
    if c_range <= 0 or (c_body / c_range) < 0.45:
        return None

    # 3. Higher Timeframe (1H) Trend Alignment
    h1_bull = c1h["close"] > c1h["ema50"] and c1h["ema9"] > c1h["ema15"]
    h1_bear = c1h["close"] < c1h["ema50"] and c1h["ema9"] < c1h["ema15"]

    # 4. S/R Channel Confirmation
    sr_long_ok = (c15["close"] >= c15["res_channel"] * 0.998) or (
        c15["close"] > c15["mid_channel"] and c15["low"] <= c15["mid_channel"] * 1.003
    )
    sr_short_ok = (c15["close"] <= c15["sup_channel"] * 1.002) or (
        c15["close"] < c15["mid_channel"] and c15["high"] >= c15["mid_channel"] * 0.997
    )

    # 5. Final Confirmation: 1H Trend + EMA 9/15 Cross + S/R Channel + RSI
    long_confirmed = (
        h1_bull
        and ema_9_15_crossed(df_15m, "LONG", lookback=3)
        and c15["ema9"] > c15["ema15"] > c15["ema50"]
        and c15["close"] > c15["open"]
        and sr_long_ok
        and (53 <= c15["rsi"] <= 70)
    )

    short_confirmed = (
        h1_bear
        and ema_9_15_crossed(df_15m, "SHORT", lookback=3)
        and c15["ema9"] < c15["ema15"] < c15["ema50"]
        and c15["close"] < c15["open"]
        and sr_short_ok
        and (30 <= c15["rsi"] <= 47)
    )

    if not long_confirmed and not short_confirmed:
        return None

    is_long = long_confirmed
    entry = float(c15["close"])
    atr = float(c15["atr"])
    res_lvl = float(c15["res_channel"])
    sup_lvl = float(c15["sup_channel"])

    # Strength Score out of 10
    score = 7.0
    if c15["adx"] >= 27:
        score += 1.0
    if c15["vol_ratio"] >= 1.7:
        score += 1.0
    if (is_long and entry > res_lvl) or (not is_long and entry < sup_lvl):
        score += 1.0

    # Stop-Loss & Targets based on S/R Channel + ATR
    if is_long:
        sl = min(entry - 1.4 * atr, float(c15["mid_channel"]) - 0.3 * atr)
        risk = max(entry - sl, atr * 0.8)
        t1 = entry + (risk * 1.5)
        t2 = entry + (risk * 2.5)
        t3 = entry + (risk * 3.5)
        sr_status = f"Resistance Breakout (${format_price(res_lvl)})" if entry >= res_lvl else f"S/R Channel Support Bounce (${format_price(sup_lvl)} - ${format_price(res_lvl)})"
    else:
        sl = max(entry + 1.4 * atr, float(c15["mid_channel"]) + 0.3 * atr)
        risk = max(sl - entry, atr * 0.8)
        t1 = entry - (risk * 1.5)
        t2 = entry - (risk * 2.5)
        t3 = entry - (risk * 3.5)
        sr_status = f"Support Breakdown (${format_price(sup_lvl)})" if entry <= sup_lvl else f"S/R Channel Resistance Reject (${format_price(sup_lvl)} - ${format_price(res_lvl)})"

    sl_pct = abs((entry - sl) / entry) * 100

    return {
        "pair": pair_name,
        "direction": "LONG (BUY)" if is_long else "SHORT (SELL)",
        "is_long": is_long,
        "score": round(score, 1),
        "entry": format_price(entry),
        "sl": format_price(sl),
        "sl_pct": round(sl_pct, 2),
        "t1": format_price(t1),
        "t2": format_price(t2),
        "t3": format_price(t3),
        "sr_status": sr_status,
        "adx": round(float(c15["adx"]), 1),
        "rsi": round(float(c15["rsi"]), 1),
        "vol": round(float(c15["vol_ratio"]), 2),
        "source": src,
        "time": now_ist().strftime("%d-%m-%Y %I:%M %p IST")
    }


# ========================================================
# INSTANT SCANNER (SENDS ONLY CONFIRMED SIGNALS)
# ========================================================

def run_crypto_scan(state):
    remaining_quota = MAX_DAILY_SIGNALS - state["daily_count"]
    if remaining_quota <= 0:
        logging.info("Daily 6 confirmed signals quota complete.")
        return

    candidates = []
    for pair_name, yf_sym in CRYPTO_PAIRS.items():
        if is_in_cooldown(state, pair_name):
            continue
        sig = analyze_pair(pair_name, yf_sym)
        if sig:
            candidates.append(sig)

    if not candidates:
        logging.info("No fake-free confirmed setup right now. Waiting for next run.")
        return

    # Pick only the highest quality confirmed signals
    candidates.sort(key=lambda x: (-x["score"], -x["vol"]))
    selected = candidates[:remaining_quota]

    for sig in selected:
        state["daily_count"] += 1
        state["cooldowns"][sig["pair"]] = time.time()

        emoji = "🟢" if sig["is_long"] else "🔴"
        msg = (
            f"{emoji} <b>PAKKA CONFIRM SIGNAL ({state['daily_count']}/{MAX_DAILY_SIGNALS})</b>\n\n"
            f"🪙 Pair: <b>{sig['pair']}</b>\n"
            f"📈 Trade: <b>{sig['direction']}</b>\n"
            f"⭐ Accuracy Score: <b>{sig['score']}/10</b>\n"
            f"⚙️ Leverage: <b>3x - 5x Isolated</b>\n\n"
            f"🎯 Entry: <b>${sig['entry']}</b>\n"
            f"🛡️ Stop-Loss: <b>${sig['sl']}</b> (-{sig['sl_pct']}%)\n"
            f"✅ Target 1: <b>${sig['t1']}</b> (50% Book)\n"
            f"✅ Target 2: <b>${sig['t2']}</b> (SL to Entry)\n"
            f"✅ Target 3: <b>${sig['t3']}</b>\n\n"
            f"📐 Setup: <b>EMA 9/15 Cross + {sig['sr_status']}</b>\n"
            f"📊 Filter: 1H Trend OK | ADX {sig['adx']} | Vol {sig['vol']}x | RSI {sig['rsi']}\n"
            f"📡 Data: {sig['source']} | ⏰ {sig['time']}\n\n"
            f"⚠️ <i>Bina Stop-Loss trade na lein.</i>"
        )
        send_telegram(msg)


def main():
    state = load_state()
    run_crypto_scan(state)
    save_state(state)


if __name__ == "__main__":
    main()
