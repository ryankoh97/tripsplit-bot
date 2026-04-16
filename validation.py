"""
TripSplit Bot — validation helpers

All validation functions return (is_valid: bool, error_message: str | None).
"""

import re
from datetime import date, datetime, timedelta
from typing import Optional, Tuple
import unicodedata

from config import (
    MAX_AMOUNT_SGD, MAX_TRIP_NAME_LEN, MAX_YEARS_FUTURE,
    MAX_YEARS_PAST, MIN_TRIP_DURATION, MAX_TRIP_DURATION,
    CATEGORIES, USERS
)

# ── Amount ────────────────────────────────────────────────────────────────────

def validate_amount(raw: str) -> Tuple[bool, Optional[float], Optional[str]]:
    """
    Returns (ok, amount_float, error_message).
    Accepts: "340", "1,200.50", "1200.50", "$340", "¥15000"
    Rejects: letters, negative, zero, absurdly large values.
    """
    if not raw or not raw.strip():
        return False, None, "Amount is missing. Please provide a number, e.g. *340* or *1,200.50*."

    # Strip common currency symbols and whitespace
    cleaned = raw.strip().lstrip("$¥€£฿₩₹A")
    cleaned = cleaned.replace(",", "")

    try:
        amount = float(cleaned)
    except ValueError:
        return False, None, (
            f"*\"{raw}\"* doesn't look like a valid amount.\n"
            "Please enter a number, e.g. *340* or *1,200.50*."
        )

    if amount <= 0:
        return False, None, "Amount must be greater than zero."

    if amount > MAX_AMOUNT_SGD:
        return False, None, (
            f"Amount SGD {amount:,.2f} seems unusually high (cap is SGD {MAX_AMOUNT_SGD:,}).\n"
            "If this is correct, please use `/log` with explicit flags."
        )

    return True, round(amount, 2), None


# ── Currency ──────────────────────────────────────────────────────────────────

# Common 3-letter ISO 4217 codes — not exhaustive, but covers all major travel currencies
KNOWN_CURRENCIES = {
    "SGD","USD","EUR","GBP","JPY","AUD","NZD","CAD","CHF","HKD","CNY","CNH",
    "THB","IDR","MYR","PHP","VND","KRW","TWD","INR","BDT","LKR","PKR","NPR",
    "AED","SAR","QAR","KWD","BHD","OMR","JOD","EGP","ZAR","NGN","KES","GHS",
    "TRY","RUB","PLN","SEK","NOK","DKK","CZK","HUF","RON","HRK","BGN","ISK",
    "BRL","MXN","ARS","COP","CLP","PEN","UYU","BOB","PYG",
    "MMK","KHR","LAK","BND","MOP","MNT","KZT","UZS","GEL","AMD","AZN","MDL",
    "MAD","TND","DZD","LYD","XOF","XAF","MUR","SCR","MVR","BTN",
}

def validate_currency(raw: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """Returns (ok, normalised_code, error_message)."""
    if not raw or not raw.strip():
        return True, "SGD", None  # default to SGD if not provided

    code = raw.strip().upper()

    # Accept common symbols and map them
    symbol_map = {
        "$": "SGD", "S$": "SGD", "SGD": "SGD",
        "¥": "JPY", "JPY": "JPY",
        "€": "EUR", "EUR": "EUR",
        "£": "GBP", "GBP": "GBP",
        "฿": "THB", "THB": "THB",
        "A$": "AUD", "AUD": "AUD",
        "HK$": "HKD", "HKD": "HKD",
        "RM": "MYR", "MYR": "MYR",
        "IDR": "IDR", "RP": "IDR",
        "₩": "KRW", "KRW": "KRW",
    }
    if code in symbol_map:
        return True, symbol_map[code], None

    if len(code) == 3 and code.isalpha():
        if code in KNOWN_CURRENCIES:
            return True, code, None
        # Still accept unknown 3-letter codes with a warning
        return True, code, None  # we'll let the FX call fail if truly invalid

    return False, None, (
        f"*\"{raw}\"* isn't a recognised currency code.\n"
        "Use a 3-letter code like *JPY*, *USD*, *THB*, or *IDR*."
    )


# ── Dates ─────────────────────────────────────────────────────────────────────

DATE_FORMATS = [
    "%d %b %Y",   # 20 Apr 2026
    "%d %B %Y",   # 20 April 2026
    "%d/%m/%Y",   # 20/04/2026
    "%d-%m-%Y",   # 20-04-2026
    "%Y-%m-%d",   # 2026-04-20
    "%d%b%Y",     # 20Apr2026
    "%d %b %y",   # 20 Apr 26
    "%d/%m/%y",   # 20/04/26
    "%b %d %Y",   # Apr 20 2026
    "%B %d %Y",   # April 20 2026
    "%b %d, %Y",  # Apr 20, 2026
]

def parse_date(raw: str) -> Optional[date]:
    """Try all known formats. Returns date or None."""
    raw = raw.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def validate_trip_dates(
    start_raw: str, end_raw: str
) -> Tuple[bool, Optional[date], Optional[date], Optional[str]]:
    """
    Validates trip start and end dates.
    Returns (ok, start_date, end_date, error_message).
    """
    today = date.today()

    start = parse_date(start_raw)
    if start is None:
        return False, None, None, (
            f"I couldn't understand the start date *\"{start_raw}\"*.\n"
            "Please use a format like *20 Apr 2026* or *20/04/2026*."
        )

    end = parse_date(end_raw)
    if end is None:
        return False, None, None, (
            f"I couldn't understand the end date *\"{end_raw}\"*.\n"
            "Please use a format like *25 Apr 2026* or *25/04/2026*."
        )

    # End must not be before start
    if end < start:
        return False, None, None, (
            f"The end date (*{end.strftime('%d %b %Y')}*) is before the start date "
            f"(*{start.strftime('%d %b %Y')}*). Please check your dates — "
            "you can't return before you leave! ✈️"
        )

    # Same-day trips are fine (day trips), but end must be >= start
    duration = (end - start).days
    if duration > MAX_TRIP_DURATION:
        return False, None, None, (
            f"That trip is {duration} days long — are you sure? "
            f"Trips longer than {MAX_TRIP_DURATION} days need manual confirmation. "
            "If correct, reply *yes* to proceed."
        )

    # Can't be more than MAX_YEARS_FUTURE out
    if start > today + timedelta(days=MAX_YEARS_FUTURE * 365):
        return False, None, None, (
            f"Start date *{start.strftime('%d %b %Y')}* is more than "
            f"{MAX_YEARS_FUTURE} years away. Please double-check."
        )

    # Warn if the trip has already ended (user is registering a past trip)
    if end < today:
        # We allow it but note it will be immediately archived
        pass

    return True, start, end, None


def validate_expense_date(
    raw: str,
    trip_start: date,
    trip_end: date,
    is_prebooking: bool = False
) -> Tuple[bool, Optional[date], Optional[str]]:
    """
    Validates an expense date against trip bounds.
    Pre-bookings (flights, deposits) are allowed before trip start.
    """
    today = date.today()
    d = parse_date(raw)

    if d is None:
        return False, None, (
            f"I couldn't understand the date *\"{raw}\"*.\n"
            "Please use a format like *10 Oct 2026* or *10/10/2026*."
        )

    # More than MAX_YEARS_PAST in the past
    if d < today - timedelta(days=MAX_YEARS_PAST * 365):
        return False, None, (
            f"Date *{d.strftime('%d %b %Y')}* is more than {MAX_YEARS_PAST} year ago. "
            "That seems too far back — please check."
        )

    # More than MAX_YEARS_FUTURE in the future
    if d > today + timedelta(days=MAX_YEARS_FUTURE * 365):
        return False, None, (
            f"Date *{d.strftime('%d %b %Y')}* is more than {MAX_YEARS_FUTURE} years away. "
            "Please check the year."
        )

    # If it's a pre-booking, allow dates before the trip
    if is_prebooking:
        return True, d, None

    # Expense date must be within trip date range (or up to 1 day after — checkout day)
    if d < trip_start:
        return False, None, (
            f"Date *{d.strftime('%d %b %Y')}* is before the trip starts "
            f"(*{trip_start.strftime('%d %b %Y')}*).\n"
            "If this is a pre-booking (e.g. a deposit or flight), add *#prebooking* "
            "to your message and I'll log it correctly."
        )

    if d > trip_end + timedelta(days=1):
        return False, None, (
            f"Date *{d.strftime('%d %b %Y')}* is after the trip ends "
            f"(*{trip_end.strftime('%d %b %Y')}*).\n"
            "Please check the date, or use `/log` with explicit flags if this is correct."
        )

    return True, d, None


# ── Trip name ─────────────────────────────────────────────────────────────────

# Characters that make no sense in a trip name
_BAD_TRIP_NAME = re.compile(r'[<>{}\[\]\\|`~^]')

# Gibberish detector: must have at least one vowel per 5 chars, no all-consonant runs > 5
_CONSONANTS = set("bcdfghjklmnpqrstvwxyzBCDFGHJKLMNPQRSTVWXYZ")

def validate_trip_name(raw: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """Returns (ok, cleaned_name, error_message)."""
    if not raw or not raw.strip():
        return False, None, "Trip name cannot be empty."

    name = raw.strip()

    if len(name) > MAX_TRIP_NAME_LEN:
        return False, None, (
            f"Trip name is too long ({len(name)} chars). "
            f"Please keep it under {MAX_TRIP_NAME_LEN} characters."
        )

    if _BAD_TRIP_NAME.search(name):
        return False, None, (
            f"Trip name *\"{name}\"* contains invalid characters. "
            "Letters, numbers, spaces, and hyphens are fine."
        )

    # Basic gibberish check: reject if >5 consecutive consonants with no vowel
    consonant_run = 0
    has_letter = False
    for ch in name:
        if ch.isalpha():
            has_letter = True
            if ch.lower() in _CONSONANTS:
                consonant_run += 1
                if consonant_run > 5:
                    return False, None, (
                        f"*\"{name}\"* doesn't look like a real place name. "
                        "Please enter a valid destination, e.g. *Bali* or *Japan Oct 2026*."
                    )
            else:
                consonant_run = 0

    if not has_letter:
        return False, None, "Trip name must contain at least one letter."

    # Reject names that are just numbers
    if name.replace(" ", "").replace("-", "").isdigit():
        return False, None, (
            f"*\"{name}\"* looks like just numbers. "
            "Please include the destination name, e.g. *Japan 2026*."
        )

    return True, name, None


# ── Payer ─────────────────────────────────────────────────────────────────────

def validate_payer(raw: str, sender_username: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Normalises payer to a display name ("Ryan" or "Cheryl").
    Accepts: "me", "i", "I", "my", partner's name, partner's username.
    """
    from config import USERS, PARTNER_A, PARTNER_B

    if not raw or not raw.strip():
        # Default: the person who sent the message
        return True, USERS.get(sender_username, sender_username), None

    r = raw.strip().lower().lstrip("@")

    # "me", "i", "my" → sender
    if r in ("me", "i", "my", "myself"):
        return True, USERS.get(sender_username, sender_username), None

    # "partner", "her", "him", "they" → the other person
    if r in ("partner", "her", "him", "they", "them"):
        other = PARTNER_B if sender_username == PARTNER_A else PARTNER_A
        return True, USERS.get(other, other), None

    # Check against display names
    for uname, display in USERS.items():
        if r in (display.lower(), uname.lower()):
            return True, display, None

    all_names = ", ".join(
        [f"*{d}*" for d in USERS.values()] + ["*me*", "*partner*"]
    )
    return False, None, f"I don't recognise *\"{raw}\"* as a payer. Use: {all_names}."


# ── Category ──────────────────────────────────────────────────────────────────

_CATEGORY_ALIASES = {
    "flight":        "Flight",
    "flights":       "Flight",
    "plane":         "Flight",
    "air":           "Flight",
    "airline":       "Flight",
    "accom":         "Accommodation",
    "accommodation": "Accommodation",
    "hotel":         "Accommodation",
    "hostel":        "Accommodation",
    "airbnb":        "Accommodation",
    "stay":          "Accommodation",
    "lodging":       "Accommodation",
    "food":          "Food & Drink",
    "drink":         "Food & Drink",
    "drinks":        "Food & Drink",
    "restaurant":    "Food & Drink",
    "dining":        "Food & Drink",
    "meal":          "Food & Drink",
    "lunch":         "Food & Drink",
    "dinner":        "Food & Drink",
    "breakfast":     "Food & Drink",
    "cafe":          "Food & Drink",
    "coffee":        "Food & Drink",
    "activity":      "Activity",
    "activities":    "Activity",
    "tour":          "Activity",
    "attraction":    "Activity",
    "experience":    "Activity",
    "show":          "Activity",
    "concert":       "Activity",
    "transport":     "Transport",
    "taxi":          "Transport",
    "grab":          "Transport",
    "uber":          "Transport",
    "bus":           "Transport",
    "train":         "Transport",
    "mrt":           "Transport",
    "ferry":         "Transport",
    "car":           "Transport",
    "rental":        "Transport",
    "shopping":      "Shopping",
    "shop":          "Shopping",
    "souvenir":      "Shopping",
    "clothes":       "Shopping",
    "insurance":     "Insurance",
    "travel insurance": "Insurance",
    "visa":          "Visa / Admin",
    "admin":         "Visa / Admin",
    "misc":          "Misc",
    "miscellaneous": "Misc",
    "other":         "Misc",
}

def validate_category(raw: str) -> Tuple[bool, Optional[str], Optional[str]]:
    """Returns (ok, normalised_category, error_message)."""
    if not raw or not raw.strip():
        return False, None, None  # caller should ask Claude to infer

    r = raw.strip().lower()
    if r in _CATEGORY_ALIASES:
        return True, _CATEGORY_ALIASES[r], None

    # Check direct match against canonical names
    for cat in CATEGORIES:
        if r == cat.lower():
            return True, cat, None

    return False, None, (
        f"*\"{raw}\"* isn't a recognised category.\n"
        "Categories: " + ", ".join(f"*{c}*" for c in CATEGORIES)
    )


# ── Generic text sanity ───────────────────────────────────────────────────────

def is_gibberish(text: str, min_length: int = 3) -> bool:
    """
    Heuristic check: returns True if the text looks like keyboard mashing.
    Used for description fields.
    """
    if len(text) < min_length:
        return False  # too short to judge

    # More than 60% non-ASCII non-alphanumeric chars → suspicious
    total = len(text)
    weird = sum(1 for c in text if not (c.isalnum() or c.isspace() or c in ".,'-/&()"))
    if weird / total > 0.6:
        return True

    # Long consonant run
    consonant_run = 0
    for ch in text.lower():
        if ch.isalpha():
            if ch in _CONSONANTS:
                consonant_run += 1
                if consonant_run > 6:
                    return True
            else:
                consonant_run = 0

    return False
