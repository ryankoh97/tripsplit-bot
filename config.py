"""
TripSplit Bot — configuration
"""

import os

# ── Authorised users ───────────────────────────────────────────────────────────
# Maps Telegram username (lowercase, no @) → display name
USERS = {
    "ryankoh97": "Ryan",
    "lllyrehc":  "Cheryl",
}

# Reverse map: display name → username
DISPLAY_TO_USERNAME = {v: k for k, v in USERS.items()}

# ── Partner pairs (who owes whom) ─────────────────────────────────────────────
PARTNER_A = "ryankoh97"   # Ryan
PARTNER_B = "lllyrehc"    # Cheryl

# ── Expense categories ────────────────────────────────────────────────────────
CATEGORIES = [
    "Flight",
    "Accommodation",
    "Food & Drink",
    "Activity",
    "Transport",
    "Shopping",
    "Insurance",
    "Visa / Admin",
    "Misc",
]

# ── Google Sheets ─────────────────────────────────────────────────────────────
SHEET_ID   = os.environ.get("GOOGLE_SHEET_ID", "")
SHEET_URL  = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}" if SHEET_ID else ""

SHEET_TABS = {
    "expenses": "Expenses",
    "summary":  "Summary",
    "annual":   "Annual",
    "trips":    "Trips",
}

# Column indices (0-based) for the Expenses tab
COL_ID          = 0
COL_DATE        = 1
COL_TRIP        = 2
COL_CATEGORY    = 3
COL_DESCRIPTION = 4
COL_DETAILS     = 5
COL_PAYER       = 6
COL_AMOUNT_SGD  = 7
COL_ORIG_AMOUNT = 8
COL_ORIG_CCY    = 9
COL_FX_RATE     = 10
COL_SETTLED     = 11
COL_NOSPLIT     = 12
COL_NOTES       = 13

# Column indices for the Trips tab
TRIP_COL_NAME   = 0
TRIP_COL_START  = 1
TRIP_COL_END    = 2
TRIP_COL_STATUS = 3
TRIP_COL_NOTES  = 4

# ── APIs ───────────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY   = os.environ.get("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL        = "claude-sonnet-4-20250514"
EXCHANGE_RATE_URL   = "https://v6.exchangerate-api.com/v6/{key}/pair/{from_ccy}/SGD"
EXCHANGE_RATE_KEY   = os.environ.get("EXCHANGE_RATE_API_KEY", "")   # free tier key
EXCHANGE_RATE_FREE  = "https://api.exchangerate-api.com/v4/latest/{from_ccy}"  # no-key fallback

# ── Validation limits ─────────────────────────────────────────────────────────
MAX_AMOUNT_SGD      = 50_000   # sanity cap per single expense
MAX_TRIP_NAME_LEN   = 40
MAX_YEARS_FUTURE    = 3        # trips can't be booked more than 3 years out
MAX_YEARS_PAST      = 1        # expenses can't be dated more than 1 year ago
MIN_TRIP_DURATION   = 1        # days (end must be >= start)
MAX_TRIP_DURATION   = 90       # days (sanity cap)
