import os
import json
import time
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import yfinance as yf
import requests

# ========================================================
# COINPULSE 360 PRO SWING SMC BOT (1-2 DAYS HOLD + LIVE ENTRY SYNC)
# Timeframes: 4-Hour Macro Trend + 1-Hour Precision Entry + Live Price Check
# Strategy: 4H Trend Alignment + 1H Liquidity Sweep/Pullback + EMA 50 + Supertrend + MACD + ADX
# Risk Management: Live-Adjusted Smart Structural SL & 3-Tier Swing Targets (T1, T2, T3)
# ========================================================

BASE_DIR = Path(__file__).resolve().parent

TOKEN = os.getenv("TELEGRAM_TOKEN", "9221211203:AAFTZf2XXYeUOKQm8rKda-oghMwxUtTgtcA").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "8614440597").strip()

STATE_FILE = BASE_DIR / "crypto_swing_state.json"
IST = timezone(timedelta(hours=5, minutes=30))

COOLDOWN_HOURS = 6       # Ek coin par 6 ghante baad hi dobara swing signal aayega
DAILY_SIGNAL_LIMIT = 10  # Roz 5 se 10 top confirmed swing signals
MAX_SLIPPAGE_PCT = 0.60  # Agar live price candle close se 0.60% se zyada bhaag chuka hai toh skip karein

# All CoinDCX & CoinSwitch Liquid Crypto Futures/Spot Pairs (210+ Coins)
CRYPTO_PAIRS = {
    # Top Market Cap & Layer 1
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
    "ETCUSDT": "ETC-USD",
    "EOSUSDT": "EOS-USD",
    "XTZUSDT": "XTZ-USD",
    "THETAUSDT": "THETA-USD",
    "FLOWUSDT": "FLOW-USD",
    "EGLDUSDT": "EGLD-USD",
    "KASUSDT": "KAS-USD",
    "FTMUSDT": "FTM-USD",
    "SUSDT": "S-USD",
    "KAVAUSDT": "KAVA-USD",
    "ZILUSDT": "ZIL-USD",
    "IOTAUSDT": "IOTA-USD",
    "NEOUSDT": "NEO-USD",
    "QTUMUSDT": "QTUM-USD",
    "ONTUSDT": "ONT-USD",
    "ICXUSDT": "ICX-USD",
    "WAVESUSDT": "WAVES-USD",
    "MINAUSDT": "MINA-USD",
    "CFXUSDT": "CFX-USD",
    "ASTRUSDT": "ASTR-USD",
    "GLMRUSDT": "GLMR-USD",
    "CELOUSDT": "CELO-USD",
    "ONEUSDT": "ONE-USD",
    "ROSEUSDT": "ROSE-USD",
    "KSMUSDT": "KSM-USD",
    "ZECUSDT": "ZEC-USD",
    "DASHUSDT": "DASH-USD",
    "XMRUSDT": "XMR-USD",
    "ZENUSDT": "ZEN-USD",
    "ORDIUSDT": "ORDI-USD",
    "1000SATSUSDT": "SATS-USD",
    "STXUSDT": "STX4847-USD",

    # Layer 2 & Modular Chains
    "POLUSDT": "POL28321-USD",
    "ARBUSDT": "ARB11841-USD",
    "OPUSDT": "OP-USD",
    "STRKUSDT": "STRK22691-USD",
    "ZKUSDT": "ZK-USD",
    "ZROUSDT": "ZRO-USD",
    "IMXUSDT": "IMX10603-USD",
    "MANTAUSDT": "MANTA-USD",
    "METISUSDT": "METIS-USD",
    "SCRUSDT": "SCR-USD",
    "BLASTUSDT": "BLAST-USD",
    "MOVEUSDT": "MOVE-USD",
    "LINEAUSDT": "LINEA-USD",
    "TAIKOUSDT": "TAIKO-USD",
    "LRCUSDT": "LRC-USD",
    "SKLUSDT": "SKL-USD",
    "CELRUSDT": "CELR-USD",
    "CTSIUSDT": "CTSI-USD",
    "ALTUSDT": "ALT-USD",
    "DYMUSDT": "DYM-USD",
    "SAGAUSDT": "SAGA-USD",
    "OMNIUSDT": "OMNI-USD",
    "BBUSDT": "BB-USD",
    "TIAUSDT": "TIA22861-USD",
    "SEIUSDT": "SEI-USD",

    # AI, Compute & DePIN
    "TAOUSDT": "TAO22974-USD",
    "RENDERUSDT": "RENDER-USD",
    "FETUSDT": "FET-USD",
    "GRTUSDT": "GRT6719-USD",
    "WLDUSDT": "WLD-USD",
    "ARKMUSDT": "ARKM-USD",
    "IOUSDT": "IO-USD",
    "AKTUSDT": "AKT-USD",
    "ARUSDT": "AR-USD",
    "LPTUSDT": "LPT-USD",
    "OCEANUSDT": "OCEAN-USD",
    "AGIXUSDT": "AGIX-USD",
    "NMRUSDT": "NMR-USD",
    "RLCUSDT": "RLC-USD",
    "PHBUSDT": "PHB-USD",
    "AIUSDT": "AI-USD",
    "NFPUSDT": "NFP-USD",
    "GRASSUSDT": "GRASS-USD",
    "VIRTUALUSDT": "VIRTUAL-USD",
    "AIXBTUSDT": "AIXBT-USD",
    "COOKIEUSDT": "COOKIE-USD",
    "KAITOUSDT": "KAITO-USD",

    # DeFi, DEX & Restaking
    "AAVEUSDT": "AAVE-USD",
    "MKRUSDT": "MKR-USD",
    "LDOUSDT": "LDO-USD",
    "ENAUSDT": "ENA-USD",
    "PENDLEUSDT": "PENDLE-USD",
    "JUPUSDT": "JUP29210-USD",
    "JTOUSDT": "JTO-USD",
    "PYTHUSDT": "PYTH-USD",
    "EIGENUSDT": "EIGEN-USD",
    "ONDOUSDT": "ONDO-USD",
    "CRVUSDT": "CRV-USD",
    "DYDXUSDT": "DYDX-USD",
    "ENSUSDT": "ENS-USD",
    "COMPUSDT": "COMP-USD",
    "SNXUSDT": "SNX-USD",
    "RUNEUSDT": "RUNE-USD",
    "INJUSDT": "INJ-USD",
    "CAKEUSDT": "CAKE-USD",
    "SUSHIUSDT": "SUSHI-USD",
    "1INCHUSDT": "1INCH-USD",
    "BALUSDT": "BAL-USD",
    "YFIUSDT": "YFI-USD",
    "UMAUSDT": "UMA-USD",
    "API3USDT": "API3-USD",
    "BANDUSDT": "BAND-USD",
    "TRBUSDT": "TRB-USD",
    "ETHFIUSDT": "ETHFI-USD",
    "REZUSDT": "REZ-USD",
    "KMNOUSDT": "KMNO-USD",
    "DRIFTUSDT": "DRIFT-USD",
    "RAYUSDT": "RAY-USD",
    "ORCAUSDT": "ORCA-USD",
    "GMXUSDT": "GMX-USD",
    "GNSUSDT": "GNS-USD",
    "PERPUSDT": "PERP-USD",
    "LQTYUSDT": "LQTY-USD",
    "RSRUSDT": "RSR-USD",
    "OMUSDT": "OM-USD",
    "TRUUSDT": "TRU-USD",
    "POLYXUSDT": "POLYX-USD",
    "MORPHOUSDT": "MORPHO-USD",
    "USUALUSDT": "USUAL-USD",
    "COWUSDT": "COW-USD",

    # Gaming, Metaverse & Web3
    "GALAUSDT": "GALA-USD",
    "SANDUSDT": "SAND-USD",
    "MANAUSDT": "MANA-USD",
    "AXSUSDT": "AXS-USD",
    "CHZUSDT": "CHZ-USD",
    "APEUSDT": "APE18876-USD",
    "ENJUSDT": "ENJ-USD",
    "ILVUSDT": "ILV-USD",
    "PIXELUSDT": "PIXEL-USD",
    "PORTALUSDT": "PORTAL-USD",
    "ACEUSDT": "ACE-USD",
    "XAIUSDT": "XAI-USD",
    "BEAMXUSDT": "BEAM-USD",
    "SUPERUSDT": "SUPER-USD",
    "YGGUSDT": "YGG-USD",
    "GMTUSDT": "GMT18069-USD",
    "BLURUSDT": "BLUR-USD",
    "MAGICUSDT": "MAGIC-USD",
    "BIGTIMEUSDT": "BIGTIME-USD",
    "MAVIAUSDT": "MAVIA-USD",
    "HMSTRUSDT": "HMSTR-USD",
    "CATIUSDT": "CATI-USD",
    "DOGSUSDT": "DOGS-USD",
    "NOTUSDT": "NOT-USD",

    # High-Volatility Meme Coins
    "PEPEUSDT": "PEPE24478-USD",
    "BONKUSDT": "BONK-USD",
    "WIFUSDT": "WIF-USD",
    "FLOKIUSDT": "FLOKI-USD",
    "POPCATUSDT": "POPCAT-USD",
    "BOMEUSDT": "BOME-USD",
    "MEMEUSDT": "MEME28301-USD",
    "TURBOUSDT": "TURBO-USD",
    "NEIROUSDT": "NEIRO-USD",
    "PNUTUSDT": "PNUT-USD",
    "ACTUSDT": "ACT-USD",
    "GOATUSDT": "GOAT-USD",
    "MOODENGUSDT": "MOODENG-USD",
    "BRETTUSDT": "BRETT-USD",
    "MEWUSDT": "MEW-USD",
    "MYROUSDT": "MYRO-USD",
    "PENGUUSDT": "PENGU-USD",
    "TRUMPUSDT": "TRUMP-USD",

    # Storage, Infrastructure & Payments
    "JASMYUSDT": "JASMY-USD",
    "STORJUSDT": "STORJ-USD",
    "ANKRUSDT": "ANKR-USD",
    "HOTUSDT": "HOT-USD",
    "BATUSDT": "BAT-USD",
    "ZRXUSDT": "ZRX-USD",
    "KNCUSDT": "KNC-USD",
    "AUDIOUSDT": "AUDIO-USD",
    "MASKUSDT": "MASK-USD",
    "SSVUSDT": "SSV-USD",
    "BICOUSDT": "BICO-USD",
    "ACHUSDT": "ACH-USD",
    "COTIUSDT": "COTI-USD",
    "CHRUSDT": "CHR-USD",
    "DUSKUSDT": "DUSK-USD",
    "HIFIUSDT": "HIFI-USD",
    "LEVERUSDT": "LEVER-USD",
    "HIGHUSDT": "HIGH-USD",
    "BAKEUSDT": "BAKE-USD",
    "PEOPLEUSDT": "PEOPLE-USD",
    "LUNA2USDT": "LUNA-USD",
    "LUNCUSDT": "LUNC-USD"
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
        "cooldowns": {}
    }
    if not STATE_FILE.exists():
        return default_state
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if data.get("date") != today_str:
            data["date"] = today_str
            data["daily_count"] = 0
        data.setdefault("cooldowns", {})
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
# MULTI-EXCHANGE 1-HOUR DATA ENGINE + LIVE TICK + 4H RESAMPLER
# ========================================================

def fetch_kucoin_1h(symbol, limit=260):
    try:
        base = symbol.replace("1000SATS", "SATS").replace("USDT", "")
        kc_sym = f"{base}-USDT"
        end_at = int(time.time())
        start_at = end_at - (limit * 3600)
        r = requests.get(
            "https://api.kucoin.com/api/v1/market/candles",
            params={"type": "1hour", "symbol": kc_sym, "startAt": start_at, "endAt": end_at},
            timeout=6
        )
        if r.status_code != 200:
            return None, None, None
        raw = r.json().get("data", [])
        if not raw or len(raw) < 160:
            return None, None, None
        raw = list(reversed(raw))
        df = pd.DataFrame(raw, columns=["time", "open", "close", "high", "low", "volume", "turnover"])
        df["time"] = pd.to_datetime(df["time"].astype(float), unit="s", utc=True)
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        live_price = float(df["close"].iloc[-1])
        df = df.set_index("time")[["open", "high", "low", "close", "volume"]].iloc[:-1]
        return df, live_price, "KuCoin Live"
    except Exception:
        return None, None, None


def fetch_okx_1h(symbol, limit=260):
    try:
        base = symbol.replace("1000SATS", "SATS").replace("USDT", "")
        okx_sym = f"{base}-USDT"
        r = requests.get(
            "https://www.okx.com/api/v5/market/candles",
            params={"instId": okx_sym, "bar": "1H", "limit": str(limit)},
            timeout=6
        )
        if r.status_code != 200:
            return None, None, None
        raw = r.json().get("data", [])
        if not raw or len(raw) < 160:
            return None, None, None
        raw = list(reversed(raw))
        df = pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "vol", "volCcy", "volCcyQuote", "confirm"])
        df["time"] = pd.to_datetime(df["ts"].astype(float), unit="ms", utc=True)
        df = df.rename(columns={"vol": "volume"})
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        live_price = float(df["close"].iloc[-1])
        df = df.set_index("time")[["open", "high", "low", "close", "volume"]].iloc[:-1]
        return df, live_price, "OKX Live"
    except Exception:
        return None, None, None


def fetch_binance_1h(symbol, limit=260):
    endpoints = [
        "https://fapi.binance.com/fapi/v1/klines",
        "https://api.binance.com/api/v3/klines"
    ]
    for url in endpoints:
        try:
            r = requests.get(
                url,
                params={"symbol": symbol, "interval": "1h", "limit": limit},
                timeout=5
            )
            if r.status_code != 200:
                continue
            raw = r.json()
            if not raw or len(raw) < 160:
                continue
            df = pd.DataFrame(raw, columns=[
                "open_time", "open", "high", "low", "close", "volume",
                "close_time", "qav", "trades", "tbbav", "tbqav", "ignore"
            ])
            df["time"] = pd.to_datetime(df["open_time"].astype(float), unit="ms", utc=True)
            for col in ["open", "high", "low", "close", "volume"]:
                df[col] = df[col].astype(float)
            live_price = float(df["close"].iloc[-1])
            df = df.set_index("time")[["open", "high", "low", "close", "volume"]].iloc[:-1]
            return df, live_price, "Binance Live"
        except Exception:
            continue
    return None, None, None


def fetch_yahoo_1h(yf_symbol, period="30d"):
    try:
        df = yf.download(
            yf_symbol,
            interval="1h",
            period=period,
            progress=False,
            auto_adjust=True,
            threads=False
        )
        if df is None or df.empty:
            return None, None, None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        df.columns = [str(c).lower() for c in df.columns]
        req = ["open", "high", "low", "close", "volume"]
        if not all(c in df.columns for c in req):
            return None, None, None
        df = df[req].dropna()
        if len(df) < 160:
            return None, None, None
        live_price = float(df["close"].iloc[-1])
        df = df.iloc[:-1]
        return df, live_price, "Yahoo Finance"
    except Exception:
        return None, None, None


def get_mtf_data(pair_name, yf_symbol):
    """Fetches 1H closed candles, live tick price, and builds 4H candles"""
    df_1h, live_price, src = fetch_kucoin_1h(pair_name)
    if df_1h is None:
        df_1h, live_price, src = fetch_okx_1h(pair_name)
    if df_1h is None:
        df_1h, live_price, src = fetch_binance_1h(pair_name)
    if df_1h is None:
        df_1h, live_price, src = fetch_yahoo_1h(yf_symbol)
    if df_1h is None or len(df_1h) < 160:
        return None, None, None, None

    df_4h = df_1h.resample("4h").agg({
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
        "volume": "sum"
    }).dropna()

    if len(df_4h) < 40:
        return None, None, None, None

    return df_1h.reset_index(drop=True), df_4h.reset_index(drop=True), live_price, src


# ========================================================
# INDICATORS: EMA 20/50 + SUPERTREND + MACD + ADX + RSI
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

    df["ema20"] = c.ewm(span=20, adjust=False).mean()
    df["ema50"] = c.ewm(span=50, adjust=False).mean()

    df["liq_high"] = df["high"].rolling(12).max().shift(1)
    df["liq_low"] = df["low"].rolling(12).min().shift(1)

    ema12 = c.ewm(span=12, adjust=False).mean()
    ema26 = c.ewm(span=26, adjust=False).mean()
    df["macd"] = ema12 - ema26
    df["macd_sig"] = df["macd"].ewm(span=9, adjust=False).mean()

    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi"] = 100 - (100 / (1 + rs))

    prev_c = c.shift(1)
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - prev_c).abs(),
        (df["low"] - prev_c).abs()
    ], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1/14, adjust=False).mean()

    df = compute_supertrend(df, period=10, multiplier=3.0)

    up = df["high"].diff()
    dn = -df["low"].diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    pdi = 100 * pdm.ewm(alpha=1/14, adjust=False).mean() / df["atr"].replace(0, np.nan)
    mdi = 100 * mdm.ewm(alpha=1/14, adjust=False).mean() / df["atr"].replace(0, np.nan)
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    df["adx"] = dx.ewm(alpha=1/14, adjust=False).mean()

    df["vol_ma"] = df["volume"].rolling(20).mean()
    df["vol_ratio"] = df["volume"] / df["vol_ma"].replace(0, np.nan)

    return df


# ========================================================
# 1. 1H SMC LIQUIDITY SWEEP / EMA PULLBACK DETECTOR
# ========================================================

def detect_swing_trigger(df):
    c1 = df.iloc[-1]
    c2 = df.iloc[-2]
    bull_sweep = False
    bear_sweep = False

    for idx in (-1, -2, -3):
        row = df.iloc[idx]
        if row["low"] < row["liq_low"] and row["close"] > row["liq_low"]:
            bull_sweep = True
        if row["high"] > row["liq_high"] and row["close"] < row["liq_high"]:
            bear_sweep = True

    bull_pullback = (c2["low"] <= c2["ema20"] * 1.003) and (c1["close"] > c1["ema20"]) and (c1["close"] > c2["high"])
    bear_pullback = (c2["high"] >= c2["ema20"] * 0.997) and (c1["close"] < c1["ema20"]) and (c1["close"] < c2["low"])

    bull_ok = (bull_sweep or bull_pullback) and (c1["close"] > c1["open"])
    bear_ok = (bear_sweep or bear_pullback) and (c1["close"] < c1["open"])

    setup_name = "Liquidity Sweep Reversal" if (bull_sweep or bear_sweep) else "4H Trend + 1H EMA Pullback"
    return bool(bull_ok), bool(bear_ok), setup_name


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
# MAIN ENGINE: 4H MACRO TREND + 1H PRECISION + LIVE SYNC
# ========================================================

def analyze_pair(pair_name, yf_symbol):
    df_1h, df_4h, live_price, src = get_mtf_data(pair_name, yf_symbol)
    if df_1h is None or df_4h is None or live_price is None:
        return None

    df_1h = add_indicators(df_1h)
    df_4h = add_indicators(df_4h)

    c1 = df_1h.iloc[-1]
    c4 = df_4h.iloc[-1]

    req = ["ema20", "ema50", "liq_high", "liq_low", "macd", "macd_sig", "supertrend_dir", "rsi", "atr", "adx", "vol_ratio"]
    if any(pd.isna(c1[k]) for k in req) or any(pd.isna(c4[k]) for k in ["ema50", "supertrend_dir", "adx"]):
        return None
    if c1["atr"] <= 0:
        return None

    # STEP 1: 4-HOUR MACRO TREND FILTER
    macro_bull = (c4["close"] > c4["ema50"]) and (c4["supertrend_dir"] == 1) and (c4["adx"] >= 16.0)
    macro_bear = (c4["close"] < c4["ema50"]) and (c4["supertrend_dir"] == -1) and (c4["adx"] >= 16.0)

    if not macro_bull and not macro_bear:
        return None

    # STEP 2: 1-HOUR ENTRY TRIGGER
    bull_trig, bear_trig, setup_name = detect_swing_trigger(df_1h)
    if not bull_trig and not bear_trig:
        return None

    # STEP 3: 1-HOUR MOMENTUM & TREND CONFIRMATION
    long_confirmed = (
        macro_bull and bull_trig
        and (c1["close"] > c1["ema50"])
        and (c1["supertrend_dir"] == 1)
        and (c1["macd"] > c1["macd_sig"])
        and (42 <= c1["rsi"] <= 68)
        and (c1["adx"] >= 16.0)
    )

    short_confirmed = (
        macro_bear and bear_trig
        and (c1["close"] < c1["ema50"])
        and (c1["supertrend_dir"] == -1)
        and (c1["macd"] < c1["macd_sig"])
        and (32 <= c1["rsi"] <= 58)
        and (c1["adx"] >= 16.0)
    )

    if not long_confirmed and not short_confirmed:
        return None

    is_long = long_confirmed
    candle_close = float(c1["close"])
    atr = float(c1["atr"])

    # STEP 4: LIVE PRICE SYNC & ANTI-CHASE GUARD (Entry kabhi miss na ho)
    if is_long:
        move_pct = ((live_price - candle_close) / candle_close) * 100
        if move_pct > MAX_SLIPPAGE_PCT:
            return None  # Price pehle hi bahut upar bhaag chuka hai, late entry skip
        entry = live_price
    else:
        move_pct = ((candle_close - live_price) / candle_close) * 100
        if move_pct > MAX_SLIPPAGE_PCT:
            return None  # Price pehle hi bahut neeche gir chuka hai, late entry skip
        entry = live_price

    # STEP 5: SMART STRUCTURAL SL (Live Entry ke hisaab se exact)
    recent_low = float(df_1h["low"].iloc[-4:].min())
    recent_high = float(df_1h["high"].iloc[-4:].max())

    if is_long:
        struct_risk = (entry - recent_low) + (0.35 * atr)
        risk_pts = min(max(struct_risk, 1.30 * atr), 2.20 * atr)
    else:
        struct_risk = (recent_high - entry) + (0.35 * atr)
        risk_pts = min(max(struct_risk, 1.30 * atr), 2.30 * atr)

    risk_pts = round(risk_pts, 8)

    # STEP 6: 1-2 DAY SWING TARGETS (Live Entry se calculate)
    t1_pts = round(1.80 * risk_pts, 8)
    t2_pts = round(3.20 * risk_pts, 8)
    t3_pts = round(5.00 * risk_pts, 8)

    if is_long:
        sl = entry - risk_pts
        t1 = entry + t1_pts
        t2 = entry + t2_pts
        t3 = entry + t3_pts
    else:
        sl = entry + risk_pts
        t1 = entry - t1_pts
        t2 = entry - t2_pts
        t3 = entry - t3_pts

    t1_pct = (t1_pts / entry) * 100
    t2_pct = (t2_pts / entry) * 100
    t3_pct = (t3_pts / entry) * 100
    sl_pct = (risk_pts / entry) * 100

    if sl_pct < 1.0 or sl_pct > 4.5:
        return None

    # STEP 7: PRO ACCURACY SCORE (8.5 to 10.0)
    score = 8.0
    if c4["adx"] >= 22.0:
        score += 0.5
    if c1["adx"] >= 20.0:
        score += 0.5
    if (is_long and 48 <= c1["rsi"] <= 62) or (not is_long and 38 <= c1["rsi"] <= 52):
        score += 0.5
    if c1["vol_ratio"] >= 1.15:
        score += 0.5
    score = round(min(score, 10.0), 1)

    if score < 8.5:
        return None

    return {
        "pair": pair_name,
        "is_long": is_long,
        "direction": "BUY / LONG" if is_long else "SELL / SHORT",
        "score": score,
        "adx_4h": round(float(c4["adx"]), 1),
        "adx_1h": round(float(c1["adx"]), 1),
        "rsi": round(float(c1["rsi"]), 1),
        "entry": format_price(entry),
        "t1": format_price(t1),
        "t2": format_price(t2),
        "t3": format_price(t3),
        "sl": format_price(sl),
        "t1_pts": format_price(t1_pts),
        "t2_pts": format_price(t2_pts),
        "t3_pts": format_price(t3_pts),
        "sl_pts": format_price(risk_pts),
        "t1_pct": round(t1_pct, 2),
        "t2_pct": round(t2_pct, 2),
        "t3_pct": round(t3_pct, 2),
        "sl_pct": round(sl_pct, 2),
        "vol_ratio": round(float(c1["vol_ratio"]), 2),
        "setup": setup_name,
        "source": src
    }


def _scan_worker(item):
    pair_name, yf_symbol = item
    try:
        return analyze_pair(pair_name, yf_symbol)
    except Exception:
        return None


def run_crypto_scan(state):
    if state["daily_count"] >= DAILY_SIGNAL_LIMIT:
        logging.info("Daily signal limit (%d) poora ho chuka hai.", DAILY_SIGNAL_LIMIT)
        return

    time_str = now_ist().strftime("%I:%M %p IST")
    todo = [
        (pair_name, yf_symbol)
        for pair_name, yf_symbol in CRYPTO_PAIRS.items()
        if not is_in_cooldown(state, pair_name)
    ]

    with ThreadPoolExecutor(max_workers=12) as pool:
        candidates = [sig for sig in pool.map(_scan_worker, todo) if sig]

    logging.info("Scanned %d coins | Found %d live-synced 4H+1H swing signals", len(todo), len(candidates))

    if not candidates:
        return

    candidates.sort(key=lambda x: (-x["score"], -x["vol_ratio"]))

    remaining = DAILY_SIGNAL_LIMIT - state["daily_count"]
    batch_limit = min(3, remaining)

    for sig in candidates[:batch_limit]:
        state["daily_count"] += 1
        state["cooldowns"][sig["pair"]] = time.time()

        emoji = "🟢" if sig["is_long"] else "🔴"
        msg = (
            f"{emoji} <b>COINPULSE 360 PRO SWING ({sig['score']}/10)</b>\n\n"
            f"🪙 Pair: <b>{sig['pair']}</b> (CoinDCX / CoinSwitch)\n"
            f"📊 Action: <b>{sig['direction']}</b>\n"
            f"⏳ Hold Window: <b>1 – 2 Days (4H + 1H Confirmed)</b>\n"
            f"📈 4H ADX: <b>{sig['adx_4h']}</b> | 1H ADX: <b>{sig['adx_1h']}</b> | RSI: <b>{sig['rsi']}</b>\n"
            f"⚙️ Leverage: <b>2x – 3x Isolated (Safe Swing)</b>\n"
            f"💰 Live Entry: <b>${sig['entry']}</b>\n\n"
            f"⚡ T1 (Same Day): <b>${sig['t1']}</b> (+${sig['t1_pts']} | +{sig['t1_pct']}%)\n"
            f"⚡ T2 (24H Swing): <b>${sig['t2']}</b> (+${sig['t2_pts']} | +{sig['t2_pct']}%)\n"
            f"⚡ T3 (1-2 Day Max): <b>${sig['t3']}</b> (+${sig['t3_pts']} | +{sig['t3_pct']}%)\n"
            f"🛡️ Smart SL: <b>${sig['sl']}</b> (-${sig['sl_pts']} | -{sig['sl_pct']}%)\n\n"
            f"📐 Setup: <b>{sig['setup']}</b>\n"
            f"✅ Confirm: <b>4H Trend + 1H EMA50 + Supertrend + MACD</b>\n"
            f"📡 Data: {sig['source']} | ⏰ {time_str}\n"
            f"💡 <i>T1 hit hote hi 40% profit book karein aur SL ko Entry par shift kar dein!</i>"
        )
        send_telegram(msg)


def main():
    state = load_state()
    run_crypto_scan(state)
    save_state(state)


if __name__ == "__main__":
    main()
