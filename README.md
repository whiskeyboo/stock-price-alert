# Stock Price Alert Bot

A serverless bot that watches a list of tickers and sends a Telegram alert when one drops past its threshold. It runs on a GitHub Actions schedule, so no server is needed.

## How it works
- Runs every 2 hours on weekdays via GitHub Actions cron.
- Pulls hourly prices from Yahoo Finance (`yfinance`), including pre- and post-market data.
- For each ticker, compares the latest price with the price from N **clock hours** earlier. It looks up the bar by timestamp rather than by bar count, so overnight and weekend gaps are handled correctly, and markets with different trading hours (e.g. US vs London) compare like with like.
- Sends a Telegram message for any ticker whose change breaches its threshold. If nothing breaches, it sends no message.

## Configuration
Tickers live in the `TICKERS` GitHub Actions **variable** (not a secret), so you can change the watchlist without a code push.

Format: `SYMBOL:THRESHOLD:LOOKBACK_HOURS`, comma-separated. The threshold and lookback are optional (defaults: -3%, 6h).

```
e.g. SMH:-3:6, CSPX.L:-2.5:12
```

London-listed tickers need the `.L` suffix.

## Setup
1. Create a Telegram bot with @BotFather and get your chat ID.
2. Fork this repo, then add these under Settings → Secrets and variables → Actions:
   - Secrets: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
   - Variable: `TICKERS`
3. Enable Actions and trigger a run manually from the Actions tab to test it.

## Tech
Python, pandas, yfinance, Telegram Bot API, GitHub Actions

## Limitations
- `yfinance` is an unofficial Yahoo Finance wrapper and can break when Yahoo changes its API.
- GitHub pauses scheduled workflows after 60 days of repo inactivity; re-enable them from the Actions tab.
- Hourly data and a 2-hour schedule mean alerts can lag by up to about 2 hours.
