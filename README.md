# VayuSteamBot

A Telegram bot for browsing Steam deals, checking game prices and details, tracking a personal watchlist for price drops, and receiving scheduled daily deal alerts.

## Features

- **Browse Deals**: View current featured Steam discounts, filter by minimum discount percentage, or filter by maximum price.
- **Game Lookup**: Check current pricing and game details (genres, release date, Metacritic score, description) with direct links to the Steam store.
- **Price Drop Watchlist**: Watch up to 20 games per user; the bot checks watched games every 60 minutes and sends an alert when a new sale price appears.
- **Daily Deal Digest**: Subscribe to daily deal notifications at a configurable time (IST) and minimum discount threshold.

## Commands

| Command | Description |
| --- | --- |
| `/deals` | Show current featured discounts (up to 10) |
| `/deals <percent>` | Show deals with at least `<percent>`% off (e.g. `/deals 50`) |
| `/under <amount>` | Show deals priced at `<amount>` or less (e.g. `/under 500`) |
| `/price <name>` | Check the current price of a game |
| `/info <name>` | View game details, genres, release date, and Metacritic score |
| `/watch <name>` | Add a game to your price-drop watchlist (max 20 games) |
| `/watchlist` | List games you are currently watching |
| `/unwatch <number>` | Remove a game from your watchlist by its list number |
| `/subscribe` | Enable daily deal notifications |
| `/unsubscribe` | Disable daily deal notifications |
| `/settime <HH:MM>` | Set daily deal delivery time in 24-hour IST (default `09:00`) |
| `/mindiscount <0-100>` | Set minimum discount percentage for daily deals |
| `/settings` | View your current subscription, time, discount, and watchlist count |
| `/help` | Show command list and quick-reply keyboard |

## Requirements

- Python 3
- `requests`

Install the dependency in your virtual environment:

```bash
pip install requests
```

## Setup & Running

1. Create a Telegram bot via [@BotFather](https://t.me/BotFather) and copy your bot token.
2. Set the `BOT_TOKEN` environment variable and run `steam_bot.py`:

   **PowerShell (Windows):**
   ```powershell
   $env:BOT_TOKEN = "your-telegram-bot-token"
   python steam_bot.py
   ```

   **Bash (Linux/macOS):**
   ```bash
   export BOT_TOKEN="your-telegram-bot-token"
   python steam_bot.py
   ```

## Configuration

The following defaults can be adjusted at the top of `steam_bot.py`:

- `COUNTRY`: Steam store region code (default `"in"` for INR; e.g. `"us"` for USD).
- `DEFAULT_TIME`: Default daily deals time in IST (default `"09:00"`).
- `WATCH_EVERY_MINUTES`: Watchlist polling interval in minutes (default `60`).
- `MAX_WATCH`: Maximum watched games per user (default `20`).

## Data Storage

User settings, watchlists, and seen deal IDs are stored locally in `users.json` (excluded from Git via `.gitignore`). If `users.json` does not exist on startup and `subscribers.json` is present, existing chat IDs are migrated automatically.
