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
# COINPULSE 360 PRO SMC - FIXED SNIPER EDITION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "coinpulse_state.json"

TOKEN = os.getenv("TELEGRAM_TOKEN", "9221211203:AAFTZf2XXYeUOKQm8rKda-oghMwxUtTgtcA")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "8614440597")

IST = timezone(timedelta(hours=5, minutes=30))

TIMEFRAME_SNIPER = "5m"
TIMEFRAME_SWING = "15m"
TIMEFRAME_HTF = "30m"

MIN_SCORE = 7.0
MAX_OPEN_TRADES = 6
COOLDOWN_MINUTES = 45
MAX_DAILY_SIGNALS = 15
MAX_DAILY_LOSSES = 4
EXPIRY_HOURS = 24
SCAN_INTERVAL = 90  # har 90 second mein scan

# Complete CoinDCX & CoinSwitch Supported Futures Pairs (160+ Coins)
PAIRS = [
    # Major & Layer 1
    "BTC/USDT", "ETH/USDT", "SOL/USDT", "XRP/USDT", "BNB/USDT", "ADA/USDT",
    "DOGE/USDT", "AVAX/USDT", "TRX/USDT", "DOT/USDT", "LINK/USDT", "TON/USDT",
    "LTC/USDT", "BCH/USDT", "UNI/USDT", "ATOM/USDT", "NEAR/USDT", "APT/USDT",
    "ICP/USDT", "FIL/USDT", "ETC/USDT", "SUI/USDT", "SEI/USDT", "TIA/USDT",
    "INJ/USDT", "ALGO/USDT", "VET/USDT", "HBAR/USDT", "XLM/USDT", "EOS/USDT",
    "XTZ/USDT", "THETA/USDT", "FLOW/USDT", "EGLD/USDT", "KAS/USDT", "FTM/USDT",
    "S/USDT", "KAVA/USDT", "ZIL/USDT", "IOTA/USDT", "NEO/USDT", "QTUM/USDT",
    "ONT/USDT", "ICX/USDT", "WAVES/USDT", "MINA/USDT", "CFX/USDT", "ASTR/USDT",
    "GLMR/USDT", "CELO/USDT", "ONE/USDT", "ROSE/USDT", "KSM/USDT", "ZEC/USDT",
    "DASH/USDT", "XMR/USDT", "ZEN/USDT", "ORDI/USDT", "SATS/USDT", "1000SATS/USDT",

    # Layer 2 & Scaling
    "ARB/USDT", "OP/USDT", "POL/USDT", "STRK/USDT", "ZK/USDT", "ZRO/USDT",
    "IMX/USDT", "MANTA/USDT", "METIS/USDT", "STX/USDT", "SCR/USDT", "BLAST/USDT",
    "MOVE/USDT", "LINEA/USDT", "TAIKO/USDT", "LRC/USDT", "SKL/USDT", "CELR/USDT",
    "CTSI/USDT", "ALT/USDT", "DYM/USDT", "SAGA/USDT", "OMNI/USDT", "BB/USDT",

    # AI, Compute & DePIN
    "TAO/USDT", "RENDER/USDT", "FET/USDT", "GRT/USDT", "WLD/USDT", "ARKM/USDT",
    "IO/USDT", "AKT/USDT", "AR/USDT", "THETA/USDT", "LPT/USDT", "OCEAN/USDT",
    "AGIX/USDT", "NMR/USDT", "RLC/USDT", "PHB/USDT", "AI/USDT", "NFP/USDT",
    "GRASS/USDT", "VIRTUAL/USDT", "AIXBT/USDT", "COOKIE/USDT", "KAITO/USDT",

    # DeFi, DEX & Restaking
    "AAVE/USDT", "MKR/USDT", "LDO/USDT", "ENA/USDT", "PENDLE/USDT", "JUP/USDT",
    "JTO/USDT", "PYTH/USDT", "EIGEN/USDT", "ONDO/USDT", "CRV/USDT", "DYDX/USDT",
    "ENS/USDT", "COMP/USDT", "SNX/USDT", "RUNE/USDT", "CAKE/USDT", "SUSHI/USDT",
    "1INCH/USDT", "BAL/USDT", "YFI/USDT", "UMA/USDT", "API3/USDT", "BAND/USDT",
    "TRB/USDT", "ETHFI/USDT", "REZ/USDT", "KMNO/USDT", "DRIFT/USDT", "RAY/USDT",
    "ORCA/USDT", "GMX/USDT", "GNS/USDT", "PERP/USDT", "LQTY/USDT", "RSR/USDT",
    "OM/USDT", "TRU/USDT", "POLYX/USDT", "MORPHO/USDT", "USUAL/USDT", "COW/USDT",

    # Gaming, Metaverse & NFT
    "GALA/USDT", "SAND/USDT", "MANA/USDT", "AXS/USDT", "CHZ/USDT", "ENJ/USDT",
    "ILV/USDT", "PIXEL/USDT", "PORTAL/USDT", "ACE/USDT", "XAI/USDT", "BEAMX/USDT",
    "SUPER/USDT", "YGG/USDT", "GMT/USDT", "APE/USDT", "BLUR/USDT", "MAGIC/USDT",
    "BIGTIME/USDT", "MAVIA/USDT", "HMSTR/USDT", "CATI/USDT", "DOGS/USDT", "NOT/USDT",

    # High-Momentum Meme Coins
    "SHIB/USDT", "1000SHIB/USDT", "PEPE/USDT", "1000PEPE/USDT", "BONK/USDT",
    "1000BONK/USDT", "WIF/USDT", "FLOKI/USDT", "1000FLOKI/USDT", "POPCAT/USDT",
    "BOME/USDT", "MEME/USDT", "TURBO/USDT", "NEIRO/USDT", "1000NEIROCTO/USDT",
    "PNUT/USDT", "ACT/USDT", "GOAT/USDT", "MOODENG/USDT", "BRETT/USDT",
    "MEW/USDT", "MYRO/USDT", "COQ/USDT", "1000RATS/USDT", "PENGU/USDT", "TRUMP/USDT",

    # Infrastructure, Storage & Payments
    "STORJ/USDT", "ANKR/USDT", "HOT/USDT", "BAT/USDT", "ZRX/USDT", "KNC/USDT",
    "AUDIO/USDT", "MASK/USDT", "SSV/USDT", "BICO/USDT", "ACH/USDT", "COTI/USDT",
    "CHR/USDT", "DUSK/USDT", "HIFI/USDT", "LEVER/USDT", "LIT/USDT", "HIGH/USDT",
    "BAKE/USDT", "PEOPLE/USDT", "LUNA2/USDT", "LUNC/USDT", "USTC/USDT", "JASMY/USDT"
]

# Duplicate pairs automatically remove (order preserve)
PAIRS = list(dict.fromkeys(PAIRS))

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")

EXCHANGES = [
    ("KuCoin", ccxt.kucoinfutures({"enableRateLimit": True, "timeout": 10000})),
    ("OKX", ccxt.okx({"enableRateLimit": True, "timeout": 10000, "options": {"defaultType": "swap"}})),
    ("Binance", ccxt.binanceusdm({"enableRateLimit": True, "timeout": 10000})),
]


def now():
    return datetime.now(IST)


def default_state():
    return {
        "date": now().strftime("%Y-%m-%d"),
        "daily_signals": 0,
        "daily_losses": 0,
        "total_signals": 0,
        "wins": 0,
        "losses": 0,
        "cooldowns": {},
        "open_trades": [],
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
            base["daily_signals"] = 0
            base["daily_losses"] = 0
        return base
    except Exception:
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


def telegram(message):
    print(message)
    if not TOKEN or not CHAT_ID:
        return
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            json={"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"},
            timeout=15,
        )
        if r.status_code != 200:
            logging.error("Telegram API Error %s: %s", r.status_code, r.text)
    except Exception as exc:
        logging.error("Telegram connection error: %s", exc)


def _map_symbol(ex_name, symbol):
    if ex_name in ("KuCoin", "OKX"):
        return symbol.replace("/USDT", "/USDT:USDT")
    return symbol


def fetch_ohlcv(symbol, timeframe, limit=90, preferred_ex=None):
    ordered = EXCHANGES
    if preferred_ex:
        ordered = [x for x in EXCHANGES if x[0] == preferred_ex] + [
            x for x in EXCHANGES if x[0] != preferred_ex
        ]
    for ex_name, ex in ordered:
        try:
            mapped = _map_symbol(ex_name, symbol)
            raw = ex.fetch_ohlcv(mapped, timeframe=timeframe, limit=limit)
            if not raw or len(raw) < 60:
                continue
            df = pd.DataFrame(raw, columns=["timestamp", "open", "high", "low", "close", "volume"])
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
            for col in ["open", "high", "low", "close", "volume"]:
                df[col] = pd.to_numeric(df[col], errors="coerce")
            df = df.iloc[:-1].dropna().reset_index(drop=True)
            if len(df) >= 55:
                return df, ex_name
        except Exception:
            continue
    return None, None


def fetch_live_price(symbol):
    for ex_name, ex in EXCHANGES:
        try:
            ticker = ex.fetch_ticker(_map_symbol(ex_name, symbol))
            if ticker and ticker.get("last"):
                return float(ticker["last"])
        except Exception:
            continue
    return None


def fetch_orderbook(symbol):
    for ex_name, ex in EXCHANGES:
        try:
            book = ex.fetch_order_book(_map_symbol(ex_name, symbol), limit=15)
            bid_vol = sum(float(x[1]) for x in book["bids"][:10])
            ask_vol = sum(float(x[1]) for x in book["asks"][:10])
            total = bid_vol + ask_vol
            if total <= 0:
                continue
            return {"bid": bid_vol, "ask": ask_vol, "imbalance": (bid_vol - ask_vol) / total}
        except Exception:
            continue
    return None


def fetch_funding(symbol):
    for ex_name, ex in EXCHANGES:
        try:
            result = ex.fetch_funding_rate(_map_symbol(ex_name, symbol))
            if result and result.get("fundingRate") is not None:
                return float(result["fundingRate"])
        except Exception:
            continue
    return 0.0


def add_indicators(df):
    df = df.copy()
    c, h, l, v = df["close"], df["high"], df["low"], df["volume"]
    for period in [9, 15, 20, 21, 50]:
        df[f"ema{period}"] = c.ewm(span=period, adjust=False).mean()

    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    df["macd"] = ema12 - ema26
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()

    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    df["rsi"] = 100 - (100 / (1 + gain / loss.replace(0, np.nan)))

    previous = c.shift(1)
    tr = pd.concat([h - l, (h - previous).abs(), (l - previous).abs()], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()

    up, down = h.diff(), -l.diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0), index=df.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0), index=df.index)
    plus_di = 100 * plus_dm.ewm(alpha=1 / 14).mean() / df["atr"].replace(0, np.nan)
    minus_di = 100 * minus_dm.ewm(alpha=1 / 14).mean() / df["atr"].replace(0, np.nan)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    df["adx"] = dx.ewm(alpha=1 / 14).mean()

    df["vol_ma"] = v.rolling(20).mean()
    df["vol_ratio"] = v / df["vol_ma"].replace(0, np.nan)
    df["support_10"] = l.rolling(10).min().shift(1)
    df["resistance_10"] = h.rolling(10).max().shift(1)

    hl2 = (h + l) / 2.0
    upper_basic = hl2 + 3.0 * df["atr"]
    lower_basic = hl2 - 3.0 * df["atr"]
    upper_band, lower_band = upper_basic.copy(), lower_basic.copy()
    st_dir = pd.Series(1, index=df.index)
    for i in range(1, len(df)):
        upper_band.iloc[i] = (
            upper_basic.iloc[i]
            if (upper_basic.iloc[i] < upper_band.iloc[i - 1] or c.iloc[i - 1] > upper_band.iloc[i - 1])
            else upper_band.iloc[i - 1]
        )
        lower_band.iloc[i] = (
            lower_basic.iloc[i]
            if (lower_basic.iloc[i] > lower_band.iloc[i - 1] or c.iloc[i - 1] < lower_band.iloc[i - 1])
            else lower_band.iloc[i - 1]
        )
        if st_dir.iloc[i - 1] == 1:
            st_dir.iloc[i] = -1 if c.iloc[i] < lower_band.iloc[i] else 1
        else:
            st_dir.iloc[i] = 1 if c.iloc[i] > upper_band.iloc[i] else -1
    df["supertrend_dir"] = st_dir
    return df


def detect_5m_sniper(df5):
    c, p = df5.iloc[-1], df5.iloc[-2]
    bull_sweep = (
        ((c.low < c.support_10 and c.close > c.support_10) or (p.low < p.support_10 and p.close > p.support_10))
        and c.close > c.open
    )
    bear_sweep = (
        ((c.high > c.resistance_10 and c.close < c.resistance_10) or (p.high > p.resistance_10 and p.close < p.resistance_10))
        and c.close < c.open
    )
    p_body, c_body = abs(p.close - p.open), abs(c.close - c.open)
    bull_engulf = (
        p_body > 0
        and p.close < p.open
        and c.close > c.open
        and c.open <= p.close
        and c.close >= p.open
        and c_body >= (1.05 * p_body)
    )
    bear_engulf = (
        p_body > 0
        and p.close > p.open
        and c.close < c.open
        and c.open >= p.close
        and c.close <= p.open
        and c_body >= (1.05 * p_body)
    )
    bull_fvg, bear_fvg = False, False
    for idx in range(len(df5) - 7, len(df5) - 2):
        if idx < 2:
            continue
        c1, c3 = df5.iloc[idx - 2], df5.iloc[idx]
        if c3.low > c1.high and c.low <= c3.low and c.close > c1.high and c.close > c.open:
            bull_fvg = True
        if c3.high < c1.low and c.high >= c3.high and c.close < c1.low and c.close < c.open:
            bear_fvg = True

    swing_high = df5["high"].iloc[-20:-2].max()
    swing_low = df5["low"].iloc[-20:-2].min()
    bull_bos = c.close > swing_high and p.close <= swing_high and c.close > c.open
    bear_bos = c.close < swing_low and p.close >= swing_low and c.close < c.open

    ema_bull = (
        (p.ema9 <= p.ema15 and c.ema9 > c.ema15)
        or (c.ema9 > c.ema15 and c.low <= c.ema20 and c.close > c.ema9)
    ) and c.close > c.open
    ema_bear = (
        (p.ema9 >= p.ema15 and c.ema9 < c.ema15)
        or (c.ema9 < c.ema15 and c.high >= c.ema20 and c.close < c.ema9)
    ) and c.close < c.open

    return {
        "bull_sweep": bool(bull_sweep),
        "bear_sweep": bool(bear_sweep),
        "bull_engulf": bool(bull_engulf),
        "bear_engulf": bool(bear_engulf),
        "bull_fvg": bool(bull_fvg),
        "bear_fvg": bool(bear_fvg),
        "bull_bos": bool(bull_bos),
        "bear_bos": bool(bear_bos),
        "ema_bull": bool(ema_bull),
        "ema_bear": bool(ema_bear),
    }


def get_htf_structure(df, lookback=35, require_strong=False):
    if df is None or len(df) < 50:
        return "NEUTRAL", None, None, None
    c = df.iloc[-1]
    if pd.isna(c.ema21) or pd.isna(c.ema50) or pd.isna(c.atr) or pd.isna(c.adx):
        return "NEUTRAL", None, None, None
    major_supply = float(df["high"].iloc[-lookback:-1].max())
    major_demand = float(df["low"].iloc[-lookback:-1].min())
    atr_val = float(c.atr)
    if require_strong and c.adx < 14:
        return "NEUTRAL", major_supply, major_demand, atr_val
    if c.close > c.ema21 and c.ema21 > c.ema50 and c.supertrend_dir == 1:
        return "BULL", major_supply, major_demand, atr_val
    if c.close < c.ema21 and c.ema21 < c.ema50 and c.supertrend_dir == -1:
        return "BEAR", major_supply, major_demand, atr_val
    return "NEUTRAL", major_supply, major_demand, atr_val


def market_filters(symbol, direction):
    funding = fetch_funding(symbol)
    book = fetch_orderbook(symbol)
    if direction == "LONG" and funding > 0.0015:
        return False, funding, book
    if direction == "SHORT" and funding < -0.0015:
        return False, funding, book
    if book is not None:
        if direction == "LONG" and book["imbalance"] < -0.35:
            return False, funding, book
        if direction == "SHORT" and book["imbalance"] > 0.35:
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


def analyze(symbol):
    df15, src = fetch_ohlcv(symbol, TIMEFRAME_SWING, limit=85)
    if df15 is None:
        return None
    df30, _ = fetch_ohlcv(symbol, TIMEFRAME_HTF, limit=75, preferred_ex=src)
    if df30 is None:
        return None

    df15, df30 = add_indicators(df15), add_indicators(df30)
    # 15m par strong direction confirm (EMA21/50 + SuperTrend + ADX >= 14)
    bias15, sup15, dem15, atr15 = get_htf_structure(df15, lookback=40, require_strong=True)
    # 30m par bhi same direction confirm
    bias30, sup30, dem30, _ = get_htf_structure(df30, lookback=30, require_strong=False)

    if not ((bias15 == "BULL" and bias30 == "BULL") or (bias15 == "BEAR" and bias30 == "BEAR")):
        return None

    df5, _ = fetch_ohlcv(symbol, TIMEFRAME_SNIPER, limit=85, preferred_ex=src)
    if df5 is None:
        return None
    df5 = add_indicators(df5)
    c5 = df5.iloc[-1]

    required = ["ema9", "ema15", "ema20", "ema50", "macd", "macd_signal", "rsi", "atr", "adx", "vol_ratio", "supertrend_dir"]
    if any(pd.isna(c5[x]) for x in required) or c5.atr <= 0 or atr15 is None or atr15 <= 0:
        return None

    candle_range = c5.high - c5.low
    candle_body = abs(c5.close - c5.open)
    if candle_range <= 0 or (candle_body / candle_range) < 0.30:
        return None
    if candle_body > 2.5 * c5.atr:
        return None

    smc5 = detect_5m_sniper(df5)
    long_trigger = any([smc5["bull_sweep"], smc5["bull_engulf"], smc5["bull_fvg"], smc5["bull_bos"], smc5["ema_bull"]])
    short_trigger = any([smc5["bear_sweep"], smc5["bear_engulf"], smc5["bear_fvg"], smc5["bear_bos"], smc5["ema_bear"]])

    long_sniper = (
        bias15 == "BULL"
        and long_trigger
        and c5.close > c5.open
        and c5.close > c5.ema50
        and (44 <= c5.rsi <= 69)
        and c5.adx >= 11
        and c5.vol_ratio >= 1.0
    )
    short_sniper = (
        bias15 == "BEAR"
        and short_trigger
        and c5.close < c5.open
        and c5.close < c5.ema50
        and (31 <= c5.rsi <= 56)
        and c5.adx >= 11
        and c5.vol_ratio >= 1.0
    )

    if not long_sniper and not short_sniper:
        return None

    direction = "LONG" if long_sniper else "SHORT"
    allowed, funding, book = market_filters(symbol, direction)
    if not allowed:
        return None

    entry = float(c5.close)
    atr_5m = float(c5.atr)

    # Chhota SL + Bada Profit (High Risk:Reward)
    if direction == "LONG":
        walls = [w for w in [sup15, sup30] if w is not None and w > entry]
        reversal_wall = min(walls) if walls else (entry + 5.2 * atr15)
        room_to_wall = reversal_wall - entry
        if room_to_wall < (1.40 * atr15):
            return None
        sl = max(entry - (1.8 * atr_5m), entry - (0.95 * atr15))
        t1 = entry + (1.45 * atr15)
        t2 = min(entry + (2.75 * atr15), reversal_wall - (0.20 * atr15))
        t3 = min(entry + (4.00 * atr15), reversal_wall - (0.05 * atr15))
        if t2 <= t1:
            t2 = entry + (2.25 * atr15)
        if t3 <= t2:
            t3 = t2 + (1.10 * atr15)
        t1_pct = ((t1 - entry) / entry) * 100
        t3_pct = ((t3 - entry) / entry) * 100
        sl_pct = ((entry - sl) / entry) * 100
    else:
        floors = [f for f in [dem15, dem30] if f is not None and f < entry]
        reversal_wall = max(floors) if floors else (entry - 5.2 * atr15)
        room_to_wall = entry - reversal_wall
        if room_to_wall < (1.40 * atr15):
            return None
        sl = min(entry + (1.8 * atr_5m), entry + (0.95 * atr15))
        t1 = entry - (1.45 * atr15)
        t2 = max(entry - (2.75 * atr15), reversal_wall + (0.20 * atr15))
        t3 = max(entry - (4.00 * atr15), reversal_wall + (0.05 * atr15))
        if t2 >= t1:
            t2 = entry - (2.25 * atr15)
        if t3 >= t2:
            t3 = t2 - (1.10 * atr15)
        t1_pct = ((entry - t1) / entry) * 100
        t3_pct = ((entry - t3) / entry) * 100
        sl_pct = ((sl - entry) / entry) * 100

    if t1_pct < 0.75:
        return None

    smc_labels = []
    if smc5["bull_sweep"] or smc5["bear_sweep"]:
        smc_labels.append("5m SMC Sweep")
    if smc5["bull_engulf"] or smc5["bear_engulf"]:
        smc_labels.append("5m Engulfing")
    if smc5["bull_fvg"] or smc5["bear_fvg"]:
        smc_labels.append("5m FVG Bounce")
    if smc5["bull_bos"] or smc5["bear_bos"]:
        smc_labels.append("5m BOS")
    if smc5["ema_bull"] or smc5["ema_bear"]:
        smc_labels.append("5m EMA Bounce")

    score = 7.5
    if len(smc_labels) >= 2:
        score += 0.7
    if any([smc5["bull_sweep"], smc5["bear_sweep"], smc5["bull_engulf"], smc5["bear_engulf"]]):
        score += 0.5
    if (direction == "LONG" and c5.supertrend_dir == 1) or (direction == "SHORT" and c5.supertrend_dir == -1):
        score += 0.4
    if (direction == "LONG" and c5.macd > c5.macd_signal) or (direction == "SHORT" and c5.macd < c5.macd_signal):
        score += 0.4
    if c5.vol_ratio >= 1.35:
        score += 0.5
    score = round(min(score, 10.0), 1)

    if score < MIN_SCORE:
        return None

    return {
        "symbol": symbol,
        "direction": direction,
        "entry": entry,
        "sl": sl,
        "t1": t1,
        "t2": t2,
        "t3": t3,
        "reversal_wall": reversal_wall,
        "t1_pct": round(t1_pct, 2),
        "t3_pct": round(t3_pct, 2),
        "sl_pct": round(sl_pct, 2),
        "score": score,
        "vol_ratio": round(float(c5.vol_ratio), 2),
        "smc_str": " + ".join(smc_labels[:3]),
        "funding": float(funding),
        "imbalance": float(book["imbalance"]) if book else 0.0,
        "source": src,
        "timestamp": float(time.time()),
        "hit1": False,
        "hit2": False,
        "hit3": False,
    }


def _safe_analyze(symbol):
    try:
        return analyze(symbol)
    except Exception:
        return None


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

        if not trade["hit1"] and (price >= trade["t1"] if is_long else price <= trade["t1"]):
            trade["hit1"] = True
            trade["sl"] = trade["entry"]
            telegram(
                f"⚡ {tag}: <b>TARGET 1 HIT (+{trade['t1_pct']}%) @ ${format_price(price)}</b>!\n"
                f"💰 50% profit book karein aur SL ko Entry (<b>${format_price(trade['entry'])}</b>) par le aayein!"
            )

        if trade["hit1"] and not trade["hit2"] and (price >= trade["t2"] if is_long else price <= trade["t2"]):
            trade["hit2"] = True
            trade["sl"] = trade["t1"]
            telegram(
                f"✅ {tag}: <b>TARGET 2 HIT @ ${format_price(price)}</b>!\n"
                f"💰 25% aur book karein aur SL ko T1 (<b>${format_price(trade['t1'])}</b>) par trail karein!"
            )

        if trade["hit2"] and (price >= trade["t3"] if is_long else price <= trade["t3"]):
            state["wins"] += 1
            state["open_trades"].remove(trade)
            telegram(
                f"🏆 {tag}: <b>ALL TARGETS (T1, T2, T3 +{trade['t3_pct']}%) HIT @ ${format_price(price)}</b>!\n"
                f"🎉 Reversal zone se pehle poora profit book karke exit karein!"
            )


def publish_signal(state, signal):
    if state["daily_signals"] >= MAX_DAILY_SIGNALS:
        return
    symbol = signal["symbol"]
    if any(t["symbol"] == symbol for t in state["open_trades"]):
        return
    if len(state["open_trades"]) >= MAX_OPEN_TRADES:
        return
    last = state["cooldowns"].get(symbol, 0)
    if time.time() - last < COOLDOWN_MINUTES * 60:
        return

    state["daily_signals"] += 1
    state["total_signals"] += 1
    state["open_trades"].append(signal)
    state["cooldowns"][symbol] = time.time()

    emoji = "🟢" if signal["direction"] == "LONG" else "🔴"
    action_line = (
        "📈 Action: <b>BUY / LONG (15m Confirmed Sniper)</b>"
        if signal["direction"] == "LONG"
        else "📉 Action: <b>SELL / SHORT (15m Confirmed Sniper)</b>"
    )
    wall_label = "Major Resistance (Reversal Zone)" if signal["direction"] == "LONG" else "Major Support (Reversal Zone)"
    trend_dir = "CONFIRMED BULL" if signal["direction"] == "LONG" else "CONFIRMED BEAR"
    time_str = now().strftime("%I:%M %p IST")

    telegram(
        f"{emoji} <b>COINPULSE 360 PRO SNIPER SIGNAL ({state['daily_signals']}/{MAX_DAILY_SIGNALS})</b>\n\n"
        f"🪙 Pair: <b>{symbol}</b> (CoinDCX / CoinSwitch)\n"
        f"{action_line}\n"
        f"⭐ Accuracy: <b>{signal['score']}/10</b> | Vol: <b>{signal['vol_ratio']}x</b> | 15m+30m: <b>{trend_dir}</b>\n"
        f"⚙️ Leverage: <b>3x - 5x Isolated</b>\n"
        f"🎯 5m Sniper Entry: <b>${format_price(signal['entry'])}</b>\n\n"
        f"⚡ <b>TARGET 1: ${format_price(signal['t1'])}</b> (+{signal['t1_pct']}%)\n"
        f"✅ Target 2: <b>${format_price(signal['t2'])}</b>\n"
        f"🏆 Target 3: <b>${format_price(signal['t3'])}</b> (+{signal['t3_pct']}%)\n"
        f"🛡️ Tight Sniper SL: <b>${format_price(signal['sl'])}</b> (-{signal['sl_pct']}%)\n"
        f"🚧 {wall_label}: <b>${format_price(signal['reversal_wall'])}</b>\n\n"
        f"📐 Trigger: <b>{signal['smc_str']}</b>\n"
        f"📊 OrderBook: <b>{signal['imbalance']:+.2f}</b> | Funding: <b>{signal['funding']:.5f}</b>\n"
        f"📡 Data: {signal['source']} | ⏰ {time_str}\n"
        f"💡 <i>T1 hit par 50% book + SL entry par lagayein!</i>"
    )


def run_scan(state):
    track_trades(state)
    if state["daily_losses"] >= MAX_DAILY_LOSSES:
        logging.info("Daily loss limit reached (%s/%s)", state["daily_losses"], MAX_DAILY_LOSSES)
        return
    if state["daily_signals"] >= MAX_DAILY_SIGNALS:
        logging.info("Daily signal limit reached (%s/%s)", state["daily_signals"], MAX_DAILY_SIGNALS)
        return
    open_symbols = {t["symbol"] for t in state["open_trades"]}
    if len(open_symbols) >= MAX_OPEN_TRADES:
        return
    todo = [
        sym
        for sym in PAIRS
        if sym not in open_symbols and (time.time() - state["cooldowns"].get(sym, 0)) >= COOLDOWN_MINUTES * 60
    ]

    with ThreadPoolExecutor(max_workers=12) as pool:
        candidates = [sig for sig in pool.map(_safe_analyze, todo) if sig]

    logging.info("Scanned %d pairs | Found %d signals", len(todo), len(candidates))
    candidates.sort(key=lambda x: x["score"], reverse=True)

    for signal in candidates[:3]:
        if len(state["open_trades"]) >= MAX_OPEN_TRADES or state["daily_signals"] >= MAX_DAILY_SIGNALS:
            break
        publish_signal(state, signal)


def main():
    state = load_state()
    if "--once" in sys.argv:
        run_scan(state)
        save_state(state)
        return

    # Default mode: bina kisi flag ke bhi continuous chalega
    telegram(
        "🚀 <b>COINPULSE 360 FAST SNIPER STARTED</b>\n"
        f"Scanning {len(PAIRS)} Top Coins (15m+30m Confirmed -> 5m SMC | Max {MAX_DAILY_SIGNALS} Signals/Day)."
    )
    while True:
        try:
            if now().strftime("%Y-%m-%d") != state["date"]:
                state["date"] = now().strftime("%Y-%m-%d")
                state["daily_signals"] = 0
                state["daily_losses"] = 0
            run_scan(state)
            save_state(state)
            time.sleep(SCAN_INTERVAL)
        except KeyboardInterrupt:
            print("Bot stopped by user.")
            break
        except Exception as e:
            logging.error(f"Error: {e}")
            time.sleep(30)


if __name__ == "__main__":
    main()
