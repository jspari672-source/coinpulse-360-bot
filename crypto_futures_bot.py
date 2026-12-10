import os
import sys
import json
import time
import logging
from pathlib import Path
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor

import ccxt
import numpy as np
import pandas as pd
import requests

# ============================================================
# COINPULSE 360 PRO SMC - REAL TRADING SIGNAL EDITION
# A-to-Z All CoinDCX & CoinSwitch USDT Futures/Spot Pairs (160+ Coins)
# Top 14 Indicators + SMC + Order Book + Funding + Live T1/T2/T3 Tracker
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "coinpulse_state.json"

TOKEN = os.getenv("TELEGRAM_TOKEN", "9221211203:AAFTZf2XXYeUOKQm8rKda-oghMwxUtTgtcA").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "8614440597").strip()

IST = timezone(timedelta(hours=5, minutes=30))

TIMEFRAME_FAST = "5m"
TIMEFRAME_CONFIRM = "15m"

MIN_VOTES = 10
MIN_SCORE = 8.2
MAX_OPEN_TRADES = 5
COOLDOWN_MINUTES = 120
MAX_DAILY_LOSSES = 3
EXPIRY_HOURS = 24

SCAN_INTERVAL = 60

# A-to-Z All CoinDCX & CoinSwitch Liquid USDT Pairs (Futures & Spot)
PAIRS = [
    # 1000-Multiplier Meme / Micro Pairs (CoinDCX / CoinSwitch Futures Standard)
    "1000BONK/USDT", "1000CAT/USDT", "1000FLOKI/USDT", "1000LUNC/USDT",
    "1000PEPE/USDT", "1000RATS/USDT", "1000SATS/USDT", "1000SHIB/USDT",
    "1000WHY/USDT", "1000X/USDT", "1000XEC/USDT",
    # A
    "AAVE/USDT", "ACE/USDT", "ACH/USDT", "ACT/USDT", "ADA/USDT", "AEVO/USDT",
    "AGLD/USDT", "AI/USDT", "ALGO/USDT", "ALICE/USDT", "ALPHA/USDT", "ALT/USDT",
    "ANKR/USDT", "APE/USDT", "API3/USDT", "APT/USDT", "AR/USDT", "ARB/USDT",
    "ARKM/USDT", "ASTR/USDT", "ATOM/USDT", "AUCTION/USDT", "AVAX/USDT", "AXL/USDT", "AXS/USDT",
    # B
    "BAKE/USDT", "BANANA/USDT", "BAND/USDT", "BAT/USDT", "BCH/USDT", "BEAMX/USDT",
    "BEL/USDT", "BICO/USDT", "BIGTIME/USDT", "BLUR/USDT", "BNB/USDT", "BOME/USDT",
    "BONK/USDT", "BRETT/USDT", "BSV/USDT", "BTC/USDT",
    # C
    "C98/USDT", "CAKE/USDT", "CATI/USDT", "CELO/USDT", "CELR/USDT", "CFX/USDT",
    "CHR/USDT", "CHZ/USDT", "CKB/USDT", "COMP/USDT", "CORE/USDT", "COTI/USDT",
    "CRV/USDT", "CTSI/USDT", "CYBER/USDT",
    # D
    "DASH/USDT", "DENT/USDT", "DOGE/USDT", "DOGS/USDT", "DOT/USDT", "DYDX/USDT", "DYM/USDT",
    # E
    "EDU/USDT", "EGLD/USDT", "EIGEN/USDT", "ENA/USDT", "ENJ/USDT", "ENS/USDT",
    "EOS/USDT", "ETC/USDT", "ETH/USDT", "ETHFI/USDT",
    # F
    "FET/USDT", "FIL/USDT", "FLOKI/USDT", "FLOW/USDT", "FTM/USDT", "FXS/USDT",
    # G
    "GALA/USDT", "GAS/USDT", "GLM/USDT", "GMT/USDT", "GMX/USDT", "GOAT/USDT",
    "GRASS/USDT", "GRT/USDT",
    # H
    "HBAR/USDT", "HIFI/USDT", "HIGH/USDT", "HMSTR/USDT", "HOOK/USDT", "HOT/USDT",
    # I
    "ICP/USDT", "ICX/USDT", "ID/USDT", "IMX/USDT", "INJ/USDT", "IO/USDT",
    "IOST/USDT", "IOTA/USDT", "IOTX/USDT",
    # J
    "JASMY/USDT", "JTO/USDT", "JUP/USDT",
    # K
    "KAS/USDT", "KAVA/USDT", "KDA/USDT", "KNC/USDT", "KSM/USDT",
    # L
    "LDO/USDT", "LINK/USDT", "LISTA/USDT", "LPT/USDT", "LQTY/USDT", "LRC/USDT",
    "LTC/USDT", "LUNA2/USDT",
    # M
    "MAGIC/USDT", "MANA/USDT", "MANTA/USDT", "MASK/USDT", "MATIC/USDT", "ME/USDT",
    "MEME/USDT", "METIS/USDT", "MEW/USDT", "MINA/USDT", "MKR/USDT", "MOODENG/USDT", "MOVE/USDT",
    # N
    "NEAR/USDT", "NEIRO/USDT", "NEO/USDT", "NFP/USDT", "NOT/USDT", "NTRN/USDT",
    # O
    "OM/USDT", "ONDO/USDT", "ONE/USDT", "ONT/USDT", "OP/USDT", "ORDI/USDT",
    # P
    "PENDLE/USDT", "PEOPLE/USDT", "PEPE/USDT", "PIXEL/USDT", "PNUT/USDT", "POL/USDT",
    "POPCAT/USDT", "PORTAL/USDT", "PYTH/USDT",
    # Q - R
    "QNT/USDT", "QTUM/USDT", "RARE/USDT", "RDNT/USDT", "RENDER/USDT", "REZ/USDT",
    "RLC/USDT", "ROSE/USDT", "RSR/USDT", "RUNE/USDT", "RVN/USDT",
    # S
    "SAGA/USDT", "SAND/USDT", "SCR/USDT", "SEI/USDT", "SFP/USDT", "SHIB/USDT",
    "SKL/USDT", "SNX/USDT", "SOL/USDT", "SPELL/USDT", "SSV/USDT", "STORJ/USDT",
    "STRK/USDT", "STX/USDT", "SUI/USDT", "SUN/USDT", "SUPER/USDT", "SUSHI/USDT", "SXP/USDT",
    # T
    "TAO/USDT", "THETA/USDT", "TIA/USDT", "TLM/USDT", "TON/USDT", "TRB/USDT",
    "TRU/USDT", "TRX/USDT", "TURBO/USDT", "TWT/USDT",
    # U - V - W - X - Y - Z
    "UMA/USDT", "UNI/USDT", "USTC/USDT", "VANRY/USDT", "VET/USDT", "VIRTUAL/USDT",
    "W/USDT", "WIF/USDT", "WLD/USDT", "WOO/USDT", "XAI/USDT", "XLM/USDT",
    "XRP/USDT", "XTZ/USDT", "YFI/USDT", "YGG/USDT", "ZEC/USDT", "ZEN/USDT",
    "ZETA/USDT", "ZIL/USDT", "ZK/USDT", "ZRO/USDT", "ZRX/USDT"
]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s"
)

# Multi-Exchange Fallback (KuCoin -> OKX -> Binance) taaki GitHub/India me block na ho
EXCHANGES = [
    ("KuCoin", ccxt.kucoinfutures({"enableRateLimit": True, "timeout": 12000})),
    ("OKX", ccxt.okx({"enableRateLimit": True, "timeout": 12000, "options": {"defaultType": "swap"}})),
    ("Binance", ccxt.binanceusdm({"enableRateLimit": True, "timeout": 12000})),
]


# ============================================================
# STATE MANAGEMENT
# ============================================================

def now():
    return datetime.now(IST)


def default_state():
    return {
        "date": now().strftime("%Y-%m-%d"),
        "daily_losses": 0,
        "total_signals": 0,
        "wins": 0,
        "losses": 0,
        "cooldowns": {},
        "open_trades": []
    }


def load_state():
    if not STATE_FILE.exists():
        return default_state()
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        base = default_state()
        base.update(state)
        if base["date"] != now().strftime("%Y-%m-%d"):
            base["date"] = now().strftime("%Y-%m-%d")
            base["daily_losses"] = 0
        return base
    except Exception:
        logging.exception("State load failed")
        return default_state()


def _json_safe(obj):
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    return str(obj)


def save_state(state):
    temp = STATE_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=2, default=_json_safe), encoding="utf-8")
    temp.replace(STATE_FILE)


# ============================================================
# TELEGRAM
# ============================================================

def telegram(message):
    print(message)
    if not TOKEN or not CHAT_ID:
        return
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            json={
                "chat_id": CHAT_ID,
                "text": message,
                "parse_mode": "HTML"
            },
            timeout=15
        )
        response.raise_for_status()
    except Exception as exc:
        logging.error("Telegram error: %s", exc)


# ============================================================
# MARKET DATA ENGINE (MULTI-EXCHANGE LIVE)
# ============================================================

def _map_symbol(ex_name, symbol):
    if ex_name in ("KuCoin", "OKX"):
        return symbol.replace("/USDT", "/USDT:USDT")
    return symbol


def fetch_ohlcv(symbol, timeframe, limit=250):
    for ex_name, ex in EXCHANGES:
        try:
            mapped = _map_symbol(ex_name, symbol)
            raw = ex.fetch_ohlcv(mapped, timeframe=timeframe, limit=limit)
            if not raw or len(raw) < 210:
                continue

            df = pd.DataFrame(raw, columns=[
                "timestamp", "open", "high", "low", "close", "volume"
            ])
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
            for col in ["open", "high", "low", "close", "volume"]:
                df[col] = pd.to_numeric(df[col], errors="coerce")

            df = df.iloc[:-1].dropna().reset_index(drop=True)
            if len(df) >= 205:
                return df, ex_name
        except Exception:
            continue
    return None, None


def fetch_live_price(symbol):
    for ex_name, ex in EXCHANGES:
        try:
            mapped = _map_symbol(ex_name, symbol)
            ticker = ex.fetch_ticker(mapped)
            if ticker and ticker.get("last"):
                return float(ticker["last"])
        except Exception:
            continue
    return None


def fetch_orderbook(symbol):
    for ex_name, ex in EXCHANGES:
        try:
            mapped = _map_symbol(ex_name, symbol)
            book = ex.fetch_order_book(mapped, limit=20)
            bid_volume = sum(float(x[1]) for x in book["bids"][:10])
            ask_volume = sum(float(x[1]) for x in book["asks"][:10])
            total = bid_volume + ask_volume
            if total <= 0:
                continue
            return {
                "bid": bid_volume,
                "ask": ask_volume,
                "imbalance": (bid_volume - ask_volume) / total
            }
        except Exception:
            continue
    return None


def fetch_funding(symbol):
    for ex_name, ex in EXCHANGES:
        try:
            mapped = _map_symbol(ex_name, symbol)
            result = ex.fetch_funding_rate(mapped)
            if result and result.get("fundingRate") is not None:
                return float(result["fundingRate"])
        except Exception:
            continue
    return 0.0


# ============================================================
# TECHNICAL INDICATORS
# ============================================================

def add_indicators(df):
    df = df.copy()
    c = df["close"]
    h = df["high"]
    l = df["low"]
    v = df["volume"]

    for period in [9, 15, 20, 21, 50, 100, 200]:
        df[f"ema{period}"] = c.ewm(span=period, adjust=False).mean()

    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    df["macd"] = ema12 - ema26
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()

    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi"] = 100 - (100 / (1 + rs))

    previous = c.shift(1)
    tr = pd.concat([
        h - l,
        (h - previous).abs(),
        (l - previous).abs()
    ], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1/14, adjust=False).mean()

    up = h.diff()
    down = -l.diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0), index=df.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0), index=df.index)

    plus_di = 100 * plus_dm.ewm(alpha=1/14).mean() / df["atr"].replace(0, np.nan)
    minus_di = 100 * minus_dm.ewm(alpha=1/14).mean() / df["atr"].replace(0, np.nan)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)

    df["plus_di"] = plus_di
    df["minus_di"] = minus_di
    df["adx"] = dx.ewm(alpha=1/14).mean()

    mid = c.rolling(20).mean()
    std = c.rolling(20).std()
    df["bb_upper"] = mid + 2 * std
    df["bb_lower"] = mid - 2 * std
    df["bb_pct"] = (c - df["bb_lower"]) / (df["bb_upper"] - df["bb_lower"]).replace(0, np.nan)

    low14 = l.rolling(14).min()
    high14 = h.rolling(14).max()
    df["stoch_k"] = 100 * (c - low14) / (high14 - low14).replace(0, np.nan)
    df["stoch_d"] = df["stoch_k"].rolling(3).mean()

    typical = (h + l + c) / 3
    df["vwap"] = (typical * v).rolling(96).sum() / v.rolling(96).sum().replace(0, np.nan)

    df["obv"] = (np.sign(c.diff()).fillna(0) * v).cumsum()
    df["obv_ema"] = df["obv"].ewm(span=20, adjust=False).mean()

    raw_flow = typical * v
    positive = raw_flow.where(typical > typical.shift(1), 0).rolling(14).sum()
    negative = raw_flow.where(typical < typical.shift(1), 0).rolling(14).sum()
    df["mfi"] = 100 - (100 / (1 + positive / negative.replace(0, np.nan)))

    df["vol_ma"] = v.rolling(20).mean()
    df["vol_ratio"] = v / df["vol_ma"].replace(0, np.nan)

    df["support"] = l.rolling(10).min().shift(1)
    df["resistance"] = h.rolling(10).max().shift(1)

    upper = (h + l) / 2 + 3 * df["atr"]
    lower = (h + l) / 2 - 3 * df["atr"]
    direction = np.ones(len(df))
    for i in range(1, len(df)):
        if c.iloc[i] > upper.iloc[i - 1]:
            direction[i] = 1
        elif c.iloc[i] < lower.iloc[i - 1]:
            direction[i] = -1
        else:
            direction[i] = direction[i - 1]
    df["supertrend_dir"] = direction

    return df


# ============================================================
# TOP 14 VOTING ENGINE
# ============================================================

def get_votes(df):
    c = df.iloc[-1]
    p = df.iloc[-2]

    bull = [
        c.ema9 > c.ema15,
        c.close > c.ema50,
        c.ema50 > c.ema200,
        c.macd > c.macd_signal,
        c.macd > p.macd,
        50 <= c.rsi <= 72,
        c.supertrend_dir == 1,
        c.adx > 16 and c.plus_di > c.minus_di,
        c.bb_pct > 0.5,
        c.stoch_k > c.stoch_d,
        c.close > c.vwap,
        c.obv > c.obv_ema,
        c.vol_ratio >= 1.10 and c.close > c.open,
        50 <= c.mfi <= 80
    ]

    bear = [
        c.ema9 < c.ema15,
        c.close < c.ema50,
        c.ema50 < c.ema200,
        c.macd < c.macd_signal,
        c.macd < p.macd,
        28 <= c.rsi <= 50,
        c.supertrend_dir == -1,
        c.adx > 16 and c.minus_di > c.plus_di,
        c.bb_pct < 0.5,
        c.stoch_k < c.stoch_d,
        c.close < c.vwap,
        c.obv < c.obv_ema,
        c.vol_ratio >= 1.10 and c.close < c.open,
        20 <= c.mfi <= 50
    ]

    return sum(bool(x) for x in bull), sum(bool(x) for x in bear)


# ============================================================
# SMC DETECTION
# ============================================================

def detect_smc(df):
    c = df.iloc[-1]
    p = df.iloc[-2]

    bull_sweep = c.low < c.support and c.close > c.support and c.close > c.open
    bear_sweep = c.high > c.resistance and c.close < c.resistance and c.close < c.open

    bull_engulf = (
        p.close < p.open and c.close > c.open and
        c.open <= p.close and c.close >= p.open
    )
    bear_engulf = (
        p.close > p.open and c.close < c.open and
        c.open >= p.close and c.close <= p.open
    )

    bull_fvg = False
    bear_fvg = False
    if len(df) >= 4:
        first = df.iloc[-3]
        bull_fvg = c.low > first.high and c.close > c.open
        bear_fvg = c.high < first.low and c.close < c.open

    swing_high = df["high"].iloc[-22:-2].max()
    swing_low = df["low"].iloc[-22:-2].min()
    bull_bos = c.close > swing_high and p.close <= swing_high
    bear_bos = c.close < swing_low and p.close >= swing_low

    return {
        "bull_sweep": bool(bull_sweep),
        "bear_sweep": bool(bear_sweep),
        "bull_engulf": bool(bull_engulf),
        "bear_engulf": bool(bear_engulf),
        "bull_fvg": bool(bull_fvg),
        "bear_fvg": bool(bear_fvg),
        "bull_bos": bool(bull_bos),
        "bear_bos": bool(bear_bos)
    }


def timeframe_bias(df):
    if df is None:
        return "NEUTRAL"
    c = df.iloc[-1]
    if pd.isna(c.ema50) or pd.isna(c.ema200):
        return "NEUTRAL"
    if c.close > c.ema50 and c.ema50 > c.ema200:
        return "BULL"
    if c.close < c.ema50 and c.ema50 < c.ema200:
        return "BEAR"
    return "NEUTRAL"


def market_filters(symbol, direction):
    funding = fetch_funding(symbol)
    book = fetch_orderbook(symbol)

    if direction == "LONG" and funding > 0.001:
        return False, funding, book
    if direction == "SHORT" and funding < -0.001:
        return False, funding, book

    if book is not None:
        imbalance = book["imbalance"]
        if direction == "LONG" and imbalance < -0.25:
            return False, funding, book
        if direction == "SHORT" and imbalance > 0.25:
            return False, funding, book

    return True, funding, book


def format_price(price):
    if price >= 1000:
        return f"{price:,.2f}"
    if price >= 1:
        return f"{price:.4f}"
    if price >= 0.01:
        return f"{price:.6f}"
    return f"{price:.8f}"


# ============================================================
# SIGNAL ENGINE
# ============================================================

def analyze(symbol):
    df5, src5 = fetch_ohlcv(symbol, TIMEFRAME_FAST)
    df15, _ = fetch_ohlcv(symbol, TIMEFRAME_CONFIRM)

    if df5 is None or df15 is None:
        return None

    df5 = add_indicators(df5)
    df15 = add_indicators(df15)

    c = df5.iloc[-1]
    required = [
        "ema9", "ema15", "ema50", "ema200",
        "rsi", "atr", "adx", "bb_pct",
        "stoch_k", "stoch_d", "vwap",
        "obv_ema", "vol_ratio", "mfi"
    ]
    if any(pd.isna(c[x]) for x in required) or c.atr <= 0:
        return None

    # Anti-FOMO
    candle_range = c.high - c.low
    candle_body = abs(c.close - c.open)
    if candle_range <= 0 or candle_body / candle_range < 0.30:
        return None
    if candle_body > 2.4 * c.atr:
        return None
    if abs(c.close - c.ema15) > 2.3 * c.atr:
        return None

    bull_votes, bear_votes = get_votes(df5)
    smc = detect_smc(df5)
    bias15 = timeframe_bias(df15)

    smc_labels = []
    if smc["bull_sweep"] or smc["bear_sweep"]:
        smc_labels.append("SMC Sweep")
    if smc["bull_engulf"] or smc["bear_engulf"]:
        smc_labels.append("Engulfing OB")
    if smc["bull_fvg"] or smc["bear_fvg"]:
        smc_labels.append("FVG Retest")
    if smc["bull_bos"] or smc["bear_bos"]:
        smc_labels.append("Swing BOS")

    long_smc = any([smc["bull_sweep"], smc["bull_engulf"], smc["bull_fvg"], smc["bull_bos"]])
    short_smc = any([smc["bear_sweep"], smc["bear_engulf"], smc["bear_fvg"], smc["bear_bos"]])

    long_ok = (
        bull_votes >= MIN_VOTES and
        bull_votes > bear_votes and
        c.close > c.open and
        c.rsi >= 42 and
        (long_smc or c.ema9 > c.ema15) and
        bias15 == "BULL"
    )

    short_ok = (
        bear_votes >= MIN_VOTES and
        bear_votes > bull_votes and
        c.close < c.open and
        c.rsi <= 58 and
        (short_smc or c.ema9 < c.ema15) and
        bias15 == "BEAR"
    )

    if not long_ok and not short_ok:
        return None

    direction = "LONG" if long_ok else "SHORT"
    allowed, funding, book = market_filters(symbol, direction)
    if not allowed:
        return None

    votes = bull_votes if long_ok else bear_votes

    score = 7.5
    score += 0.75 if votes >= 12 else 0.25
    score += 0.75 if (long_smc or short_smc) else 0
    score += 0.5 if bias15 == ("BULL" if long_ok else "BEAR") else 0
    score += 0.5 if c.vol_ratio >= 1.25 else 0
    score = round(min(score, 10.0), 1)

    if score < MIN_SCORE:
        return None

    entry = float(c.close)
    atr = float(c.atr)

    if direction == "LONG":
        sl = entry - 1.35 * atr
        t1 = entry + 0.80 * atr
        t2 = entry + 1.55 * atr
        t3 = entry + 2.35 * atr
        t1_pct = ((t1 - entry) / entry) * 100
        sl_pct = ((entry - sl) / entry) * 100
    else:
        sl = entry + 1.35 * atr
        t1 = entry - 0.80 * atr
        t2 = entry - 1.55 * atr
        t3 = entry - 2.35 * atr
        t1_pct = ((entry - t1) / entry) * 100
        sl_pct = ((sl - entry) / entry) * 100

    if t1_pct < 0.30:
        return None

    return {
        "symbol": symbol,
        "direction": direction,
        "entry": entry,
        "sl": sl,
        "t1": t1,
        "t2": t2,
        "t3": t3,
        "t1_pct": round(t1_pct, 2),
        "sl_pct": round(sl_pct, 2),
        "score": score,
        "votes": int(votes),
        "bias15": bias15,
        "smc_str": " + ".join(smc_labels) if smc_labels else "EMA 9/15 Momentum",
        "funding": float(funding),
        "imbalance": float(book["imbalance"]) if book else 0.0,
        "source": src5,
        "timestamp": float(time.time()),
        "hit1": False,
        "hit2": False,
        "hit3": False
    }


def _safe_analyze(symbol):
    try:
        return analyze(symbol)
    except Exception:
        logging.exception("Analysis failed for %s", symbol)
        return None


# ============================================================
# LIVE TRADE TRACKER (T1 / T2 / T3 / SL ALERTS)
# ============================================================

def track_trades(state):
    for trade in list(state["open_trades"]):
        price = fetch_live_price(trade["symbol"])
        if price is None:
            continue

        is_long = trade["direction"] == "LONG"
        tag = f"<b>{trade['symbol']}</b> ({trade['direction']})"

        if time.time() - trade["timestamp"] > EXPIRY_HOURS * 3600:
            state["open_trades"].remove(trade)
            telegram(f"⏳ {tag}: 24h complete @ <b>${format_price(price)}</b> — Trade review/close karein.")
            continue

        sl_hit = price <= trade["sl"] if is_long else price >= trade["sl"]
        if sl_hit:
            state["open_trades"].remove(trade)
            if trade.get("hit2"):
                state["wins"] += 1
                telegram(f"✅ {tag}: T2 ke baad Trailing SL (T1) par safe profit exit @ <b>${format_price(price)}</b>!")
            elif trade.get("hit1"):
                state["wins"] += 1
                telegram(f"🟰 {tag}: T1 (50%) book ke baad Cost-to-Cost SL hit @ <b>${format_price(price)}</b> (No Loss)!")
            else:
                state["losses"] += 1
                state["daily_losses"] += 1
                telegram(f"❌ {tag}: SL HIT @ <b>${format_price(price)}</b> | Exit karein! (Aaj SL: {state['daily_losses']}/{MAX_DAILY_LOSSES})")
            continue

        t1_hit = price >= trade["t1"] if is_long else price <= trade["t1"]
        if not trade["hit1"] and t1_hit:
            trade["hit1"] = True
            trade["sl"] = trade["entry"]
            telegram(
                f"⚡ {tag}: <b>TARGET 1 HIT @ ${format_price(price)}</b>!\n"
                f"💰 50% profit book karein aur SL ko Entry (<b>${format_price(trade['entry'])}</b>) par le aayein!"
            )

        t2_hit = price >= trade["t2"] if is_long else price <= trade["t2"]
        if trade["hit1"] and not trade["hit2"] and t2_hit:
            trade["hit2"] = True
            trade["sl"] = trade["t1"]
            telegram(
                f"✅ {tag}: <b>TARGET 2 HIT @ ${format_price(price)}</b>!\n"
                f"💰 25% aur book karein aur SL ko T1 (<b>${format_price(trade['t1'])}</b>) par trail karein!"
            )

        t3_hit = price >= trade["t3"] if is_long else price <= trade["t3"]
        if trade["hit2"] and t3_hit:
            state["wins"] += 1
            state["open_trades"].remove(trade)
            telegram(
                f"🏆 {tag}: <b>ALL TARGETS (T1, T2, T3) HIT @ ${format_price(price)}</b>!\n"
                f"🎉 Poora profit book karke exit karein!"
            )


# ============================================================
# SEND REAL TRADING SIGNAL
# ============================================================

def publish_signal(state, signal):
    symbol = signal["symbol"]
    if any(t["symbol"] == symbol for t in state["open_trades"]):
        return
    if len(state["open_trades"]) >= MAX_OPEN_TRADES:
        return

    last = state["cooldowns"].get(symbol, 0)
    if time.time() - last < COOLDOWN_MINUTES * 60:
        return

    state["total_signals"] += 1
    state["open_trades"].append(signal)
    state["cooldowns"][symbol] = time.time()

    emoji = "🟢" if signal["direction"] == "LONG" else "🔴"
    action_line = "📈 Action: <b>BUY / LONG</b>" if signal["direction"] == "LONG" else "📉 Action: <b>SELL / SHORT</b>"
    time_str = now().strftime("%I:%M %p IST")

    telegram(
        f"{emoji} <b>COINPULSE 360 PRO REAL SIGNAL</b>\n\n"
        f"🪙 Pair: <b>{symbol}</b> (CoinDCX / CoinSwitch)\n"
        f"{action_line}\n"
        f"⭐ Accuracy: <b>{signal['score']}/10</b> | Votes: <b>{signal['votes']}/14</b>\n"
        f"⚙️ Leverage: <b>3x - 5x Isolated</b>\n"
        f"🎯 Entry: <b>${format_price(signal['entry'])}</b>\n\n"
        f"⚡ <b>FAST TARGET 1: ${format_price(signal['t1'])}</b> (+{signal['t1_pct']}%)\n"
        f"✅ Target 2: <b>${format_price(signal['t2'])}</b>\n"
        f"🏆 Target 3: <b>${format_price(signal['t3'])}</b>\n"
        f"🛡️ Stop-Loss: <b>${format_price(signal['sl'])}</b> (-{signal['sl_pct']}%)\n\n"
        f"📐 Setup: <b>{signal['smc_str']}</b> | 15m: <b>{signal['bias15']}</b>\n"
        f"📊 OrderBook: <b>{signal['imbalance']:+.2f}</b> | Funding: <b>{signal['funding']:.5f}</b>\n"
        f"📡 Data: {signal['source']} | ⏰ {time_str}\n"
        f"💡 <i>T1 hit par 50% book + SL entry par lagayein!</i>"
    )


# ============================================================
# MAIN SCANNER & RUNNER
# ============================================================

def run_scan(state):
    track_trades(state)

    if state["daily_losses"] >= MAX_DAILY_LOSSES:
        logging.warning("Daily SL limit reached (%d). Naye signals band.", MAX_DAILY_LOSSES)
        return

    open_symbols = {t["symbol"] for t in state["open_trades"]}
    if len(open_symbols) >= MAX_OPEN_TRADES:
        return

    todo = [
        sym for sym in PAIRS
        if sym not in open_symbols
        and (time.time() - state["cooldowns"].get(sym, 0)) >= COOLDOWN_MINUTES * 60
    ]

    with ThreadPoolExecutor(max_workers=6) as pool:
        candidates = [sig for sig in pool.map(_safe_analyze, todo) if sig]

    logging.info("Scanned %d A-Z pairs | Found %d confirmed signals", len(todo), len(candidates))

    candidates.sort(key=lambda x: (x["score"], x["votes"]), reverse=True)

    for signal in candidates[:2]:
        if len(state["open_trades"]) >= MAX_OPEN_TRADES:
            break
        publish_signal(state, signal)


def main():
    state = load_state()

    if "--once" in sys.argv:
        run_scan(state)
        save_state(state)
        return

    telegram("🚀 <b>COINPULSE 360 PRO REAL SIGNAL BOT STARTED (160+ A-Z PAIRS)</b>")
    while True:
        try:
            if now().strftime("%Y-%m-%d") != state["date"]:
                state["date"] = now().strftime("%Y-%m-%d")
                state["daily_losses"] = 0

            run_scan(state)
            save_state(state)
            time.sleep(SCAN_INTERVAL)
        except KeyboardInterrupt:
            save_state(state)
            break
        except Exception:
            logging.exception("Main loop error")
            save_state(state)
            time.sleep(30)


if __name__ == "__main__":
    main()
