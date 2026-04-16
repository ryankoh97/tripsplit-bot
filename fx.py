"""
TripSplit Bot — live currency conversion (ExchangeRate-API free tier)
"""

import logging
from typing import Optional, Tuple
import urllib.request
import json

logger = logging.getLogger(__name__)

# No-key free endpoint (updated daily, 1,500 req/month limit)
_FREE_URL = "https://api.exchangerate-api.com/v4/latest/{ccy}"

_rate_cache: dict = {}  # simple in-memory cache {ccy: rate}


def get_sgd_rate(currency: str) -> Optional[float]:
    """
    Returns the mid-market rate: 1 {currency} = X SGD.
    Returns None on failure (caller should warn user).
    """
    ccy = currency.upper()
    if ccy == "SGD":
        return 1.0

    if ccy in _rate_cache:
        return _rate_cache[ccy]

    try:
        url = _FREE_URL.format(ccy=ccy)
        with urllib.request.urlopen(url, timeout=5) as resp:
            data = json.loads(resp.read().decode())
        rate = data.get("rates", {}).get("SGD")
        if rate:
            _rate_cache[ccy] = float(rate)
            return float(rate)
    except Exception as e:
        logger.warning(f"FX rate fetch failed for {ccy}: {e}")

    return None


def convert_to_sgd(
    amount: float, currency: str, manual_rate: Optional[float] = None
) -> Tuple[Optional[float], Optional[float], Optional[str]]:
    """
    Returns (sgd_amount, rate_used, error_message).
    """
    if currency.upper() == "SGD":
        return round(amount, 2), 1.0, None

    rate = manual_rate or get_sgd_rate(currency)
    if rate is None:
        return None, None, (
            f"Couldn't fetch the exchange rate for *{currency}* right now.\n"
            "Please provide the rate manually with `--rate <value>`, "
            "or enter the amount in SGD directly."
        )

    sgd = round(amount * rate, 2)
    return sgd, rate, None


def format_conversion(
    orig_amount: float, currency: str, sgd_amount: float, rate: float
) -> str:
    if currency.upper() == "SGD":
        return f"SGD {sgd_amount:,.2f}"
    return f"{currency} {orig_amount:,.2f} → SGD {sgd_amount:,.2f} (rate: {rate:.4f})"
