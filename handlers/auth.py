"""
Shared auth + formatting utilities for all handlers.
"""

from telegram import Update
from config import USERS


def get_display_name(update: Update) -> tuple[str | None, str | None]:
    """
    Returns (username, display_name) for the sender, or (None, None) if not authorised.
    """
    user = update.effective_user
    if not user:
        return None, None
    username = (user.username or "").lower().lstrip("@")
    display = USERS.get(username)
    return username, display


def unauthorised_msg() -> str:
    return (
        "⛔ You're not authorised to use TripSplit Bot.\n"
        "Ask Ryan or Cheryl to add your Telegram username to the bot config."
    )


def fmt_money(amount: float) -> str:
    return f"SGD {amount:,.2f}"


def fmt_date(d) -> str:
    if hasattr(d, "strftime"):
        return d.strftime("%-d %b %Y")
    return str(d)
