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
# COINPULSE 360 PRO SMC BOT (A-TO-Z ADVANCE PRO EDITION)
# Top 14 Indicators Vote + Pro SMC (Sweep/Engulfing/FVG/Fibo/BOS) +
# 1H HTF & BTC Shock Filter + Anti-FOMO + Live T1/T2/T3 Trailing Tracker
# ========================================================

BASE_DIR = Path(__file__).resolve().parent

TOKEN = os.getenv("TELEGRAM_TOKEN", "9221211203:AAFTZf2XXYeUOKQm8rKda-oghMwxUtTgtcA").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "8614440597").strip()

STATE_FILE = BASE_DIR / "crypto_state.json"
IST = timezone(timedelta(hours=5, minutes=30))

COOLDOWN_HOURS = 2       # Ek coin par 2 ghante baad dobara signal aa sakta hai
MIN_14_VOTES = 10        # Top 14 indicators me se kam se kam 10 ek hi direction me
MAX_OPEN_TRADES = 5      # Ek saath max 5 open signals track honge
MAX_SL_PER_DAY = 3       # Din me 3 SL lag gaye to us din naye signals band
SIGNAL_EXPIRY_HOURS = 24 # 24 ghante baad purana open trade auto-close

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
        "sl_hits": 0,
        "cooldowns": {},
        "open_trades": [],
        "last_update_id": None
    }
    if not STATE_FILE.exists():
        return default_state
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if data.get("date") != today_str:
            data["date"] = today_str
            data["daily_count"] = 0
            data["sl_hits"] = 0
        data.setdefault("sl_hits", 0)
        data.setdefault("cooldowns", {})
        data.setdefault("open_trades", [])
        data.setdefault("last_update_id", None)
        return data
    except Exception:
        return default_state


def _json_safe(obj):
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    return str(obj)


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2, default=_json_safe), encoding="utf-8")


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
        logging.warning("Telegram TOKEN ya CHAT_ID missing hai!")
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
# MULTI-EXCHANGE DATA ENGINE: KUCOIN + OKX + BINANCE + YAHOO
# ========================================================

def fetch_kucoin_klines(symbol, limit=250):
    try:
        base = symbol.replace("1000SATS", "SATS").replace("USDT", "")
        kc_sym = f"{base}-USDT"
        end_at = int(time.time())
        start_at = end_at - (limit * 15 * 60)
        r = requests.get(
            "https://api.kucoin.com/api/v1/market/candles",
            params={"type": "15min", "symbol": kc_sym, "startAt": start_at, "endAt": end_at},
            timeout=6
        )
        if r.status_code != 200:
            return None, None
        raw = r.json().get("data", [])
        if not raw or len(raw) < 210:
            return None, None
        raw = list(reversed(raw))
        df = pd.DataFrame(raw, columns=["time", "open", "close", "high", "low", "volume", "turnover"])
        df["timestamp"] = pd.to_datetime(df["time"].astype(float), unit="s", utc=True)
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        df = df[["timestamp", "open", "high", "low", "close", "volume"]].iloc[:-1]
        return df.reset_index(drop=True), "KuCoin Live"
    except Exception:
        return None, None


def fetch_okx_klines(symbol, limit=250):
    try:
        base = symbol.replace("1000SATS", "SATS").replace("USDT", "")
        okx_sym = f"{base}-USDT"
        r = requests.get(
            "https://www.okx.com/api/v5/market/candles",
            params={"instId": okx_sym, "bar": "15m", "limit": str(limit)},
            timeout=6
        )
        if r.status_code != 200:
            return None, None
        raw = r.json().get("data", [])
        if not raw or len(raw) < 210:
            return None, None
        raw = list(reversed(raw))
        df = pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "vol", "volCcy", "volCcyQuote", "confirm"])
        df["timestamp"] = pd.to_datetime(df["ts"].astype(float), unit="ms", utc=True)
        df = df.rename(columns={"vol": "volume"})
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        df = df[["timestamp", "open", "high", "low", "close", "volume"]].iloc[:-1]
        return df.reset_index(drop=True), "OKX Live"
    except Exception:
        return None, None


def fetch_binance_klines(symbol, interval="15m", limit=250):
    endpoints = [
        "https://fapi.binance.com/fapi/v1/klines",
        "https://api.binance.com/api/v3/klines"
    ]
    for url in endpoints:
        try:
            r = requests.get(
                url,
                params={"symbol": symbol, "interval": interval, "limit": limit},
                timeout=5
            )
            if r.status_code != 200:
                continue
            raw = r.json()
            if not raw or len(raw) < 210:
                continue
            df = pd.DataFrame(raw, columns=[
                "open_time", "open", "high", "low", "close", "volume",
                "close_time", "qav", "trades", "tbbav", "tbqav", "ignore"
            ])
            df["timestamp"] = pd.to_datetime(df["open_time"].astype(float), unit="ms", utc=True)
            for col in ["open", "high", "low", "close", "volume"]:
                df[col] = df[col].astype(float)
            df = df[["timestamp", "open", "high", "low", "close", "volume"]].iloc[:-1]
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
        df["timestamp"] = pd.to_datetime(df.index, utc=True)
        if len(df) > 2:
            df = df.iloc[:-1]
        if len(df) < 210:
            return None, None
        return df[["timestamp", "open", "high", "low", "close", "volume"]].reset_index(drop=True), "Yahoo Finance"
    except Exception:
        return None, None


def get_market_data(pair_name, yf_symbol, interval="15m"):
    df, src = fetch_kucoin_klines(pair_name, limit=250)
    if df is not None:
        return df, src
    df, src = fetch_okx_klines(pair_name, limit=250)
    if df is not None:
        return df, src
    df, src = fetch_binance_klines(pair_name, interval=interval, limit=250)
    if df is not None:
        return df, src
    return fetch_yahoo_klines(yf_symbol, interval=interval, period="7d")


def fetch_live_price(pair_name, yf_symbol):
    base = pair_name.replace("1000SATS", "SATS").replace("USDT", "")
    try:
        r = requests.get(
            "https://api.kucoin.com/api/v1/market/orderbook/level1",
            params={"symbol": f"{base}-USDT"},
            timeout=5
        )
        if r.status_code == 200:
            px = r.json().get("data", {}).get("price")
            if px:
                return float(px)
    except Exception:
        pass
    try:
        r = requests.get(
            "https://www.okx.com/api/v5/market/ticker",
            params={"instId": f"{base}-USDT"},
            timeout=5
        )
        if r.status_code == 200:
            data = r.json().get("data", [])
            if data and data[0].get("last"):
                return float(data[0]["last"])
    except Exception:
        pass
    try:
        r = requests.get(
            "https://api.binance.com/api/v3/ticker/price",
            params={"symbol": pair_name},
            timeout=5
        )
        if r.status_code == 200 and r.json().get("price"):
            return float(r.json()["price"])
    except Exception:
        pass
    try:
        px = yf.Ticker(yf_symbol).fast_info.get("last_price")
        if px:
            return float(px)
    except Exception:
        pass
    return None


# ========================================================
# TOP 14 INDICATORS + SUPERTREND + VWAP + OBV + MFI + BB + STOCH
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
    h = df["high"]
    l = df["low"]
    v = df["volume"]

    # 1-4: EMA 9, EMA 15, EMA 50, EMA 200
    df["ema9"] = c.ewm(span=9, adjust=False).mean()
    df["ema15"] = c.ewm(span=15, adjust=False).mean()
    df["ema50"] = c.ewm(span=50, adjust=False).mean()
    df["ema200"] = c.ewm(span=200, adjust=False).mean()

    # SR Channel (10-candle Resistance & Support Breakout / Liquidity Pool)
    df["res_channel"] = h.rolling(10).max().shift(1)
    df["sup_channel"] = l.rolling(10).min().shift(1)

    # 5-6: MACD Momentum (12, 26, 9)
    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    df["macd"] = ema12 - ema26
    df["macd_sig"] = df["macd"].ewm(span=9, adjust=False).mean()
    df["macd_hist"] = df["macd"] - df["macd_sig"]

    # 7: RSI 14
    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi"] = 100 - (100 / (1 + rs))

    # ATR 14
    prev_c = c.shift(1)
    tr = pd.concat([
        h - l,
        (h - prev_c).abs(),
        (l - prev_c).abs()
    ], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1/14, adjust=False).mean()

    # 8: Fixed Supertrend (10, 3)
    df = compute_supertrend(df, period=10, multiplier=3.0)

    # 9: ADX 14 & +DI / -DI
    up = h.diff()
    dn = -l.diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    pdi = 100 * pdm.ewm(alpha=1/14, adjust=False).mean() / df["atr"].replace(0, np.nan)
    mdi = 100 * mdm.ewm(alpha=1/14, adjust=False).mean() / df["atr"].replace(0, np.nan)
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    df["pdi"] = pdi
    df["mdi"] = mdi
    df["adx"] = dx.ewm(alpha=1/14, adjust=False).mean()

    # 10: Bollinger %B (20, 2)
    bb_mid = c.rolling(20).mean()
    bb_std = c.rolling(20).std()
    df["bb_pctb"] = (c - (bb_mid - 2 * bb_std)) / (4 * bb_std).replace(0, np.nan)

    # 11: Stochastic (14, 3)
    lo14 = l.rolling(14).min()
    hi14 = h.rolling(14).max()
    df["stoch_k"] = 100 * (c - lo14) / (hi14 - lo14).replace(0, np.nan)
    df["stoch_d"] = df["stoch_k"].rolling(3).mean()

    # 12: Rolling 24H VWAP (96 x 15m candles)
    tp = (h + l + c) / 3.0
    df["vwap"] = (tp * v).rolling(96).sum() / v.rolling(96).sum().replace(0, np.nan)

    # 13: On-Balance Volume (OBV)
    df["obv"] = (np.sign(c.diff()).fillna(0) * v).cumsum()
    df["obv_ema"] = df["obv"].ewm(span=20, adjust=False).mean()

    # 14: Volume Ratio & Money Flow Index (MFI 14)
    df["vol_ma"] = v.rolling(20).mean()
    df["vol_ratio"] = v / df["vol_ma"].replace(0, np.nan)

    raw_mf = tp * v
    pos_mf = raw_mf.where(tp > tp.shift(1), 0.0).rolling(14).sum()
    neg_mf = raw_mf.where(tp < tp.shift(1), 0.0).rolling(14).sum()
    df["mfi"] = 100 - (100 / (1 + (pos_mf / neg_mf.replace(0, np.nan))))

    return df


def get_top14_votes(df):
    """Top 14 Technical Indicators Voting Engine (Bullish vs Bearish)"""
    c = df.iloc[-1]
    p = df.iloc[-2]
    is_green = c["close"] > c["open"]
    is_red = c["close"] < c["open"]

    bull_votes = {
        "EMA 9>15": c["ema9"] > c["ema15"],
        "Price>EMA50": c["close"] > c["ema50"],
        "EMA50>EMA200": c["ema50"] > c["ema200"],
        "MACD>Signal": c["macd"] > c["macd_sig"],
        "MACD Hist Up": c["macd_hist"] > p["macd_hist"],
        "RSI Bullish": 48 <= c["rsi"] <= 72,
        "Supertrend Up": c["supertrend_dir"] == 1,
        "ADX>16 & +DI": c["adx"] > 16 and c["pdi"] > c["mdi"],
        "Bollinger %B>0.5": 0.5 < c["bb_pctb"] <= 1.0,
        "Stoch K>D": c["stoch_k"] > c["stoch_d"] and c["stoch_k"] < 85,
        "Price>VWAP": c["close"] > c["vwap"],
        "OBV Rising": c["obv"] > c["obv_ema"],
        "Vol Spike Up": c["vol_ratio"] >= 1.15 and is_green,
        "MFI Bullish": 48 <= c["mfi"] <= 80,
    }

    bear_votes = {
        "EMA 9<15": c["ema9"] < c["ema15"],
        "Price<EMA50": c["close"] < c["ema50"],
        "EMA50<EMA200": c["ema50"] < c["ema200"],
        "MACD<Signal": c["macd"] < c["macd_sig"],
        "MACD Hist Down": c["macd_hist"] < p["macd_hist"],
        "RSI Bearish": 28 <= c["rsi"] <= 52,
        "Supertrend Down": c["supertrend_dir"] == -1,
        "ADX>16 & -DI": c["adx"] > 16 and c["mdi"] > c["pdi"],
        "Bollinger %B<0.5": 0.0 <= c["bb_pctb"] < 0.5,
        "Stoch K<D": c["stoch_k"] < c["stoch_d"] and c["stoch_k"] > 15,
        "Price<VWAP": c["close"] < c["vwap"],
        "OBV Falling": c["obv"] < c["obv_ema"],
        "Vol Spike Down": c["vol_ratio"] >= 1.15 and is_red,
        "MFI Bearish": 20 <= c["mfi"] <= 52,
    }

    bull_list = [k for k, v in bull_votes.items() if bool(v)]
    bear_list = [k for k, v in bear_votes.items() if bool(v)]
    return bull_list, bear_list


# ========================================================
# PRO SMC DETECTORS: SWEEP + ENGULFING + FVG + FIBO 61.8% + BOS
# ========================================================

def ema_9_15_crossed(df, direction="LONG", lookback=5):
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


def detect_liquidity_sweep(df):
    """Stop-Loss Hunting / Fake-Out Reversal on last 1-2 candles"""
    c1 = df.iloc[-1]
    c2 = df.iloc[-2]
    sup = c1["sup_channel"]
    res = c1["res_channel"]

    bull_sweep = (
        ((c1["low"] < sup and c1["close"] > sup) or (c2["low"] < sup and c2["close"] > sup))
        and c1["close"] > c1["open"]
    )
    bear_sweep = (
        ((c1["high"] > res and c1["close"] < res) or (c2["high"] > res and c2["close"] < res))
        and c1["close"] < c1["open"]
    )
    return bull_sweep, bear_sweep


def detect_engulfing(df):
    """Bullish & Bearish Engulfing Pattern (Institutional Order Block Creation)"""
    c = df.iloc[-1]
    p = df.iloc[-2]
    p_body = abs(p["close"] - p["open"])
    c_body = abs(c["close"] - c["open"])
    if p_body <= 0:
        return False, False

    bull_engulf = (
        p["close"] < p["open"]
        and c["close"] > c["open"]
        and c["open"] <= p["close"]
        and c["close"] >= p["open"]
        and c_body >= (1.1 * p_body)
    )
    bear_engulf = (
        p["close"] > p["open"]
        and c["close"] < c["open"]
        and c["open"] >= p["close"]
        and c["close"] <= p["open"]
        and c_body >= (1.1 * p_body)
    )
    return bull_engulf, bear_engulf


def detect_fvg_retest(df):
    """Fair Value Gap (FVG) Imbalance Retest & Bounce within recent 8 candles"""
    c = df.iloc[-1]
    bull_fvg = False
    bear_fvg = False

    for idx in range(len(df) - 7, len(df) - 2):
        if idx < 2:
            continue
        c1_fvg = df.iloc[idx - 2]
        c3_fvg = df.iloc[idx]

        if c3_fvg["low"] > c1_fvg["high"]:
            gap_low = c1_fvg["high"]
            gap_high = c3_fvg["low"]
            if c["low"] <= gap_high and c["close"] > gap_low and c["close"] > c["open"]:
                bull_fvg = True

        if c3_fvg["high"] < c1_fvg["low"]:
            gap_high = c1_fvg["low"]
            gap_low = c3_fvg["high"]
            if c["high"] >= gap_low and c["close"] < gap_high and c["close"] < c["open"]:
                bear_fvg = True

    return bull_fvg, bear_fvg


def detect_fibo_golden_pocket(df):
    """Fibonacci 50% - 61.8% Golden Ratio Retracement Pullback"""
    recent = df.iloc[-25:-1]
    c = df.iloc[-1]
    swing_high = recent["high"].max()
    swing_low = recent["low"].min()
    swing_range = swing_high - swing_low
    if swing_range <= 0:
        return False, False

    fib_long_top = swing_high - (0.382 * swing_range)
    fib_long_bot = swing_high - (0.650 * swing_range)
    bull_fibo = (
        c["ema9"] > c["ema15"]
        and fib_long_bot <= c["low"] <= fib_long_top
        and c["close"] > c["open"]
        and c["close"] >= c["ema15"]
    )

    fib_short_bot = swing_low + (0.382 * swing_range)
    fib_short_top = swing_low + (0.650 * swing_range)
    bear_fibo = (
        c["ema9"] < c["ema15"]
        and fib_short_bot <= c["high"] <= fib_short_top
        and c["close"] < c["open"]
        and c["close"] <= c["ema15"]
    )

    return bull_fibo, bear_fibo


def detect_smc_bos(df):
    """Smart Money Break of Structure (BOS) on 20-candle swing high/low"""
    c = df.iloc[-1]
    p = df.iloc[-2]
    swing_hi = df["high"].iloc[-22:-2].max()
    swing_lo = df["low"].iloc[-22:-2].min()
    bull_bos = (c["close"] > swing_hi) and (p["close"] <= swing_hi) and (c["close"] > c["open"])
    bear_bos = (c["close"] < swing_lo) and (p["close"] >= swing_lo) and (c["close"] < c["open"])
    return bull_bos, bear_bos


# ========================================================
# 1H HIGHER TIMEFRAME (HTF) & BTC MARKET GUARD
# ========================================================

def get_1h_htf_bias(df_15m):
    try:
        h1 = (
            df_15m.set_index("timestamp")
            .resample("1h")
            .agg({"open": "first", "high": "max", "low": "min", "close": "last"})
            .dropna()
        )
        if len(h1) < 35:
            return "NEUTRAL"
        e9 = h1["close"].ewm(span=9, adjust=False).mean().iloc[-1]
        e21 = h1["close"].ewm(span=21, adjust=False).mean().iloc[-1]
        cl = h1["close"].iloc[-1]
        if cl > e21 and e9 > e21:
            return "BULL"
        if cl < e21 and e9 < e21:
            return "BEAR"
        return "NEUTRAL"
    except Exception:
        return "NEUTRAL"


def get_btc_context():
    ctx = {"bias": "NEUTRAL", "shock": False}
    df_btc, _ = get_market_data("BTCUSDT", "BTC-USD", interval="15m")
    if df_btc is None:
        return ctx
    ctx["bias"] = get_1h_htf_bias(df_btc)
    df_btc = add_indicators(df_btc)
    last = df_btc.iloc[-1]
    if pd.notna(last["atr"]) and last["atr"] > 0:
        ctx["shock"] = bool((last["high"] - last["low"]) > (2.6 * last["atr"]))
    return ctx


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
# PRO SMC + TOP 14 INDICATORS + FAST T1/T2/T3 CONFIRM ENGINE
# ========================================================

def analyze_pair(pair_name, yf_symbol, btc_ctx=None):
    df_15m, src = get_market_data(pair_name, yf_symbol, interval="15m")
    if df_15m is None:
        return None

    df_15m = add_indicators(df_15m)
    c15 = df_15m.iloc[-1]
    p15 = df_15m.iloc[-2]

    req = [
        "ema9", "ema15", "ema50", "ema200", "res_channel", "sup_channel",
        "macd", "macd_sig", "supertrend_dir", "rsi", "atr", "adx",
        "bb_pctb", "stoch_k", "stoch_d", "vwap", "obv", "vol_ratio", "mfi"
    ]
    if any(pd.isna(c15[k]) for k in req):
        return None

    # 1. Strict Anti-FOMO Filter (Late/Over-Extended Candle & EMA Chase Guard)
    c_range = c15["high"] - c15["low"]
    c_body = abs(c15["close"] - c15["open"])
    if c_range <= 0 or (c_body / c_range) < 0.30:
        return None
    if c_body > (2.4 * c15["atr"]):
        return None
    if abs(c15["close"] - c15["ema15"]) > (2.3 * c15["atr"]):
        return None

    # 2. Top 14 Indicators Vote Check (Minimum 10/14 Confirmation)
    bull_votes, bear_votes = get_top14_votes(df_15m)

    # 3. Classic Setups: EMA 9/15 Cross / Bounce & SR Channel (10) Breakout
    ema_cross_long = ema_9_15_crossed(df_15m, "LONG", lookback=5) and (c15["ema9"] > c15["ema15"])
    ema_cross_short = ema_9_15_crossed(df_15m, "SHORT", lookback=5) and (c15["ema9"] < c15["ema15"])

    sr_break_long = (c15["close"] > c15["res_channel"]) and (p15["close"] <= p15["res_channel"])
    sr_break_short = (c15["close"] < c15["sup_channel"]) and (p15["close"] >= p15["sup_channel"])

    ema_push_long = (c15["ema9"] > c15["ema15"]) and (c15["close"] > c15["ema9"]) and (p15["close"] <= p15["ema9"])
    ema_push_short = (c15["ema9"] < c15["ema15"]) and (c15["close"] < c15["ema9"]) and (p15["close"] >= p15["ema9"])

    # 4. Pro SMC Setups: Liquidity Sweep + Engulfing + FVG Retest + Fibo 61.8% + BOS
    bull_sweep, bear_sweep = detect_liquidity_sweep(df_15m)
    bull_engulf, bear_engulf = detect_engulfing(df_15m)
    bull_fvg, bear_fvg = detect_fvg_retest(df_15m)
    bull_fibo, bear_fibo = detect_fibo_golden_pocket(df_15m)
    bull_bos, bear_bos = detect_smc_bos(df_15m)

    smc_long = bull_sweep or bull_engulf or bull_fvg or bull_fibo or bull_bos
    smc_short = bear_sweep or bear_engulf or bear_fvg or bear_fibo or bear_bos

    trigger_long = ema_cross_long or sr_break_long or ema_push_long or smc_long
    trigger_short = ema_cross_short or sr_break_short or ema_push_short or smc_short

    # 5. Trend & Momentum Confirmation
    macd_long = (c15["macd"] > c15["macd_sig"]) or bull_sweep or bull_engulf
    macd_short = (c15["macd"] < c15["macd_sig"]) or bear_sweep or bear_engulf

    trend_long = (c15["supertrend_dir"] == 1) or (c15["close"] > c15["ema50"]) or bull_sweep
    trend_short = (c15["supertrend_dir"] == -1) or (c15["close"] < c15["ema50"]) or bear_sweep

    adx_ok = (c15["adx"] > 15.0) or bull_sweep or bear_sweep or bull_engulf or bear_engulf
    if not adx_ok:
        return None

    long_confirmed = bool(
        trigger_long
        and len(bull_votes) >= MIN_14_VOTES
        and len(bull_votes) > len(bear_votes)
        and macd_long
        and trend_long
        and c15["close"] > c15["open"]
        and (42 <= c15["rsi"] <= 73)
    )

    short_confirmed = bool(
        trigger_short
        and len(bear_votes) >= MIN_14_VOTES
        and len(bear_votes) > len(bull_votes)
        and macd_short
        and trend_short
        and c15["close"] < c15["open"]
        and (27 <= c15["rsi"] <= 58)
    )

    if not long_confirmed and not short_confirmed:
        return None

    is_long = bool(long_confirmed)

    # 6. 1H Higher Timeframe (HTF) & BTC Trend Filter
    htf_bias = get_1h_htf_bias(df_15m)
    if (is_long and htf_bias == "BEAR") or (not is_long and htf_bias == "BULL"):
        return None

    btc_bias = btc_ctx["bias"] if btc_ctx else "NEUTRAL"
    if pair_name != "BTCUSDT":
        if (is_long and btc_bias == "BEAR") or (not is_long and btc_bias == "BULL"):
            return None

    # Weekend Volume Protection (Sat/Sun par volume zyada chahiye)
    min_vol = 1.35 if now_ist().weekday() >= 5 else 1.10
    if c15["vol_ratio"] < min_vol:
        return None

    entry = float(c15["close"])
    atr = float(c15["atr"])
    res_lvl = float(c15["res_channel"])
    sup_lvl = float(c15["sup_channel"])

    # Build Setup Labels
    triggers_used = []
    if (is_long and bull_sweep) or (not is_long and bear_sweep):
        triggers_used.append("SMC Liquidity Sweep")
    if (is_long and bull_engulf) or (not is_long and bear_engulf):
        triggers_used.append("SMC Engulfing OB")
    if (is_long and bull_fvg) or (not is_long and bear_fvg):
        triggers_used.append("SMC FVG Retest")
    if (is_long and bull_fibo) or (not is_long and bear_fibo):
        triggers_used.append("Fibo 61.8% Pullback")
    if (is_long and bull_bos) or (not is_long and bear_bos):
        triggers_used.append("SMC Swing BOS")
    if (is_long and ema_cross_long) or (not is_long and ema_cross_short):
        triggers_used.append("EMA 9/15 Cross")
    elif (is_long and ema_push_long) or (not is_long and ema_push_short):
        triggers_used.append("EMA 9/15 Bounce")
    if (is_long and sr_break_long) or (not is_long and sr_break_short):
        triggers_used.append("SR Channel(10) BOS")

    setup_str = " + ".join(triggers_used[:3])

    trend_used = []
    if (is_long and c15["supertrend_dir"] == 1) or (not is_long and c15["supertrend_dir"] == -1):
        trend_used.append("Supertrend")
    if (is_long and c15["close"] > c15["ema50"]) or (not is_long and c15["close"] < c15["ema50"]):
        trend_used.append("EMA 50")
    if not trend_used:
        trend_used.append("SMC Reversal")
    trend_str = " & ".join(trend_used)

    votes_count = int(len(bull_votes) if is_long else len(bear_votes))

    # Confluence Accuracy Score (Top 14 Indicators + SMC + HTF)
    score = 7.5
    if votes_count >= 12:
        score += 1.0
    elif votes_count >= 10:
        score += 0.5
    if len(triggers_used) >= 2:
        score += 0.5
    if len(triggers_used) >= 3:
        score += 0.5
    if (is_long and htf_bias == "BULL") or (not is_long and htf_bias == "BEAR"):
        score += 0.5
    if c15["vol_ratio"] >= 1.25:
        score += 0.5
    score = min(score, 10.0)

    # Confirmed Sniper Filter (Score >= 8.5)
    if score < 8.5:
        return None

    # FAST TARGET 1, 2, 3 HIT LEVELS (Realistic ATR Multiples so T1/T2/T3 hit fast)
    if is_long:
        t1 = entry + (0.80 * atr)
        t2 = entry + (1.55 * atr)
        t3 = entry + (2.35 * atr)
        sl = max(entry - (1.45 * atr), min(sup_lvl, entry - (1.05 * atr)))
        t1_pct = ((t1 - entry) / entry) * 100
        sl_pct = ((entry - sl) / entry) * 100
    else:
        t1 = entry - (0.80 * atr)
        t2 = entry - (1.55 * atr)
        t3 = entry - (2.35 * atr)
        sl = min(entry + (1.45 * atr), max(res_lvl, entry + (1.05 * atr)))
        t1_pct = ((entry - t1) / entry) * 100
        sl_pct = ((sl - entry) / entry) * 100

    # Skip micro moves where fees eat T1 profit
    if t1_pct < 0.35:
        return None

    return {
        "pair": pair_name,
        "yf_symbol": yf_symbol,
        "is_long": bool(is_long),
        "direction": "BUY / LONG" if is_long else "SELL / SHORT",
        "score": float(round(score, 1)),
        "votes_count": int(votes_count),
        "htf_bias": htf_bias,
        "btc_bias": btc_bias,
        "vol_ratio": float(round(float(c15["vol_ratio"]), 2)),
        "entry_num": float(entry),
        "t1_num": float(t1),
        "t2_num": float(t2),
        "t3_num": float(t3),
        "sl_num": float(sl),
        "entry": format_price(entry),
        "t1": format_price(t1),
        "t2": format_price(t2),
        "t3": format_price(t3),
        "sl": format_price(sl),
        "t1_pct": float(round(t1_pct, 2)),
        "sl_pct": float(round(sl_pct, 2)),
        "setup_str": setup_str,
        "trend_str": trend_str,
        "source": src,
        "hit1": False,
        "hit2": False,
        "ts": float(time.time())
    }


# ========================================================
# LIVE TARGET 1, 2, 3 & TRAILING SL TRACKER
# ========================================================

def track_open_trades(state):
    open_trades = state.get("open_trades", [])
    if not open_trades:
        return

    remaining = []
    for tr in open_trades:
        px = fetch_live_price(tr["pair"], tr.get("yf_symbol", f"{tr['pair'].replace('USDT', '')}-USD"))
        if px is None:
            remaining.append(tr)
            continue

        is_long = bool(tr["is_long"])
        tag = f"<b>{tr['pair']}</b> ({'LONG' if is_long else 'SHORT'})"

        # 24h Expiry Check
        if (time.time() - tr["ts"]) > (SIGNAL_EXPIRY_HOURS * 3600):
            send_telegram(f"⏳ {tag}: 24h complete @ <b>${format_price(px)}</b> — Trade close/review karein.")
            continue

        # Check Stop-Loss / Trailing SL Hit
        sl_hit = (px <= tr["sl_num"]) if is_long else (px >= tr["sl_num"])
        if sl_hit:
            if tr.get("hit2"):
                send_telegram(f"✅ {tag}: T2 ke baad Trailing SL (T1) par safe profit exit @ <b>${format_price(px)}</b>!")
            elif tr.get("hit1"):
                send_telegram(f"🟰 {tag}: T1 (50%) book ke baad Cost-to-Cost SL hit @ <b>${format_price(px)}</b> (No Loss)!")
            else:
                state["sl_hits"] = state.get("sl_hits", 0) + 1
                send_telegram(f"❌ {tag}: SL HIT @ <b>${format_price(px)}</b> | Exit karein! (Aaj SL: {state['sl_hits']}/{MAX_SL_PER_DAY})")
            continue

        # Check Target 1 Hit -> 50% Book + Move SL to Entry
        t1_hit = (px >= tr["t1_num"]) if is_long else (px <= tr["t1_num"])
        if not tr.get("hit1") and t1_hit:
            tr["hit1"] = True
            tr["sl_num"] = tr["entry_num"]
            send_telegram(
                f"⚡ {tag}: <b>TARGET 1 HIT @ ${format_price(px)}</b>!\n"
                f"💰 50% profit book karein aur SL ko Entry (<b>${tr['entry']}</b>) par le aayein (Risk-Free)!"
            )

        # Check Target 2 Hit -> 25% Book + Move SL to T1
        t2_hit = (px >= tr["t2_num"]) if is_long else (px <= tr["t2_num"])
        if tr.get("hit1") and not tr.get("hit2") and t2_hit:
            tr["hit2"] = True
            tr["sl_num"] = tr["t1_num"]
            send_telegram(
                f"✅ {tag}: <b>TARGET 2 HIT @ ${format_price(px)}</b>!\n"
                f"💰 25% aur book karein aur SL ko T1 (<b>${tr['t1']}</b>) par trail karein!"
            )

        # Check Target 3 Hit -> Full Exit
        t3_hit = (px >= tr["t3_num"]) if is_long else (px <= tr["t3_num"])
        if t3_hit:
            send_telegram(
                f"🏆 {tag}: <b>ALL TARGETS (T1, T2, T3) HIT @ ${format_price(px)}</b>!\n"
                f"🎉 Poora profit book karke exit karein!"
            )
            continue

        remaining.append(tr)

    state["open_trades"] = remaining


# ========================================================
# MAIN SCANNER
# ========================================================

def run_crypto_scan(state):
    track_open_trades(state)

    if state.get("sl_hits", 0) >= MAX_SL_PER_DAY:
        logging.info("Aaj %d SL hit ho chuke hain — capital safety ke liye naye signals band.", state["sl_hits"])
        return

    open_pairs = {t["pair"] for t in state.get("open_trades", [])}
    slots = MAX_OPEN_TRADES - len(open_pairs)
    if slots <= 0:
        logging.info("Max %d open trades active hain — pehle unke targets hit hone dein.", MAX_OPEN_TRADES)
        return

    btc_ctx = get_btc_context()
    if btc_ctx["shock"]:
        logging.info("BTC me achanak heavy spike/shock hai — Anti-FOMO safety ke liye scan skip.")
        return

    time_str = now_ist().strftime("%I:%M %p IST")
    candidates = []
    scanned = 0

    for pair_name, yf_symbol in CRYPTO_PAIRS.items():
        if pair_name in open_pairs or is_in_cooldown(state, pair_name):
            continue
        scanned += 1
        sig = analyze_pair(pair_name, yf_symbol, btc_ctx=btc_ctx)
        if sig:
            candidates.append(sig)

    logging.info("Scanned %d coins | Found %d confirmed signals | BTC 1H: %s", scanned, len(candidates), btc_ctx["bias"])

    if not candidates:
        return

    # Sabse high-accuracy, top-14 votes & high-volume signals pehle
    candidates.sort(key=lambda x: (-x["score"], -x["votes_count"], -x["vol_ratio"]))

    # Top signals per scan bhejein (max 3 ya available open slots)
    for sig in candidates[:min(3, slots)]:
        state["daily_count"] += 1
        state["cooldowns"][sig["pair"]] = time.time()
        state["open_trades"].append(sig)

        emoji = "🟢" if sig["is_long"] else "🔴"
        msg = (
            f"{emoji} <b>PRO SMC + 14-IND CONFIRM SIGNAL</b>\n\n"
            f"🪙 Pair: <b>{sig['pair']}</b> (CoinDCX / CoinSwitch)\n"
            f"📈 Action: <b>{sig['direction']}</b>\n"
            f"⭐ Accuracy: <b>{sig['score']}/10</b> | Votes: <b>{sig['votes_count']}/14</b>\n"
            f"⚙️ Leverage: <b>3x - 5x Isolated</b>\n"
            f"🎯 Entry: <b>${sig['entry']}</b>\n\n"
            f"⚡ <b>FAST TARGET 1: ${sig['t1']}</b> (+{sig['t1_pct']}%)\n"
            f"✅ Target 2: <b>${sig['t2']}</b>\n"
            f"🏆 Target 3: <b>${sig['t3']}</b>\n"
            f"🛡️ Stop-Loss: <b>${sig['sl']}</b> (-{sig['sl_pct']}%)\n\n"
            f"📐 Setup: <b>{sig['setup_str']}</b>\n"
            f"📊 Confirm: <b>{sig['trend_str']}</b> | 1H: <b>{sig['htf_bias']}</b> | BTC: <b>{sig['btc_bias']}</b>\n"
            f"📡 Data: {sig['source']} | ⏰ {time_str}\n"
            f"💡 <i>T1 hit par 50% book + SL entry par lagayein!</i>"
        )
        send_telegram(msg)


def main():
    state = load_state()
    run_crypto_scan(state)
    save_state(state)


if __name__ == "__main__":
    main()
