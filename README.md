# TripSplit Bot

A Telegram bot for tracking shared travel expenses between two people.

## Setup

### 1. Environment variables

Set these in Railway (or a `.env` file for local dev):

```
TELEGRAM_TOKEN=<your bot token from @BotFather>
ANTHROPIC_API_KEY=<your Claude API key>
GOOGLE_SHEET_ID=<the ID from your Google Sheet URL>
GOOGLE_CREDS_JSON=<full contents of your service account JSON key>
EXCHANGE_RATE_API_KEY=<optional — free tier works without a key>
```

### 2. Google Sheet structure

Create a Google Sheet with these four tabs (exact names):
- `Expenses`
- `Summary`
- `Annual`
- `Trips`

Add header rows to `Expenses`:
```
ID | Date | Trip | Category | Description | Details | Paid by | Amount (SGD) | Orig Amount | Orig Currency | FX Rate | Settled? | No-Split? | Notes
```

Add header rows to `Trips`:
```
Name | Start | End | Status | Notes
```

Share the sheet with your service account email (found in the JSON credentials file).

### 3. Deploy to Railway

1. Push this folder to a GitHub repo
2. Go to railway.app → New Project → Deploy from GitHub
3. Set all environment variables in the Variables tab
4. Railway will auto-detect `Procfile` and start the bot

### 4. First use

Message your bot `/start` on Telegram. Both @ryankoh97 and @lllyrehc are pre-authorised.

Register your first trip:
```
/newtrip Bali 20 Apr 2026 25 Apr 2026
```

Then log expenses in plain English:
```
paid $340 SQ SQ025 10 Oct Japan
```

## Local development

```bash
pip install -r requirements.txt
export TELEGRAM_TOKEN=...
export ANTHROPIC_API_KEY=...
export GOOGLE_SHEET_ID=...
export GOOGLE_CREDS_JSON='{"type":"service_account",...}'
python bot.py
```
