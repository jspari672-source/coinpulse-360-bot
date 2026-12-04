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
# COINPULSE 360 BOT (ACTIVE SMART CONFIRM + FAST TARGET-1)
# Strategy: EMA 9/15 Alignment/Cross + SR(10) + MACD + Supertrend/EMA50 + ADX > 15
# ========================================================

BASE_DIR = Path(__file__).resolve().parent

TOKEN = os.getenv("TELEGRAM_TOKEN", "9221211203:AAFTZf2XXYeUOKQm8rKda-oghMwxUtTgtcA").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "8614440597").strip()

STATE_FILE = BASE_DIR / "crypto_state.json"
IST = timezone(timedelta(hours=5, minutes=30))

COOLDOWN_HOURS = 2  # Ek coin par 2 ghante baad dobara signal aa sakta hai

# CoinDCX & CoinSwitch Liquid Crypto Futures/Spot Pairs (Pair_Name: Yahoo_Fallback)
CRYPTO_PAIRS = {
    "BTCUSDT": "BTC-USD",
    "ETHUSDT": "ETH-USD",
    "SOLUSDT": "SOL-USD",
    "BNBUSDT": "BNB-USD",
    "XRPUSDT": "XRP-USD",
    "DOGEUSDT": "DOGE-USD",
    "ADAUSDT": "ADA-USD",
    "TRXUSDT": "TRX-USD",
    "AVAXUSDT": "AVAX-USD",
    "TONUSDT": "TON11419-USD",
    "SHIBUSDT": "SHIB-USD",
    "LINKUSDT": "LINK-USD",
    "DOTUSDT": "DOT-USD",
    "BCHUSDT": "BCH-USD",
    "LTCUSDT": "LTC-USD",
    "NEARUSDT": "NEAR-USD",
    "SUIUSDT": "SUI20947-USD",
    "APTUSDT": "APT21794-USD",
    "UNIUSDT": "UNI7083-USD",
    "ICPUSDT": "ICP-USD",
    "HBARUSDT": "HBAR-USD",
    "XLMUSDT": "XLM-USD",
    "ATOMUSDT": "ATOM-USD",
    "FILUSDT": "FIL-USD",
    "VETUSDT": "VET-USD",
    "ALGOUSDT": "ALGO-USD",
    "PEPEUSDT": "PEPE24478-USD",
    "BONKUSDT": "BONK-USD",
    "WIFUSDT": "WIF-USD",
    "FLOKIUSDT": "FLOKI-USD",
    "POLUSDT": "POL28321-USD",
    "ARBUSDT": "ARB11841-USD",
    "OPUSDT": "OP-USD",
    "INJUSDT": "INJ-USD",
    "RENDERUSDT": "RENDER-USD",
    "FETUSDT": "FET-USD",
    "TIAUSDT": "TIA22861-USD",
    "SEIUSDT": "SEI-USD",
    "JUPUSDT": "JUP29210-USD",
    "WLDUSDT": "WLD-USD",
    "ORDIUSDT": "ORDI-USD",
    "STXUSDT": "STX4847-USD",
    "AAVEUSDT": "AAVE-USD",
    "MKRUSDT": "MKR-USD",
    "CRVUSDT": "CRV-USD",
    "LDOUSDT": "LDO-USD",
    "RUNEUSDT": "RUNE-USD",
    "GRTUSDT": "GRT6719-USD",
    "IMXUSDT": "IMX10603-USD",
    "GALAUSDT": "GALA-USD",
    "SANDUSDT": "SAND-USD",
    "MANAUSDT": "MANA-USD",
    "AXSUSDT": "AXS-USD",
    "CHZUSDT": "CHZ-USD",
    "APEUSDT": "APE18876-USD",
    "ENAUSDT": "ENA-USD",
    "ONDOUSDT": "ONDO-USD",
    "PENDLEUSDT": "PENDLE-USD",
    "PYTHUSDT": "PYTH-USD",
    "STRKUSDT": "STRK22691-USD",
    "ZROUSDT": "ZRO-USD",
    "EIGENUSDT": "EIGEN-USD",
    "NOTUSDT": "NOT-USD",
    "DOGSUSDT": "DOGS-USD",
    "HMSTRUSDT": "HMSTR-USD",
    "1000SATSUSDT": "SATS-USD",
    "JASMYUSDT": "JASMY-USD",
    "ENSUSDT": "ENS-USD",
    "DYDXUSDT": "DYDX-USD",
    "SNXUSDT": "SNX-USD",
    "COMPUSDT": "COMP-USD",
    "SUSHIUSDT": "SUSHI-USD",
    "EGLDUSDT": "EGLD-USD",
    "FLOWUSDT": "FLOW-USD",
    "KAVAUSDT": "KAVA-USD"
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
    endpoints = [
        "https://fapi.binance.com/fapi/v1/klines",
        "https://api.binance.com/api/v3/klines"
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
            df = df[["open", "high", "low", "close", "volume"]].iloc[:-1]
            return df.reset_index(drop=True), "Binance Live"
        except Exception:
            continue
    return None, None


def fetch_yahoo_klines(yf_symbol, interval="15m", period="7d"):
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
    return fetch_yahoo_klines(yf_symbol, interval=interval, period="7d")


# ========================================================
# INDICATORS: EMA 9/15 + SR CHANNEL (10) + MACD + SUPERTREND + ADX
# ========================================================

def compute_supertrend(df, period=10, multiplier=3.0):
    hl2 = (df["high"] + df["low"]) / 2.0
    atr = df["atr"]
    upper_basic = hl2 + (multiplier * atr)
    lower_basic = hl2 - (multiplier * atr)

    upper_band = upper_basic.copy()
    lower_band = lower_basic.copy()
    st_dir = pd.Series(1, index=df.index)

    for i in range(1, len(df)):
        if upper_basic.iloc[i] < upper_band.iloc[i - 1] or df["close"].iloc[i - 1] > upper_band.iloc[i - 1]:
            upper_band.iloc[i] = upper_basic.iloc[i]
        else:
            upper_band.iloc[i] = upper_band.iloc[i - 1]

        if lower_basic.iloc[i] > lower_band.iloc[i - 1] or df["close"].iloc[i - 1] < lower_band.iloc[i - 1]:
            lower_band.iloc[i] = lower_basic.iloc[i]
        else:
            lower_band.iloc[i] = lower_band.iloc[i - 1]

        if st_dir.iloc[i - 1] == 1:
            st_dir.iloc[i] = -1 if df["close"].iloc[i] < lower_band.iloc[i] else 1
        else:
            st_dir.iloc[i] = 1 if df["close"].iloc[i] > upper_band.iloc[i] else -1

    df["supertrend_dir"] = st_dir
    return df


def add_indicators(df):
    c = df["close"]

    # EMA 9, EMA 15 & EMA 50
    df["ema9"] = c.ewm(span=9, adjust=False).mean()
    df["ema15"] = c.ewm(span=15, adjust=False).mean()
    df["ema50"] = c.ewm(span=50, adjust=False).mean()

    # SR Channel (10-candle Resistance & Support Breakout Channel)
    df["res_channel"] = df["high"].rolling(10).max().shift(1)
    df["sup_channel"] = df["low"].rolling(10).min().shift(1)

    # MACD Momentum (12, 26, 9)
    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    df["macd"] = ema12 - ema26
    df["macd_sig"] = df["macd"].ewm(span=9, adjust=False).mean()
    df["macd_hist"] = df["macd"] - df["macd_sig"]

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

    # Fixed Supertrend (10, 3)
    df = compute_supertrend(df, period=10, multiplier=3.0)

    # ADX 14
    up = df["high"].diff()
    dn = -df["low"].diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    pdi = 100 * pdm.ewm(alpha=1/14, adjust=False).mean() / df["atr"].replace(0, np.nan)
    mdi = 100 * mdm.ewm(alpha=1/14, adjust=False).mean() / df["atr"].replace(0, np.nan)
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    df["adx"] = dx.ewm(alpha=1/14, adjust=False).mean()

    # Volume Average
    df["vol_ma"] = df["volume"].rolling(20).mean()
    df["vol_ratio"] = df["volume"] / df["vol_ma"].replace(0, np.nan)

    return df


def ema_9_15_crossed(df, direction="LONG", lookback=5):
    """EMA 9/15 cross within last 1-5 closed candles"""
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
    elif price >= 0.01:
        return f"{price:.6f}"
    else:
        return f"{price:.8f}"


# ========================================================
# ACTIVE SMART CONFIRM + FAST TARGET-1 HIT ENGINE
# ========================================================

def analyze_pair(pair_name, yf_symbol):
    df_15m, src = get_market_data(pair_name, yf_symbol, interval="15m")
    if df_15m is None:
        return None

    df_15m = add_indicators(df_15m)
    c15 = df_15m.iloc[-1]
    p15 = df_15m.iloc[-2]

    req = ["ema9", "ema15", "ema50", "res_channel", "sup_channel", "macd", "macd_sig", "supertrend_dir", "rsi", "atr", "adx", "vol_ratio"]
    if any(pd.isna(c15[k]) for k in req):
        return None

    # 1. ADX > 15.0 (Taaki active trends par signals rukna band hon)
    if c15["adx"] <= 15.0:
        return None

    # 2. Not Over-Extended (Room left for Fast Target 1 hit)
    c_range = c15["high"] - c15["low"]
    c_body = abs(c15["close"] - c15["open"])
    if c_range <= 0 or (c_body / c_range) < 0.30:
        return None
    if c_body > (2.5 * c15["atr"]):
        return None

    # 3. Trigger: EMA 9/15 Cross (5 candles) OR SR Channel (10) Breakout OR EMA 9/15 Momentum Push
    ema_cross_long = ema_9_15_crossed(df_15m, "LONG", lookback=5) and (c15["ema9"] > c15["ema15"])
    ema_cross_short = ema_9_15_crossed(df_15m, "SHORT", lookback=5) and (c15["ema9"] < c15["ema15"])

    sr_break_long = (c15["close"] > c15["res_channel"]) and (p15["close"] <= p15["res_channel"])
    sr_break_short = (c15["close"] < c15["sup_channel"]) and (p15["close"] >= p15["sup_channel"])

    ema_push_long = (c15["ema9"] > c15["ema15"]) and (c15["close"] > c15["ema9"]) and (p15["close"] <= p15["ema9"])
    ema_push_short = (c15["ema9"] < c15["ema15"]) and (c15["close"] < c15["ema9"]) and (p15["close"] >= p15["ema9"])

    trigger_long = ema_cross_long or sr_break_long or ema_push_long
    trigger_short = ema_cross_short or sr_break_short or ema_push_short

    # 4. MACD Momentum Confirmation
    macd_long = c15["macd"] > c15["macd_sig"]
    macd_short = c15["macd"] < c15["macd_sig"]

    # 5. Trend Filter: Fixed Supertrend OR EMA 50
    trend_long = (c15["supertrend_dir"] == 1) or (c15["close"] > c15["ema50"])
    trend_short = (c15["supertrend_dir"] == -1) or (c15["close"] < c15["ema50"])

    # Final Active Confirm
    long_confirmed = (
        trigger_long
        and macd_long
        and trend_long
        and c15["close"] > c15["open"]
        and (46 <= c15["rsi"] <= 74)
    )

    short_confirmed = (
        trigger_short
        and macd_short
        and trend_short
        and c15["close"] < c15["open"]
        and (26 <= c15["rsi"] <= 54)
    )

    if not long_confirmed and not short_confirmed:
        return None

    is_long = long_confirmed
    entry = float(c15["close"])
    atr = float(c15["atr"])
    res_lvl = float(c15["res_channel"])
    sup_lvl = float(c15["sup_channel"])

    triggers_used = []
    if (is_long and ema_cross_long) or (not is_long and ema_cross_short):
        triggers_used.append("EMA 9/15 Cross")
    elif (is_long and ema_push_long) or (not is_long and ema_push_short):
        triggers_used.append("EMA 9/15 Trend Bounce")
    if (is_long and sr_break_long) or (not is_long and sr_break_short):
        triggers_used.append("SR Channel(10) Breakout")
    setup_str = " + ".join(triggers_used)

    trend_used = []
    if (is_long and c15["supertrend_dir"] == 1) or (not is_long and c15["supertrend_dir"] == -1):
        trend_used.append("Supertrend")
    if (is_long and c15["close"] > c15["ema50"]) or (not is_long and c15["close"] < c15["ema50"]):
        trend_used.append("EMA 50")
    trend_str = " & ".join(trend_used)

    score = 7.5
    if len(triggers_used) == 2:
        score += 1.0
    if len(trend_used) == 2:
        score += 0.5
    if c15["vol_ratio"] >= 1.2:
        score += 1.0

    # FAST TARGET 1 HIT (0.85x ATR Quick Hit)
    if is_long:
        t1 = entry + (0.85 * atr)
        t2 = entry + (1.60 * atr)
        t3 = entry + (2.40 * atr)
        sl = min(entry - 1.35 * atr, sup_lvl)
    else:
        t1 = entry - (0.85 * atr)
        t2 = entry - (1.60 * atr)
        t3 = entry - (2.40 * atr)
        sl = max(entry + 1.35 * atr, res_lvl)

    t1_pct = abs((t1 - entry) / entry) * 100
    sl_pct = abs((entry - sl) / entry) * 100

    return {
        "pair": pair_name,
        "direction": "LONG (BUY)" if is_long else "SHORT (SELL)",
        "is_long": is_long,
        "score": round(min(score, 10.0), 1),
        "entry": format_price(entry),
        "t1": format_price(t1),
        "t1_pct": round(t1_pct, 2),
        "t2": format_price(t2),
        "t3": format_price(t3),
        "sl": format_price(sl),
        "sl_pct": round(sl_pct, 2),
        "setup_str": setup_str,
        "trend_str": trend_str,
        "adx": round(float(c15["adx"]), 1),
        "rsi": round(float(c15["rsi"]), 1),
        "vol": round(float(c15["vol_ratio"]), 2),
        "source": src,
        "time": now_ist().strftime("%d-%m-%Y %I:%M %p IST")
    }


# ========================================================
# UNLIMITED CONFIRMED SCANNER (75+ COINDCX/COINSWITCH COINS)
# ========================================================

def run_crypto_scan(state):
    candidates = []
    for pair_name, yf_sym in CRYPTO_PAIRS.items():
        if is_in_cooldown(state, pair_name):
            continue
        sig = analyze_pair(pair_name, yf_sym)
        if sig:
            candidates.append(sig)
        time.sleep(0.05)

    if not candidates:
        logging.info("No Active Smart Confirm setup right now.")
        return

    candidates.sort(key=lambda x: (-x["score"], -x["vol"]))

    for sig in candidates:
        state["daily_count"] += 1
        state["cooldowns"][sig["pair"]] = time.time()

        emoji = "🟢" if sig["is_long"] else "🔴"
        msg = (
            f"{emoji} <b>FAST TARGET-1 CONFIRM SIGNAL #{state['daily_count']}</b>\n\n"
            f"🪙 Pair: <b>{sig['pair']}</b> (CoinDCX / CoinSwitch)\n"
            f"📈 Action: <b>{sig['direction']}</b>\n"
            f"⭐ Accuracy: <b>{sig['score']}/10</b> | Vol: <b>{sig['vol']}x</b>\n"
            f"⚙️ Leverage: <b>3x - 5x Isolated</b>\n\n"
            f"🎯 Entry: <b>${sig['entry']}</b>\n"
            f"⚡ <b>FAST TARGET 1: ${sig['t1']} (+{sig['t1_pct']}%)</b>\n"
            f"✅ Target 2: <b>${sig['t2']}</b>\n"
            f"✅ Target 3: <b>${sig['t3']}</b>\n"
            f"🛡️ Stop-Loss: <b>${sig['sl']}</b> (-{sig['sl_pct']}%)\n\n"
            f"📐 Setup: <b>{sig['setup_str']}</b>\n"
            f"📊 Confirm: <b>MACD + {sig['trend_str']}</b> | ADX {sig['adx']} | RSI {sig['rsi']}\n"
            f"📡 Data: {sig['source']} | ⏰ {sig['time']}\n\n"
            f"💡 <i>Target 1 hit hote hi profit book karein ya SL Entry par lagayein!</i>"
        )
        send_telegram(msg)


def main():
    state = load_state()
    run_crypto_scan(state)
    save_state(state)


if __name__ == "__main__":
    main()
