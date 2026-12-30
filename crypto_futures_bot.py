import os
import json
import time
import html
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import yfinance as yf
import requests

# ========================================================
# COINPULSE 360 PRO SMC SWING BOT (OPTION MTF CONFLUENCE MERGED)
# 1–2 Day Swing | 1H Entry + 4H/12H Bias | No Forced BTC Block
# EMA 8/9/10/15/20/21/50/200 + VWAP + ST + MACD + RSI + ADX
# Volume + Demand/Supply + Liquidity Sweep + BOS + FVG + OB
# ========================================================

BASE_DIR = Path(__file__).resolve().parent

TOKEN = (os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN") or "9221211203:AAFTZf2XXYeUOKQm8rKda-oghMwxUtTgtcA").strip()
CHAT_ID = (os.getenv("TELEGRAM_CHAT_ID") or os.getenv("CHAT_ID") or "8614440597").strip()

STATE_FILE = BASE_DIR / os.getenv("CRYPTO_STATE_FILE", "crypto_state.json")
IST = timezone(timedelta(hours=5, minutes=30))

# --- CONTROLS (env override ready) ---
ENABLE_BTC_FILTER = os.getenv("ENABLE_BTC_FILTER", "0").strip() in ("1", "true", "True", "yes")
COOLDOWN_HOURS = float(os.getenv("COOLDOWN_HOURS", "8.0"))
MAX_SIGNALS_PER_RUN = int(os.getenv("MAX_SIGNALS_PER_RUN", "3"))
MAX_DAILY_SIGNALS = int(os.getenv("MAX_DAILY_SIGNALS", "4"))
MIN_SCORE = float(os.getenv("MIN_SCORE", "8.8"))
MIN_VOL_SPIKE = float(os.getenv("MIN_VOL_SPIKE", "1.25"))
MIN_ADX = float(os.getenv("MIN_ADX", "20.0"))
SL_ATR_MULT = float(os.getenv("SL_ATR_MULT", "1.8"))
TP_R_MULTS = (1.5, 2.5, 3.5)

CRYPTO_PAIRS = {
    "BTCUSDT": "BTC-USD", "ETHUSDT": "ETH-USD", "SOLUSDT": "SOL-USD", "BNBUSDT": "BNB-USD",
    "XRPUSDT": "XRP-USD", "DOGEUSDT": "DOGE-USD", "ADAUSDT": "ADA-USD", "TRXUSDT": "TRX-USD",
    "AVAXUSDT": "AVAX-USD", "TONUSDT": "TON11419-USD", "SHIBUSDT": "SHIB-USD", "LINKUSDT": "LINK-USD",
    "DOTUSDT": "DOT-USD", "BCHUSDT": "BCH-USD", "LTCUSDT": "LTC-USD", "NEARUSDT": "NEAR-USD",
    "SUIUSDT": "SUI20947-USD", "APTUSDT": "APT21794-USD", "UNIUSDT": "UNI7083-USD", "ICPUSDT": "ICP-USD",
    "HBARUSDT": "HBAR-USD", "XLMUSDT": "XLM-USD", "ATOMUSDT": "ATOM-USD", "FILUSDT": "FIL-USD",
    "VETUSDT": "VET-USD", "ALGOUSDT": "ALGO-USD", "ETCUSDT": "ETC-USD", "EOSUSDT": "EOS-USD",
    "XTZUSDT": "XTZ-USD", "THETAUSDT": "THETA-USD", "FLOWUSDT": "FLOW-USD", "EGLDUSDT": "EGLD-USD",
    "KASUSDT": "KAS-USD", "SUSDT": "S-USD", "KAVAUSDT": "KAVA-USD",
    "ZILUSDT": "ZIL-USD", "IOTAUSDT": "IOTA-USD", "NEOUSDT": "NEO-USD", "QTUMUSDT": "QTUM-USD",
    "ONTUSDT": "ONT-USD", "ICXUSDT": "ICX-USD", "WAVESUSDT": "WAVES-USD", "MINAUSDT": "MINA-USD",
    "CFXUSDT": "CFX-USD", "ASTRUSDT": "ASTR-USD", "GLMRUSDT": "GLMR-USD", "CELOUSDT": "CELO-USD",
    "ONEUSDT": "ONE-USD", "ROSEUSDT": "ROSE-USD", "KSMUSDT": "KSM-USD", "ZECUSDT": "ZEC-USD",
    "DASHUSDT": "DASH-USD", "XMRUSDT": "XMR-USD", "ZENUSDT": "ZEN-USD", "ORDIUSDT": "ORDI-USD",
    "1000SATSUSDT": "SATS-USD", "STXUSDT": "STX4847-USD", "POLUSDT": "POL28321-USD", "ARBUSDT": "ARB11841-USD",
    "OPUSDT": "OP-USD", "STRKUSDT": "STRK22691-USD", "ZKUSDT": "ZK-USD", "ZROUSDT": "ZRO-USD",
    "IMXUSDT": "IMX10603-USD", "MANTAUSDT": "MANTA-USD", "METISUSDT": "METIS-USD", "SCRUSDT": "SCR-USD",
    "MOVEUSDT": "MOVE-USD", "LINEAUSDT": "LINEA-USD", "TAIKOUSDT": "TAIKO-USD",
    "LRCUSDT": "LRC-USD", "SKLUSDT": "SKL-USD", "CELRUSDT": "CELR-USD", "CTSIUSDT": "CTSI-USD",
    "ALTUSDT": "ALT-USD", "DYMUSDT": "DYM-USD",
    "BBUSDT": "BB-USD", "TIAUSDT": "TIA22861-USD", "SEIUSDT": "SEI-USD", "TAOUSDT": "TAO22974-USD",
    "RENDERUSDT": "RENDER-USD", "FETUSDT": "FET-USD", "GRTUSDT": "GRT6719-USD", "WLDUSDT": "WLD-USD",
    "ARKMUSDT": "ARKM-USD", "IOUSDT": "IO-USD", "AKTUSDT": "AKT-USD", "ARUSDT": "AR-USD",
    "LPTUSDT": "LPT-USD", "OCEANUSDT": "OCEAN-USD", "AGIXUSDT": "AGIX-USD", "NMRUSDT": "NMR-USD",
    "RLCUSDT": "RLC-USD", "PHBUSDT": "PHB-USD", "AIUSDT": "AI-USD",
    "GRASSUSDT": "GRASS-USD", "VIRTUALUSDT": "VIRTUAL-USD", "AIXBTUSDT": "AIXBT-USD", "COOKIEUSDT": "COOKIE-USD",
    "KAITOUSDT": "KAITO-USD", "AAVEUSDT": "AAVE-USD", "MKRUSDT": "MKR-USD", "LDOUSDT": "LDO-USD",
    "ENAUSDT": "ENA-USD", "PENDLEUSDT": "PENDLE-USD", "JUPUSDT": "JUP29210-USD", "JTOUSDT": "JTO-USD",
    "PYTHUSDT": "PYTH-USD", "EIGENUSDT": "EIGEN-USD", "ONDOUSDT": "ONDO-USD", "CRVUSDT": "CRV-USD",
    "DYDXUSDT": "DYDX-USD", "ENSUSDT": "ENS-USD", "COMPUSDT": "COMP-USD", "SNXUSDT": "SNX-USD",
    "RUNEUSDT": "RUNE-USD", "INJUSDT": "INJ-USD", "CAKEUSDT": "CAKE-USD", "SUSHIUSDT": "SUSHI-USD",
    "1INCHUSDT": "1INCH-USD", "BALUSDT": "BAL-USD", "YFIUSDT": "YFI-USD", "UMAUSDT": "UMA-USD",
    "API3USDT": "API3-USD", "BANDUSDT": "BAND-USD", "TRBUSDT": "TRB-USD", "ETHFIUSDT": "ETHFI-USD",
    "REZUSDT": "REZ-USD", "KMNOUSDT": "KMNO-USD", "DRIFTUSDT": "DRIFT-USD", "RAYUSDT": "RAY-USD",
    "ORCAUSDT": "ORCA-USD", "GMXUSDT": "GMX-USD", "GNSUSDT": "GNS-USD", "PERPUSDT": "PERP-USD",
    "LQTYUSDT": "LQTY-USD", "RSRUSDT": "RSR-USD", "OMUSDT": "OM-USD", "TRUUSDT": "TRU-USD",
    "POLYXUSDT": "POLYX-USD", "MORPHOUSDT": "MORPHO-USD", "USUALUSDT": "USUAL-USD", "COWUSDT": "COW-USD",
    "GALAUSDT": "GALA-USD", "SANDUSDT": "SAND-USD", "MANAUSDT": "MANA-USD", "AXSUSDT": "AXS-USD",
    "CHZUSDT": "CHZ-USD", "APEUSDT": "APE18876-USD", "ENJUSDT": "ENJ-USD", "ILVUSDT": "ILV-USD",
    "PIXELUSDT": "PIXEL-USD", "PORTALUSDT": "PORTAL-USD", "XAIUSDT": "XAI-USD",
    "BEAMXUSDT": "BEAM-USD", "SUPERUSDT": "SUPER-USD", "YGGUSDT": "YGG-USD", "GMTUSDT": "GMT18069-USD",
    "BLURUSDT": "BLUR-USD", "MAGICUSDT": "MAGIC-USD", "BIGTIMEUSDT": "BIGTIME-USD", "MAVIAUSDT": "MAVIA-USD",
    "HMSTRUSDT": "HMSTR-USD", "CATIUSDT": "CATI-USD", "DOGSUSDT": "DOGS-USD", "NOTUSDT": "NOT-USD",
    "PEPEUSDT": "PEPE24478-USD", "BONKUSDT": "BONK-USD", "WIFUSDT": "WIF-USD", "FLOKIUSDT": "FLOKI-USD",
    "POPCATUSDT": "POPCAT-USD", "BOMEUSDT": "BOME-USD", "MEMEUSDT": "MEME28301-USD", "TURBOUSDT": "TURBO-USD",
    "NEIROUSDT": "NEIRO-USD", "PNUTUSDT": "PNUT-USD", "ACTUSDT": "ACT-USD", "GOATUSDT": "GOAT-USD",
    "MOODENGUSDT": "MOODENG-USD", "BRETTUSDT": "BRETT-USD", "MEWUSDT": "MEW-USD", "MYROUSDT": "MYRO-USD",
    "PENGUUSDT": "PENGU-USD", "TRUMPUSDT": "TRUMP-USD", "JASMYUSDT": "JASMY-USD", "STORJUSDT": "STORJ-USD",
    "ANKRUSDT": "ANKR-USD", "HOTUSDT": "HOT-USD", "BATUSDT": "BAT-USD", "ZRXUSDT": "ZRX-USD",
    "KNCUSDT": "KNC-USD", "AUDIOUSDT": "AUDIO-USD", "MASKUSDT": "MASK-USD", "SSVUSDT": "SSV-USD",
    "BICOUSDT": "BICO-USD", "ACHUSDT": "ACH-USD", "COTIUSDT": "COTI-USD", "CHRUSDT": "CHR-USD",
    "DUSKUSDT": "DUSK-USD", "HIGHUSDT": "HIGH-USD",
    "BAKEUSDT": "BAKE-USD", "PEOPLEUSDT": "PEOPLE-USD", "LUNCUSDT": "LUNC-USD"
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def now_ist():
    return datetime.now(IST)


def load_state():
    today_str = now_ist().strftime("%Y-%m-%d")
    default_state = {"date": today_str, "daily_count": 0, "cooldowns": {}, "last_update_id": None}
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
    tmp_file = STATE_FILE.with_suffix(".json.tmp")
    tmp_file.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp_file, STATE_FILE)


def cooldown_key(pair, is_long):
    return f"{pair}:{'LONG' if is_long else 'SHORT'}"


def is_in_cooldown(state, pair, is_long=None):
    now_ts = time.time()
    cooldowns = state.get("cooldowns", {})
    cutoff = COOLDOWN_HOURS * 3600
    if is_long is not None:
        last_ts = cooldowns.get(cooldown_key(pair, is_long))
        if last_ts is not None and (now_ts - last_ts) < cutoff:
            return True
    legacy_ts = cooldowns.get(pair)
    return False if legacy_ts is None else (now_ts - legacy_ts) < cutoff


def send_telegram(message):
    print(message)
    if not TOKEN or not CHAT_ID:
        logging.warning("Telegram TOKEN or CHAT_ID missing; skipping send.")
        return
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TOKEN}/sendMessage",
            json={"chat_id": CHAT_ID, "text": message, "parse_mode": "HTML"},
            timeout=15,
        )
        r.raise_for_status()
    except Exception as e:
        logging.error("Telegram error: %s", e)


def fetch_kucoin_1h(symbol, limit=240):
    try:
        base = symbol.replace("1000SATS", "SATS").replace("USDT", "")
        end_at = int(time.time())
        start_at = end_at - (limit * 3600)
        r = requests.get(
            "https://api.kucoin.com/api/v1/market/candles",
            params={"type": "1hour", "symbol": f"{base}-USDT", "startAt": start_at, "endAt": end_at},
            timeout=6,
        )
        raw = r.json().get("data", []) if r.status_code == 200 else []
        if len(raw) < 90:
            return None, None
        raw = list(reversed(raw))
        df = pd.DataFrame(raw, columns=["time", "open", "close", "high", "low", "volume", "turnover"])
        for c in ["open", "high", "low", "close", "volume"]:
            df[c] = df[c].astype(float)
        return df[["open", "high", "low", "close", "volume"]].iloc[:-1].reset_index(drop=True), "KuCoin 1H"
    except Exception:
        return None, None


def fetch_okx_1h(symbol, limit=240):
    try:
        base = symbol.replace("1000SATS", "SATS").replace("USDT", "")
        r = requests.get(
            "https://www.okx.com/api/v5/market/candles",
            params={"instId": f"{base}-USDT", "bar": "1H", "limit": str(limit)},
            timeout=6,
        )
        raw = r.json().get("data", []) if r.status_code == 200 else []
        if len(raw) < 90:
            return None, None
        raw = list(reversed(raw))
        df = pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "vol", "volCcy", "volCcyQuote", "confirm"])
        df = df.rename(columns={"vol": "volume"})
        for c in ["open", "high", "low", "close", "volume"]:
            df[c] = df[c].astype(float)
        return df[["open", "high", "low", "close", "volume"]].iloc[:-1].reset_index(drop=True), "OKX 1H"
    except Exception:
        return None, None


def fetch_binance_1h(symbol, limit=240):
    for url in ["https://fapi.binance.com/fapi/v1/klines", "https://api.binance.com/api/v3/klines"]:
        try:
            r = requests.get(url, params={"symbol": symbol, "interval": "1h", "limit": limit}, timeout=5)
            raw = r.json() if r.status_code == 200 else []
            if len(raw) < 90:
                continue
            df = pd.DataFrame(raw, columns=[
                "open_time", "open", "high", "low", "close", "volume",
                "close_time", "qav", "trades", "tbbav", "tbqav", "ignore"
            ])
            for c in ["open", "high", "low", "close", "volume"]:
                df[c] = df[c].astype(float)
            return df[["open", "high", "low", "close", "volume"]].iloc[:-1].reset_index(drop=True), "Binance 1H"
        except Exception:
            continue
    return None, None


def fetch_yahoo_1h(yf_symbol, period="14d"):
    try:
        df = yf.download(yf_symbol, interval="1h", period=period, progress=False, auto_adjust=True, threads=False)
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
        return (df.reset_index(drop=True), "Yahoo 1H") if len(df) >= 90 else (None, None)
    except Exception:
        return None, None


def get_1h_data(pair_name, yf_symbol):
    for fn, args in [
        (fetch_kucoin_1h, (pair_name,)),
        (fetch_okx_1h, (pair_name,)),
        (fetch_binance_1h, (pair_name,)),
        (fetch_yahoo_1h, (yf_symbol,)),
    ]:
        df, src = fn(*args)
        if df is not None:
            return df, src
    return None, None


def get_btc_1h_regime():
    df, src = get_1h_data("BTCUSDT", "BTC-USD")
    if df is None:
        return "MIXED", "Unavailable"
    c = df["close"]
    ema21 = c.ewm(span=21, adjust=False).mean().iloc[-1]
    ema50 = c.ewm(span=50, adjust=False).mean().iloc[-1]
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    sig = macd.ewm(span=9, adjust=False).mean()
    last_c = c.iloc[-1]
    if last_c > ema50 and ema21 > ema50 and macd.iloc[-1] > sig.iloc[-1]:
        return "BULLISH", src
    if last_c < ema50 and ema21 < ema50 and macd.iloc[-1] < sig.iloc[-1]:
        return "BEARISH", src
    return "MIXED", src


def compute_supertrend(df, multiplier=3.0):
    hl2 = (df["high"] + df["low"]) / 2.0
    atr = df["atr"]
    ub, lb = hl2 + multiplier * atr, hl2 - multiplier * atr
    up_f, dn_f = ub.copy(), lb.copy()
    st_dir = pd.Series(1, index=df.index)
    for i in range(1, len(df)):
        up_f.iloc[i] = ub.iloc[i] if (ub.iloc[i] < up_f.iloc[i - 1] or df["close"].iloc[i - 1] > up_f.iloc[i - 1]) else up_f.iloc[i - 1]
        dn_f.iloc[i] = lb.iloc[i] if (lb.iloc[i] > dn_f.iloc[i - 1] or df["close"].iloc[i - 1] < dn_f.iloc[i - 1]) else dn_f.iloc[i - 1]
        st_dir.iloc[i] = (-1 if df["close"].iloc[i] < dn_f.iloc[i] else 1) if st_dir.iloc[i - 1] == 1 else (1 if df["close"].iloc[i] > up_f.iloc[i] else -1)
    df["supertrend_dir"] = st_dir
    return df


def add_indicators(df):
    c = df["close"]
    for span in (8, 9, 10, 15, 20, 21, 50, 200):
        df[f"ema{span}"] = c.ewm(span=span, adjust=False).mean()

    df["sr_high_20"] = df["high"].rolling(20).max().shift(1)
    df["sr_low_20"] = df["low"].rolling(20).min().shift(1)
    df["liq_high_10"] = df["high"].rolling(10).max().shift(1)
    df["liq_low_10"] = df["low"].rolling(10).min().shift(1)

    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    df["macd"] = macd
    df["macd_sig"] = macd.ewm(span=9, adjust=False).mean()

    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    df["rsi"] = 100 - (100 / (1 + gain / loss.replace(0, np.nan)))

    prev_c = c.shift(1)
    tr = pd.concat([(df["high"] - df["low"]), (df["high"] - prev_c).abs(), (df["low"] - prev_c).abs()], axis=1).max(axis=1)
    df["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    df = compute_supertrend(df, multiplier=3.0)

    up, dn = df["high"].diff(), -df["low"].diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=df.index)
    mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=df.index)
    pdi = 100 * pdm.ewm(alpha=1 / 14, adjust=False).mean() / df["atr"].replace(0, np.nan)
    mdi = 100 * mdm.ewm(alpha=1 / 14, adjust=False).mean() / df["atr"].replace(0, np.nan)
    df["adx"] = (100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)).ewm(alpha=1 / 14, adjust=False).mean()

    tp = (df["high"] + df["low"] + c) / 3.0
    vol_sum = df["volume"].rolling(24).sum().replace(0, np.nan)
    df["vwap_24"] = (tp * df["volume"]).rolling(24).sum() / vol_sum
    df["vol_ma"] = df["volume"].rolling(20).mean()
    df["vol_ratio"] = df["volume"] / df["vol_ma"].replace(0, np.nan)
    return df


def detect_candlesticks(df):
    bull, bear = [], []
    if len(df) < 5:
        return bull, bear
    c1, c2, c3 = df.iloc[-1], df.iloc[-2], df.iloc[-3]
    body = lambda x: abs(x["close"] - x["open"])
    rng = lambda x: max(x["high"] - x["low"], 1e-12)
    uwick = lambda x: x["high"] - max(x["open"], x["close"])
    lwick = lambda x: min(x["open"], x["close"]) - x["low"]
    is_bull = lambda x: x["close"] > x["open"]
    is_bear = lambda x: x["close"] < x["open"]

    b1, r1, uw1, lw1 = body(c1), rng(c1), uwick(c1), lwick(c1)
    if lw1 >= 2.0 * max(b1, r1 * 0.05) and uw1 <= r1 * 0.20:
        bull.append("Hammer")
    if uw1 >= 2.0 * max(b1, r1 * 0.05) and lw1 <= r1 * 0.20:
        bear.append("Shooting Star")
    if b1 >= r1 * 0.78:
        (bull if is_bull(c1) else bear).append("Marubozu")
    if is_bear(c2) and is_bull(c1) and c1["open"] <= c2["close"] and c1["close"] >= c2["open"]:
        bull.append("Engulfing")
    if is_bull(c2) and is_bear(c1) and c1["open"] >= c2["close"] and c1["close"] <= c2["open"]:
        bear.append("Engulfing")
    if is_bear(c3) and is_bull(c1) and c1["close"] > (c3["open"] + c3["close"]) / 2:
        bull.append("Morning Star")
    if is_bull(c3) and is_bear(c1) and c1["close"] < (c3["open"] + c3["close"]) / 2:
        bear.append("Evening Star")
    return bull, bear


def detect_smc_setup(df):
    c1, c2 = df.iloc[-1], df.iloc[-2]
    bull_sweep = ((c1["low"] < c1["liq_low_10"] and c1["close"] > c1["liq_low_10"]) or (c2["low"] < c2["liq_low_10"] and c2["close"] > c2["liq_low_10"])) and c1["close"] > c1["open"]
    bear_sweep = ((c1["high"] > c1["liq_high_10"] and c1["close"] < c1["liq_high_10"]) or (c2["high"] > c2["liq_high_10"] and c2["close"] < c2["liq_high_10"])) and c1["close"] < c1["open"]

    bull_bos = c1["close"] > df["high"].rolling(12).max().shift(1).iloc[-1] and c2["close"] <= df["high"].rolling(12).max().shift(1).iloc[-2]
    bear_bos = c1["close"] < df["low"].rolling(12).min().shift(1).iloc[-1] and c2["close"] >= df["low"].rolling(12).min().shift(1).iloc[-2]

    bull_fvg = c1["low"] > df["high"].iloc[-3] and c1["close"] > c1["open"]
    bear_fvg = c1["high"] < df["low"].iloc[-3] and c1["close"] < c1["open"]

    avg_rng = (df["high"] - df["low"]).iloc[-15:-1].mean()
    bull_ob = c2["close"] < c2["open"] and c1["close"] > c1["open"] and (c1["close"] - c1["open"]) > 1.2 * avg_rng
    bear_ob = c2["close"] > c2["open"] and c1["close"] < c1["open"] and (c1["open"] - c1["close"]) > 1.2 * avg_rng
    return bull_sweep, bear_sweep, bull_bos, bear_bos, bull_fvg, bear_fvg, bull_ob, bear_ob


def mtf_bias_summary(df_1h):
    c = df_1h["close"]
    b_1h = 1 if (c.iloc[-1] > c.ewm(span=21, adjust=False).mean().iloc[-1] and c.iloc[-1] > c.ewm(span=50, adjust=False).mean().iloc[-1]) else -1
    c_4h = c.iloc[::4]
    b_4h = 1 if (len(c_4h) >= 20 and c_4h.iloc[-1] > c_4h.ewm(span=14, adjust=False).mean().iloc[-1]) else -1
    c_12h = c.iloc[::12]
    b_12h = 1 if (len(c_12h) >= 12 and c_12h.iloc[-1] > c_12h.ewm(span=8, adjust=False).mean().iloc[-1]) else -1
    return b_1h, b_4h, b_12h


def format_price(price):
    if price >= 1000:
        return f"{price:,.2f}"
    if price >= 1:
        return f"{price:.4f}"
    if price >= 0.01:
        return f"{price:.6f}"
    return f"{price:.8f}"


def analyze_pair(pair_name, yf_symbol, btc_regime):
    df, src = get_1h_data(pair_name, yf_symbol)
    if df is None:
        return None
    df = add_indicators(df)
    c = df.iloc[-1]
    req_ema = ["ema8", "ema9", "ema10", "ema15", "ema20", "ema21", "ema50", "ema200"]
    if any(pd.isna(c[k]) for k in req_ema + ["macd", "macd_sig", "rsi", "atr", "adx", "vol_ratio"]) or c["atr"] <= 0:
        return None

    bull_sweep, bear_sweep, bull_bos, bear_bos, bull_fvg, bear_fvg, bull_ob, bear_ob = detect_smc_setup(df)
    bull_cd, bear_cd = detect_candlesticks(df)
    b_1h, b_4h, b_12h = mtf_bias_summary(df)

    vol_ok = c["vol_ratio"] >= MIN_VOL_SPIKE
    adx_ok = c["adx"] >= MIN_ADX
    ema_ribbon_long = c["ema8"] > c["ema9"] > c["ema15"] > c["ema20"] > c["ema21"] > c["ema50"]
    ema_ribbon_short = c["ema8"] < c["ema9"] < c["ema15"] < c["ema20"] < c["ema21"] < c["ema50"]

    near_demand = abs(c["close"] - c["sr_low_20"]) <= 1.4 * c["atr"] or c["low"] <= c["sr_low_20"] * 1.01
    near_supply = abs(c["sr_high_20"] - c["close"]) <= 1.4 * c["atr"] or c["high"] >= c["sr_high_20"] * 0.99

    btc_long_ok = (not ENABLE_BTC_FILTER) or (btc_regime == "BULLISH")
    btc_short_ok = (not ENABLE_BTC_FILTER) or (btc_regime == "BEARISH")

    long_ok = (
        btc_long_ok
        and (bull_sweep or bull_bos)
        and ema_ribbon_long
        and c["close"] > c["ema50"]
        and c["supertrend_dir"] == 1
        and c["macd"] > c["macd_sig"]
        and 45 <= c["rsi"] <= 72
        and adx_ok and vol_ok and near_demand
    )
    short_ok = (
        btc_short_ok
        and (bear_sweep or bear_bos)
        and ema_ribbon_short
        and c["close"] < c["ema50"]
        and c["supertrend_dir"] == -1
        and c["macd"] < c["macd_sig"]
        and 28 <= c["rsi"] <= 55
        and adx_ok and vol_ok and near_supply
    )
    if not long_ok and not short_ok:
        return None

    is_long = long_ok
    entry = float(c["close"])
    atr = float(c["atr"])
    risk_pts = round(SL_ATR_MULT * atr, 8)
    t1_pts = round(TP_R_MULTS[0] * risk_pts, 8)
    t2_pts = round(TP_R_MULTS[1] * risk_pts, 8)
    t3_pts = round(TP_R_MULTS[2] * risk_pts, 8)

    sl = entry - risk_pts if is_long else entry + risk_pts
    t1 = entry + t1_pts if is_long else entry - t1_pts
    t2 = entry + t2_pts if is_long else entry - t2_pts
    t3 = entry + t3_pts if is_long else entry - t3_pts

    score = 7.2
    if (is_long and bull_sweep) or (not is_long and bear_sweep):
        score += 0.6
    if (is_long and bull_bos) or (not is_long and bear_bos):
        score += 0.4
    if (is_long and bull_fvg) or (not is_long and bear_fvg):
        score += 0.3
    if (is_long and bull_ob) or (not is_long and bear_ob):
        score += 0.2
    if (is_long and bull_cd) or (not is_long and bear_cd):
        score += 0.3
    if (is_long and c["close"] > c["ema200"]) or (not is_long and c["close"] < c["ema200"]):
        score += 0.3
    if pd.notna(c["vwap_24"]) and ((is_long and c["close"] >= c["vwap_24"]) or (not is_long and c["close"] <= c["vwap_24"])):
        score += 0.2
    mtf_hits = sum(1 for x in (b_1h, b_4h, b_12h) if x == (1 if is_long else -1))
    score += mtf_hits * 0.2
    if c["adx"] >= 25.0:
        score += 0.2
    if c["vol_ratio"] >= 1.6:
        score += 0.2
    score = round(min(score, 10.0), 1)
    if score < MIN_SCORE:
        return None

    tags = []
    if (is_long and bull_sweep) or (not is_long and bear_sweep):
        tags.append("Sweep")
    if (is_long and bull_bos) or (not is_long and bear_bos):
        tags.append("BOS")
    if (is_long and bull_fvg) or (not is_long and bear_fvg):
        tags.append("FVG")
    if (is_long and bull_ob) or (not is_long and bear_ob):
        tags.append("OB")
    cd_list = bull_cd if is_long else bear_cd
    if cd_list:
        tags.append(cd_list[0])
    tags.append("Demand" if is_long else "Supply")

    return {
        "pair": pair_name,
        "is_long": is_long,
        "direction": "BUY / LONG SWING" if is_long else "SELL / SHORT SWING",
        "score": score,
        "mtf": f"{mtf_hits}/3",
        "adx": round(float(c["adx"]), 1),
        "rsi": round(float(c["rsi"]), 1),
        "vol_ratio": round(float(c["vol_ratio"]), 2),
        "setup": " + ".join(tags),
        "entry": format_price(entry),
        "t1": format_price(t1),
        "t2": format_price(t2),
        "t3": format_price(t3),
        "sl": format_price(sl),
        "sup": format_price(float(c["sr_low_20"])),
        "res": format_price(float(c["sr_high_20"])),
        "sl_pct": round((risk_pts / entry) * 100, 2),
        "t1_pct": round((t1_pts / entry) * 100, 2),
        "t2_pct": round((t2_pts / entry) * 100, 2),
        "t3_pct": round((t3_pts / entry) * 100, 2),
        "source": src,
    }


def run_crypto_scan(state):
    remaining = MAX_DAILY_SIGNALS - state.get("daily_count", 0)
    if remaining <= 0:
        logging.info("Daily quality cap (%d) reached.", MAX_DAILY_SIGNALS)
        return

    btc_regime, btc_src = get_btc_1h_regime() if ENABLE_BTC_FILTER else ("OFF", "Disabled")
    logging.info("BTC 1H Filter: %s (%s) | MIN_SCORE: %.1f | Scanning %d pairs...", btc_regime, btc_src, MIN_SCORE, len(CRYPTO_PAIRS))
    if ENABLE_BTC_FILTER and btc_regime == "MIXED":
        return

    todo = [(p, y) for p, y in CRYPTO_PAIRS.items()]
    with ThreadPoolExecutor(max_workers=10) as pool:
        futures = [pool.submit(analyze_pair, p, y, btc_regime) for p, y in todo]
        candidates = [f.result() for f in futures if f.result()]

    candidates = [sig for sig in candidates if not is_in_cooldown(state, sig["pair"], sig["is_long"])]
    candidates.sort(key=lambda x: (-x["score"], -x["vol_ratio"]))
    selected = candidates[:min(MAX_SIGNALS_PER_RUN, remaining)]
    time_str = now_ist().strftime("%I:%M %p IST")

    for sig in selected:
        state["daily_count"] += 1
        state["cooldowns"][cooldown_key(sig["pair"], sig["is_long"])] = time.time()
        emoji = "🟢" if sig["is_long"] else "🔴"
        msg = (
            f"{emoji} <b>COINPULSE 360 PRO A-Z ({sig['score']}/10)</b>\n\n"
            f"🪙 Pair: <b>{html.escape(sig['pair'])}</b> | BTC Filter: <b>{btc_regime}</b>\n"
            f"📊 Action: <b>{html.escape(sig['direction'])}</b> (Hold: 1–2 Days)\n"
            f"🧭 MTF: <b>{sig['mtf']}</b> | ADX: <b>{sig['adx']}</b> | RSI: <b>{sig['rsi']}</b> | Vol: <b>{sig['vol_ratio']}x</b>\n"
            f"⚙️ Leverage: <b>2x - 3x Isolated</b>\n"
            f"💰 Entry: <b>${sig['entry']}</b>\n\n"
            f"⚡ T1 (1.5R): <b>${sig['t1']}</b> (+{sig['t1_pct']}%)\n"
            f"⚡ T2 (2.5R): <b>${sig['t2']}</b> (+{sig['t2_pct']}%)\n"
            f"⚡ T3 (3.5R): <b>${sig['t3']}</b> (+{sig['t3_pct']}%)\n"
            f"🛡️ SL (1.8x ATR): <b>${sig['sl']}</b> (-{sig['sl_pct']}%)\n\n"
            f"📏 Demand/Supply: Sup <b>${sig['sup']}</b> | Res <b>${sig['res']}</b>\n"
            f"📐 Setup: <b>{html.escape(sig['setup'])}</b> + VWAP + ST + MACD + EMA Ribbon\n"
            f"📡 Data: {html.escape(sig['source'])} | ⏰ {time_str}\n"
            f"💡 <i>T1 par 50% book + SL Entry (breakeven) par shift!</i>"
        )
        send_telegram(msg)


def main():
    state = load_state()
    run_crypto_scan(state)
    save_state(state)


if __name__ == "__main__":
    main()
