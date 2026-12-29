import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "crypto_swing_state.json"
IST = timezone(timedelta(hours=5, minutes=30))

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "9221211203:AAFTZf2XXYeUOKQm8rKda-oghMwxUtTgtcA").strip()
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "8614440597").strip()

MIN_CONFIDENCE_SCORE = 95.0      # Strict 0-100 internal quality gate (not win-rate guarantee)
TARGET_DAILY_SIGNALS = 4         # Max trade alerts/day
WATCH_ONLY_LIMIT = 4             # Max watch-only candidates/day on quiet days
COOLDOWN_HOURS = 18
WATCH_COOLDOWN_HOURS = 12
MIN_VOL_RATIO = 2.0
MIN_CONTEXT_VOL_RATIO = 1.35
SWEEP_LOOKBACK = 12
MAX_SLIPPAGE_PCT = 0.35
MAX_SL_PCT = 4.0

SWING_PAIRS = [
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT",
    "ADAUSDT", "AVAXUSDT", "LINKUSDT", "DOTUSDT", "LTCUSDT",
    "NEARUSDT", "APTUSDT", "AAVEUSDT", "UNIUSDT", "TONUSDT",
    "SUIUSDT", "ARBUSDT", "OPUSDT", "INJUSDT", "FETUSDT",
]

SYMBOL_OVERRIDES = {"1000SATSUSDT": "SATS"}

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


def now_ist() -> datetime:
    return datetime.now(IST)


def to_base_asset(pair: str) -> str:
    if pair in SYMBOL_OVERRIDES:
        return SYMBOL_OVERRIDES[pair]
    return pair[:-4] if pair.endswith("USDT") else pair


def load_state() -> dict:
    today = now_ist().strftime("%Y-%m-%d")
    default_state = {
        "date": today,
        "daily_count": 0,
        "watch_count": 0,
        "cooldowns": {},
        "watch_cooldowns": {},
    }
    if not STATE_FILE.exists():
        return default_state
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if data.get("date") != today:
            return default_state
        data.setdefault("daily_count", 0)
        data.setdefault("watch_count", 0)
        data.setdefault("cooldowns", {})
        data.setdefault("watch_cooldowns", {})
        return data
    except Exception as exc:
        logging.warning("State read failed, resetting: %s", exc)
        return default_state


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def in_cooldown(cooldown_map: dict, pair: str, hours: int) -> bool:
    last_ts = cooldown_map.get(pair)
    if not last_ts:
        return False
    return (time.time() - float(last_ts)) < hours * 3600


def load_coindcx_prices() -> dict[str, float]:
    prices: dict[str, float] = {}
    try:
        resp = requests.get("https://api.coindcx.com/exchange/ticker", timeout=8)
        resp.raise_for_status()
        for row in resp.json():
            mkt = row.get("market", "")
            if mkt.endswith("USDT") and row.get("last_price") is not None:
                prices[mkt] = float(row["last_price"])
    except Exception as exc:
        logging.warning("CoinDCX ticker fetch failed: %s", exc)
    return prices


def fetch_kucoin_1h(pair: str, limit: int = 260):
    base = to_base_asset(pair)
    end_at = int(time.time())
    start_at = end_at - limit * 3600
    try:
        resp = requests.get(
            "https://api.kucoin.com/api/v1/market/candles",
            params={"type": "1hour", "symbol": f"{base}-USDT", "startAt": start_at, "endAt": end_at},
            timeout=6,
        )
        if resp.status_code != 200:
            return None, None, None
        raw = resp.json().get("data") or []
        if len(raw) < 210:
            return None, None, None
        raw = list(reversed(raw))
        df = pd.DataFrame(raw, columns=["ts", "open", "close", "high", "low", "volume", "turnover"])
        df["time"] = pd.to_datetime(df["ts"].astype(float), unit="s", utc=True)
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        live = float(df["close"].iloc[-1])
        df = df.set_index("time")[["open", "high", "low", "close", "volume"]].iloc[:-1]
        return df, live, "KuCoin"
    except Exception:
        return None, None, None


def fetch_okx_1h(pair: str, limit: int = 260):
    base = to_base_asset(pair)
    try:
        resp = requests.get(
            "https://www.okx.com/api/v5/market/candles",
            params={"instId": f"{base}-USDT", "bar": "1H", "limit": str(limit)},
            timeout=6,
        )
        if resp.status_code != 200:
            return None, None, None
        raw = resp.json().get("data") or []
        if len(raw) < 210:
            return None, None, None
        raw = list(reversed(raw))
        df = pd.DataFrame(raw, columns=["ts", "open", "high", "low", "close", "vol", "c1", "c2", "confirm"])
        df["time"] = pd.to_datetime(df["ts"].astype(float), unit="ms", utc=True)
        df = df.rename(columns={"vol": "volume"})
        for col in ["open", "high", "low", "close", "volume"]:
            df[col] = df[col].astype(float)
        live = float(df["close"].iloc[-1])
        df = df.set_index("time")[["open", "high", "low", "close", "volume"]].iloc[:-1]
        return df, live, "OKX"
    except Exception:
        return None, None, None


def fetch_binance_1h(pair: str, limit: int = 260):
    for url in ("https://fapi.binance.com/fapi/v1/klines", "https://api.binance.com/api/v3/klines"):
        try:
            resp = requests.get(url, params={"symbol": pair, "interval": "1h", "limit": limit}, timeout=6)
            if resp.status_code != 200:
                continue
            raw = resp.json() or []
            if len(raw) < 210:
                continue
            df = pd.DataFrame(
                raw,
                columns=["ts", "open", "high", "low", "close", "volume", "ct", "qav", "n", "tb", "tq", "ig"],
            )
            df["time"] = pd.to_datetime(df["ts"].astype(float), unit="ms", utc=True)
            for col in ["open", "high", "low", "close", "volume"]:
                df[col] = df[col].astype(float)
            live = float(df["close"].iloc[-1])
            df = df.set_index("time")[["open", "high", "low", "close", "volume"]].iloc[:-1]
            return df, live, "Binance"
        except Exception:
            continue
    return None, None, None


def get_mtf_data(pair: str, coindcx_prices: dict[str, float]):
    df_1h, live, src = fetch_kucoin_1h(pair)
    if df_1h is None:
        df_1h, live, src = fetch_okx_1h(pair)
    if df_1h is None:
        df_1h, live, src = fetch_binance_1h(pair)
    if df_1h is None or len(df_1h) < 210:
        return None, None, None, None

    if pair in coindcx_prices:
        live = coindcx_prices[pair]
        src = f"{src} + CoinDCX"

    df_4h = (
        df_1h.resample("4h")
        .agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        .dropna()
    )
    if len(df_4h) < 60:
        return None, None, None, None
    return df_1h.reset_index(drop=True), df_4h.reset_index(drop=True), live, src


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    c = out["close"]
    out["ema20"] = c.ewm(span=20, adjust=False).mean()
    out["ema50"] = c.ewm(span=50, adjust=False).mean()
    out["ema200"] = c.ewm(span=200, adjust=False).mean()

    out["liq_high"] = out["high"].rolling(SWEEP_LOOKBACK).max().shift(1)
    out["liq_low"] = out["low"].rolling(SWEEP_LOOKBACK).min().shift(1)

    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    out["macd"] = macd
    out["macd_sig"] = macd.ewm(span=9, adjust=False).mean()

    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    out["rsi"] = 100 - (100 / (1 + gain / loss.replace(0, np.nan)))

    prev_c = c.shift(1)
    tr = pd.concat(
        [out["high"] - out["low"], (out["high"] - prev_c).abs(), (out["low"] - prev_c).abs()],
        axis=1,
    ).max(axis=1)
    out["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()

    up = out["high"].diff()
    dn = -out["low"].diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0), index=out.index)
    mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0), index=out.index)
    pdi = 100 * pdm.ewm(alpha=1 / 14, adjust=False).mean() / out["atr"].replace(0, np.nan)
    mdi = 100 * mdm.ewm(alpha=1 / 14, adjust=False).mean() / out["atr"].replace(0, np.nan)
    dx = 100 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    out["adx"] = dx.ewm(alpha=1 / 14, adjust=False).mean()

    out["vol_ma"] = out["volume"].rolling(20).mean()
    out["vol_ratio"] = out["volume"] / out["vol_ma"].replace(0, np.nan)
    return out


def get_btc_regime(coindcx_prices: dict[str, float]):
    """
    BTC 1H Regime Filter:
      - Bullish move  -> allow_long=True,  allow_short=False
      - Bearish move  -> allow_long=False, allow_short=True
      - Mixed / Chop  -> allow_long=True,  allow_short=True (pair-level 4H/1H rules still apply)
    """
    df_1h, _, _, _ = get_mtf_data("BTCUSDT", coindcx_prices)
    if df_1h is None or len(df_1h) < 60:
        return True, True, "BTC 1H Data Unavailable (Both Allowed)"

    df_1h = add_indicators(df_1h)
    c1 = df_1h.iloc[-1]
    if pd.isna(c1["ema20"]) or pd.isna(c1["ema50"]):
        return True, True, "BTC 1H EMA Unavailable (Both Allowed)"

    bull_1h = (c1["close"] > c1["ema50"]) and (c1["ema20"] > c1["ema50"])
    bear_1h = (c1["close"] < c1["ema50"]) and (c1["ema20"] < c1["ema50"])

    if bull_1h:
        return True, False, "BTC 1H Bullish (BUY Signals Only)"
    if bear_1h:
        return False, True, "BTC 1H Bearish (SELL Signals Only)"
    return True, True, "BTC 1H Mixed (Both Allowed)"


def confirmation_candle(c1, c2, is_long: bool):
    rng = max(float(c1["high"] - c1["low"]), 1e-12)
    body = abs(float(c1["close"] - c1["open"]))
    if is_long:
        wick = min(float(c1["open"]), float(c1["close"])) - float(c1["low"])
        if (c2["close"] < c2["open"]) and (c1["close"] > c2["open"]) and (c1["close"] > c1["open"]):
            return True, "Bullish Engulfing"
        if wick >= 1.5 * body and c1["close"] >= c1["low"] + 0.65 * rng:
            return True, "Hammer Rejection"
        if c1["close"] > c1["open"] and body / rng >= 0.55:
            return True, "Strong Bull Close"
    else:
        wick = float(c1["high"]) - max(float(c1["open"]), float(c1["close"]))
        if (c2["close"] > c2["open"]) and (c1["close"] < c2["open"]) and (c1["close"] < c1["open"]):
            return True, "Bearish Engulfing"
        if wick >= 1.5 * body and c1["close"] <= c1["high"] - 0.65 * rng:
            return True, "Shooting Star Rejection"
        if c1["close"] < c1["open"] and body / rng >= 0.55:
            return True, "Strong Bear Close"
    return False, None


def detect_sweep_and_retest(df: pd.DataFrame, is_long: bool) -> tuple[bool, str]:
    if len(df) < SWEEP_LOOKBACK + 5:
        return False, ""
    c1, c2 = df.iloc[-1], df.iloc[-2]
    vol_ctx = float(df["volume"].iloc[-4:-1].mean() / max(float(df["vol_ma"].iloc[-2]), 1e-12))
    if vol_ctx < MIN_CONTEXT_VOL_RATIO:
        return False, ""

    for idx in range(-4, -1):
        row = df.iloc[idx]
        level = float(row["liq_low"] if is_long else row["liq_high"])
        if pd.isna(level) or float(row["vol_ratio"]) < 1.3:
            continue
        swept = (float(row["low"]) < level < float(row["close"])) if is_long else (float(row["high"]) > level > float(row["close"]))
        if not swept:
            continue
        tol = max(float(c1["atr"]) * 0.35, level * 0.0025)
        if is_long:
            retest_ok = (
                (float(c2["low"]) <= level + tol or float(c1["low"]) <= level + tol)
                and float(c1["close"]) > level
                and float(c1["close"]) > float(c1["open"])
            )
            if retest_ok:
                return True, "Liquidity Sweep + Retest"
        else:
            retest_ok = (
                (float(c2["high"]) >= level - tol or float(c1["high"]) >= level - tol)
                and float(c1["close"]) < level
                and float(c1["close"]) < float(c1["open"])
            )
            if retest_ok:
                return True, "Liquidity Sweep + Retest"
    return False, ""


def compute_strict_score(c4, c1, is_sweep: bool, candle_pattern: str, slip_pct: float) -> float:
    score = 0.0
    adx_4h = float(c4["adx"])
    if adx_4h >= 25:
        score += min(20.0, 10.0 + (adx_4h - 25.0) * 0.6)
    ema_gap_4h = abs(float(c4["ema50"]) - float(c4["ema200"])) / max(float(c4["ema200"]), 1e-12) * 100.0
    score += min(10.0, ema_gap_4h * 2.5)
    score += 25.0 if is_sweep else 8.0
    vol_ratio = float(c1["vol_ratio"])
    score += min(20.0, max(0.0, (vol_ratio - 1.2) * 12.5))
    if "Engulfing" in candle_pattern:
        score += 15.0
    elif "Hammer" in candle_pattern or "Star" in candle_pattern:
        score += 12.0
    else:
        score += 8.0
    score += max(0.0, 10.0 - max(0.0, slip_pct) * 20.0)
    return round(min(score, 100.0), 1)


def fmt_price(p: float) -> str:
    if p >= 1000:
        return f"{p:,.2f}"
    if p >= 1:
        return f"{p:.4f}"
    return f"{p:.6f}"


def evaluate_pair(pair: str, allow_long: bool, allow_short: bool, coindcx_prices: dict[str, float]):
    df_1h, df_4h, live, src = get_mtf_data(pair, coindcx_prices)
    if df_1h is None or df_4h is None or live is None:
        return None, None

    df_1h = add_indicators(df_1h)
    df_4h = add_indicators(df_4h)
    c1, c2 = df_1h.iloc[-1], df_1h.iloc[-2]
    c4 = df_4h.iloc[-1]
    if any(pd.isna(c4[k]) for k in ("ema50", "ema200", "adx")) or float(c1["atr"]) <= 0:
        return None, None

    trend_long = allow_long and c4["close"] > c4["ema200"] and c4["ema50"] > c4["ema200"] and c1["close"] > c1["ema50"]
    trend_short = allow_short and c4["close"] < c4["ema200"] and c4["ema50"] < c4["ema200"] and c1["close"] < c1["ema50"]
    if not (trend_long or trend_short):
        return None, None

    is_long = trend_long
    vol_ratio = float(c1["vol_ratio"])
    candle_ok, pattern = confirmation_candle(c1, c2, is_long)
    candle_label = pattern or "No Confirm Candle"
    setup_ok, setup_name = detect_sweep_and_retest(df_1h, is_long)
    candle_close = float(c1["close"])
    slip_pct = ((live - candle_close) / candle_close * 100) if is_long else ((candle_close - live) / candle_close * 100)

    watch_item = {
        "pair": pair,
        "side": "LONG" if is_long else "SHORT",
        "adx_4h": round(float(c4["adx"]), 1),
        "vol_ratio": round(vol_ratio, 2),
        "reason": "Sweep+Retest" if setup_ok else "4H Trend Watch",
        "note": f"slip {slip_pct:.2f}%, {candle_label}",
    }

    adx_ok = float(c4["adx"]) >= 28.0
    mom_ok = (c1["macd"] > c1["macd_sig"] and 42 <= c1["rsi"] <= 66) if is_long else (c1["macd"] < c1["macd_sig"] and 34 <= c1["rsi"] <= 58)
    if not (adx_ok and mom_ok and vol_ratio >= MIN_VOL_RATIO and setup_ok and candle_ok and slip_pct <= MAX_SLIPPAGE_PCT):
        return None, watch_item

    atr = float(c1["atr"])
    if is_long:
        sl = min(live - 1.5 * atr, float(df_1h["low"].iloc[-4:].min()) - 0.25 * atr)
        risk = live - sl
        if risk <= 0 or (risk / live * 100) > MAX_SL_PCT:
            return None, watch_item
        tp1, tp2 = live + 2.0 * risk, live + 3.2 * risk
    else:
        sl = max(live + 1.5 * atr, float(df_1h["high"].iloc[-4:].max()) + 0.25 * atr)
        risk = sl - live
        if risk <= 0 or (risk / live * 100) > MAX_SL_PCT:
            return None, watch_item
        tp1, tp2 = live - 2.0 * risk, live - 3.2 * risk

    score = compute_strict_score(c4, c1, True, candle_label, slip_pct)
    if score < MIN_CONFIDENCE_SCORE:
        watch_item["reason"] = f"Score {score}/100 (<95)"
        return None, watch_item

    signal = {
        "pair": pair,
        "side": "LONG" if is_long else "SHORT",
        "is_long": is_long,
        "score": score,
        "setup": setup_name,
        "entry": live,
        "sl": sl,
        "tp1": tp1,
        "tp2": tp2,
        "adx_4h": round(float(c4["adx"]), 1),
        "rsi": round(float(c1["rsi"]), 1),
        "vol_ratio": round(vol_ratio, 2),
        "pattern": candle_label,
        "src": src,
    }
    return signal, watch_item


def send_telegram(text: str) -> None:
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        logging.info("Dry-run alert:\n%s", text)
        return
    resp = requests.post(
        f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
        json={"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "HTML"},
        timeout=15,
    )
    resp.raise_for_status()


def main() -> None:
    state = load_state()
    coindcx_prices = load_coindcx_prices()
    allow_long, allow_short, regime_msg = get_btc_regime(coindcx_prices)
    logging.info("Regime: %s", regime_msg)
    if not (allow_long or allow_short):
        return

    with ThreadPoolExecutor(max_workers=8) as pool:
        evaluated = list(pool.map(lambda p: evaluate_pair(p, allow_long, allow_short, coindcx_prices), SWING_PAIRS))

    signals = [s for s, _ in evaluated if s is not None]
    watches = [w for _, w in evaluated if w is not None]

    signals.sort(key=lambda x: (-x["score"], -x["vol_ratio"]))
    remaining_trades = max(0, TARGET_DAILY_SIGNALS - int(state["daily_count"]))
    ts = now_ist().strftime("%d %b %I:%M %p IST")

    sent_trades = 0
    for sig in signals:
        if sent_trades >= remaining_trades:
            break
        if in_cooldown(state["cooldowns"], sig["pair"], COOLDOWN_HOURS):
            continue
        icon = "🟢" if sig["is_long"] else "🔴"
        msg = (
            f"{icon} <b>STRICT TRADE ({sig['score']}/100)</b> — <b>{sig['pair']}</b>\n"
            f"Side: <b>{sig['side']}</b> | Hold: 1–2 Days | {regime_msg}\n"
            f"Entry: <b>${fmt_price(sig['entry'])}</b> | SL: <b>${fmt_price(sig['sl'])}</b>\n"
            f"TP1 (1:2): <b>${fmt_price(sig['tp1'])}</b> | TP2 (1:3.2): <b>${fmt_price(sig['tp2'])}</b>\n"
            f"4H ADX: {sig['adx_4h']} | RSI: {sig['rsi']} | Vol: {sig['vol_ratio']}x | {sig['pattern']}\n"
            f"Source: {sig['src']} | {ts}"
        )
        send_telegram(msg)
        state["daily_count"] = int(state["daily_count"]) + 1
        state["cooldowns"][sig["pair"]] = time.time()
        sent_trades += 1

    remaining_watch = max(0, WATCH_ONLY_LIMIT - int(state["watch_count"]))
    if int(state["daily_count"]) < TARGET_DAILY_SIGNALS and remaining_watch > 0 and watches:
        watches.sort(key=lambda x: (-x["adx_4h"], -x["vol_ratio"]))
        picked = []
        for w in watches:
            if len(picked) >= remaining_watch:
                break
            if in_cooldown(state["watch_cooldowns"], w["pair"], WATCH_COOLDOWN_HOURS):
                continue
            picked.append(w)
            state["watch_cooldowns"][w["pair"]] = time.time()

        if picked:
            lines = [
                f"👀 <b>WATCH-ONLY (NO TRADE)</b> — {regime_msg}",
                f"Trades today: {state['daily_count']}/{TARGET_DAILY_SIGNALS} | {ts}",
                "",
            ]
            for w in picked:
                lines.append(
                    f"• <b>{w['pair']}</b> ({w['side']}) — ADX {w['adx_4h']}, Vol {w['vol_ratio']}x | {w['reason']} ({w['note']})"
                )
            send_telegram("\n".join(lines))
            state["watch_count"] = int(state["watch_count"]) + len(picked)

    save_state(state)
    logging.info("Trades sent: %d (daily %d/%d), watch_count=%d", sent_trades, state["daily_count"], TARGET_DAILY_SIGNALS, state["watch_count"])


if __name__ == "__main__":
    main()
