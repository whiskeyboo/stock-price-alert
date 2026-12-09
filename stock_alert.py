#!/usr/bin/env python3
"""
Stock Drop Alert Bot
Checks each watched stock against its OWN drop threshold and lookback window,
and sends a Telegram message if any breached their threshold.

Per-ticker config lives in the TICKERS GitHub Actions Variable.
"""

import os
import math
import requests
from datetime import datetime

import pandas as pd
import yfinance as yf


# ── Configuration ─────────────────────────────────────────────────────────────

# TICKERS is a comma-separated list. Each entry is:
#     SYMBOL:THRESHOLD:LOOKBACK_HOURS
# where THRESHOLD is the % drop that triggers an alert (negative)
# and LOOKBACK_HOURS is how many CLOCK hours back to compare against.
#
# THRESHOLD and LOOKBACK_HOURS are optional — omit them to use the defaults below.
#   "SMH"              → uses defaults (-3% over 6h)
#   "CSPX.L:-3:24"     → -3% over 24 clock hours
#   "NVDA:-5"          → -5% over the default 6h
#
# Example: "SMH:-3:6, CSPX.L:-3:24, NVDA:-5:6"

DEFAULT_THRESHOLD = -3.0
DEFAULT_LOOKBACK  = 6

_tickers_env = os.environ.get("TICKERS", "AAPL,NVDA,TSLA")


def parse_tickers(raw: str) -> list[dict]:
    """Parse the TICKERS string into a list of {symbol, threshold, lookback}."""
    watchlist = []
    for entry in raw.split(","):
        entry = entry.strip()
        if not entry:
            continue

        parts = [p.strip() for p in entry.split(":")]
        symbol = parts[0].upper()

        threshold = float(parts[1]) if len(parts) > 1 and parts[1] else DEFAULT_THRESHOLD
        lookback  = int(parts[2])   if len(parts) > 2 and parts[2] else DEFAULT_LOOKBACK

        watchlist.append({"symbol": symbol, "threshold": threshold, "lookback": lookback})
    return watchlist

# ─────────────────────────────────────────────────────────────────────────────


def get_price_change(symbol: str, lookback_hours: int):
    """
    Fetch hourly bars and compare the latest price to the price ~lookback_hours ago
    (by timestamp, not bar count — so overnight/weekend gaps are handled correctly).

    Returns (current_price, past_price, pct_change) or (None, None, None) on failure.
    """
    try:
        # Fetch enough calendar days to cover the lookback, allowing for
        # weekends and closed hours (roughly double the span, plus a buffer).
        days_needed = max(5, math.ceil(lookback_hours / 24) * 2 + 2)

        df = yf.download(
            symbol,
            period=f"{days_needed}d",
            interval="1h",
            progress=False,
            auto_adjust=True,
            prepost=True,
        )

        if df.empty or len(df) < 2:
            print(f"  {symbol}: not enough data ({len(df)} bars), skipping.")
            return None, None, None

        close = df["Close"].squeeze()

        # Latest bar and its timestamp.
        current    = float(close.iloc[-1])
        latest_ts  = close.index[-1]
        age = pd.Timestamp.now(tz=latest_ts.tz) - latest_ts
        if age > pd.Timedelta(hours=2):
            print(f"  {symbol}: latest bar is {age} old (market closed), skipping.")
            return None, None, None
        target_ts  = latest_ts - pd.Timedelta(hours=lookback_hours)

        # Find the most recent bar at or before the target timestamp.
        older_bars = close[close.index <= target_ts]
        if older_bars.empty:
            print(f"  {symbol}: not enough history for a {lookback_hours}h lookback, skipping.")
            return None, None, None

        past = float(older_bars.iloc[-1])
        pct  = (current - past) / past * 100

        return current, past, pct

    except Exception as exc:
        print(f"  {symbol}: error fetching data — {exc}")
        return None, None, None


def send_telegram_alert(alerts: list[dict]) -> None:
    """Send a Telegram message via the Bot API for all triggered alerts."""
    token   = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]

    rows = "\n".join(
        f"  `{a['symbol']:<7}` {a['pct']:+.2f}% / {a['lookback']}h   "
        f"${a['past']:.2f} → ${a['now']:.2f}"
        for a in alerts
    )
    text = (
        f"🚨 *Stock Drop Alert*\n\n"
        f"{rows}\n\n"
        f"_{datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC_"
    )

    response = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
        timeout=10,
    )
    response.raise_for_status()
    print(f"Telegram alert sent for: {[a['symbol'] for a in alerts]}")


def main() -> None:
    print(f"\n=== Stock alert check @ {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC ===")
    watchlist = parse_tickers(_tickers_env)
    print(f"    Watching: {[w['symbol'] for w in watchlist]}")
    alerts = []

    for w in watchlist:
        now, past, pct = get_price_change(w["symbol"], w["lookback"])

        if pct is None:
            continue

        print(f"  {w['symbol']}: {pct:+.2f}% over last {w['lookback']}h  "
              f"(${past:.2f} → ${now:.2f})  [threshold {w['threshold']}%]")

        if pct <= w["threshold"]:
            alerts.append({
                "symbol": w["symbol"], "now": now, "past": past,
                "pct": pct, "lookback": w["lookback"],
            })

    if alerts:
        send_telegram_alert(alerts)
    else:
        print("No alerts triggered.")


if __name__ == "__main__":
    main()
