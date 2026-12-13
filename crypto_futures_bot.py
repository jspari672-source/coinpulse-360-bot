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
# COINPULSE 360 PRO SMC BOT
# Strategy: SMC Liquidity Sweep + EMA 50 + Supertrend + MACD + ADX & RSI
# Risk Management: Fixed-Point Strict SL & 3-Tier Profit Booking (T1, T2, T3)
# ========================================================

BASE_DIR = Path(__file__).resolve().parent

TOKEN = os.getenv("TELEGRAM_TOKEN", "9221211203:AAFTZf2XXYeUOKQm8rKda-oghMwxUtTgtcA").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "8614440597").strip()

STATE_FILE = BASE_DIR / "crypto_state.json"
IST = timezone(timedelta(hours=5, minutes=30))

COOLDOWN_HOURS = 1  # Ek coin par 1 ghante baad dobara signal aa sakta hai
DAILY_SIGNAL_LIMIT = 15  # Roz maximum 15 confirmed signals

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

def fetch_kucoin_klines(symbol, limit=150):
    try:
        base = symbol.replace("1000SATS", "SATS").replace("USDT", "")
        kc_sym = f"{base}-USDT"
        end_at = int(time.time())
        start_at = end_at - (limit * 5 * 60)
        r = requests.get(
            "https://api.kucoin.com/api/v1/market/candles",
            params={"type": "5min", "symbol": kc_sym, "startAt": start_at, "endAt": end_at},
            timeout=6
        )
        if r.status_code != 200:
            return None, None
        raw = r.json().get("data", [])
        if not raw or len(raw) < 60:
            return None, None
        raw = list(reversed(raw))
        df = pd.DataFrame(raw, columns=["time", "open", "close", "high", "low", "volume", "turnover"])
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        df = df[["open", "high", "low", "close", "volume"]].iloc[:-1]
        return df.reset_index(drop=True), "KuCoin Live"
    except Exception:
        return None, None


def fetch_okx_klines(symbol, limit=150):
    try:
        base = symbol.replace("1000SATS", "SATS").replace("USDT", "")
        okx_sym = f"{base}-USDT"
        r = requests.get(
            "https://www.okx.com/api/v5/market/candles",
            params={"instId": okx_sym, "bar": "5m", "limit": str(limit)},
            timeout=6
        )
        if r.status_code != 200:
            return None, None
        raw = r.json().get("data", [])
        if not raw or len(raw) < 60:
            return None, None
        raw = list(reversed(raw))
        df = pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "vol", "volCcy", "volCcyQuote", "confirm"])
        df = df.rename(columns={"vol": "volume"})
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        df = df[["open", "high", "low", "close", "volume"]].iloc[:-1]
        return df.reset_index(drop=True), "OKX Live"
    except Exception:
        return None, None


def fetch_binance_klines(symbol, interval="5m", limit=150):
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


def fetch_yahoo_klines(yf_symbol, interval="5m", period="2d"):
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


def get_market_data(pair_name, yf_symbol, interval="5m"):
    # 1. KuCoin
    df, src = fetch_kucoin_klines(pair_name, limit=150)
    if df is not None:
        return df, src
    # 2. OKX
    df, src = fetch_okx_klines(pair_name, limit=150)
    if df is not None:
        return df, src
    # 3. Binance
    df, src = fetch_binance_klines(pair_name, interval=interval, limit=150)
    if df is not None:
        return df, src
    # 4. Yahoo
    return fetch_yahoo_klines(yf_symbol, interval=interval, period="2d")


# ========================================================
# INDICATORS: EMA 50 + SUPERTREND + MACD + ADX + RSI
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

    # EMA 50 Trend Filter
    df["ema50"] = c.ewm(span=50, adjust=False).mean()

    # Liquidity Pool Levels (10-candle High & Low)
    df["liq_high"] = df["high"].rolling(10).max().shift(1)
    df["liq_low"] = df["low"].rolling(10).min().shift(1)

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

    # Supertrend (10, 3)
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


# ========================================================
# 1. SMC LIQUIDITY SWEEP DETECTOR
# ========================================================

def detect_liquidity_sweep(df):
    """Stop-Loss Hunting / Fake-Out Reversal on last 1-4 candles"""
    c1 = df.iloc[-1]
    bull_sweep = False
    bear_sweep = False

    for idx in (-1, -2, -3, -4):
        row = df.iloc[idx]
        sup = row["liq_low"]
        res = row["liq_high"]
        if row["low"] < sup and row["close"] > sup:
            bull_sweep = True
        if row["high"] > res and row["close"] < res:
            bear_sweep = True

    bull_sweep = bull_sweep and (c1["close"] > c1["open"])
    bear_sweep = bear_sweep and (c1["close"] < c1["open"])
    return bool(bull_sweep), bool(bear_sweep)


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
# MAIN ENGINE: SMC SWEEP + EMA 50 + SUPERTREND + MACD + ADX/RSI
# ========================================================

def analyze_pair(pair_name, yf_symbol):
    df_15m, src = get_market_data(pair_name, yf_symbol, interval="5m")
    if df_15m is None:
        return None

    df_15m = add_indicators(df_15m)
    c15 = df_15m.iloc[-1]

    req = ["ema50", "liq_high", "liq_low", "macd", "macd_sig", "supertrend_dir", "rsi", "atr", "adx", "vol_ratio"]
    if any(pd.isna(c15[k]) for k in req) or c15["atr"] <= 0:
        return None

    # 1. SMC Liquidity Sweep
    bull_sweep, bear_sweep = detect_liquidity_sweep(df_15m)
    if not bull_sweep and not bear_sweep:
        return None

    # 2. EMA 50 Trend Filter
    ema50_long = c15["close"] > c15["ema50"]
    ema50_short = c15["close"] < c15["ema50"]

    # 3. Supertrend Indicator
    st_long = c15["supertrend_dir"] == 1
    st_short = c15["supertrend_dir"] == -1

    # 4. MACD Momentum Confirmation
    macd_long = c15["macd"] > c15["macd_sig"]
    macd_short = c15["macd"] < c15["macd_sig"]

    # 5. ADX & RSI Filter
    adx_ok = c15["adx"] >= 14.0
    rsi_long = 40 <= c15["rsi"] <= 72
    rsi_short = 28 <= c15["rsi"] <= 60

    if not adx_ok:
        return None

    long_confirmed = bull_sweep and (ema50_long or st_long) and macd_long and rsi_long
    short_confirmed = bear_sweep and (ema50_short or st_short) and macd_short and rsi_short

    if not long_confirmed and not short_confirmed:
        return None

    is_long = long_confirmed
    entry = float(c15["close"])
    atr = float(c15["atr"])

    # 6. Fixed-Point Strict SL & 3-Tier Profit Booking (T1, T2, T3)
    risk_pts = round(1.0 * atr, 8)
    t1_pts = round(1.35 * risk_pts, 8)
    t2_pts = round(2.35 * risk_pts, 8)
    t3_pts = round(3.50 * risk_pts, 8)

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

    # 7. Accuracy Score Engine (Base 7.5 + Confirmations)
    score = 7.5
    score += 0.5  # Supertrend / EMA 50 aligned
    score += 0.5  # MACD momentum confirmed
    if c15["adx"] >= 18.0:
        score += 0.5
    if (is_long and 48 <= c15["rsi"] <= 64) or (not is_long and 36 <= c15["rsi"] <= 52):
        score += 0.5
    if c15["vol_ratio"] >= 1.2:
        score += 0.5
    score = round(min(score, 10.0), 1)

    if score < 8.0:
        return None

    return {
        "pair": pair_name,
        "is_long": is_long,
        "direction": "BUY / LONG" if is_long else "SELL / SHORT",
        "score": score,
        "adx": round(float(c15["adx"]), 1),
        "rsi": round(float(c15["rsi"]), 1),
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
        "vol_ratio": round(float(c15["vol_ratio"]), 2),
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

    logging.info("Scanned %d coins | Found %d confirmed signals", len(todo), len(candidates))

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
            f"{emoji} <b>COINPULSE 360 PRO SMC ({sig['score']}/10)</b>\n\n"
            f"🪙 Pair: <b>{sig['pair']}</b> (CoinDCX / CoinSwitch)\n"
            f"📊 Action: <b>{sig['direction']}</b>\n"
            f"📈 ADX: <b>{sig['adx']}</b> | RSI: <b>{sig['rsi']}</b>\n"
            f"⚙️ Leverage: <b>3x - 5x Isolated</b>\n"
            f"💰 Entry: <b>${sig['entry']}</b>\n\n"
            f"⚡ T1: <b>${sig['t1']}</b> (+${sig['t1_pts']} | +{sig['t1_pct']}%)\n"
            f"⚡ T2: <b>${sig['t2']}</b> (+${sig['t2_pts']} | +{sig['t2_pct']}%)\n"
            f"⚡ T3: <b>${sig['t3']}</b> (+${sig['t3_pts']} | +{sig['t3_pct']}%)\n"
            f"🛡️ Strict SL: <b>${sig['sl']}</b> (-${sig['sl_pts']} | -{sig['sl_pct']}%)\n\n"
            f"📐 Setup: <b>Liquidity Sweep</b>\n"
            f"✅ Confirm: <b>MACD + Supertrend + EMA 50</b>\n"
            f"📡 Data: {sig['source']} | ⏰ {time_str}\n"
            f"💡 <i>T1 hit par 50% book + SL Entry par trail karein!</i>"
        )
        send_telegram(msg)


def main():
    state = load_state()
    run_crypto_scan(state)
    save_state(state)


if __name__ == "__main__":
    main()
