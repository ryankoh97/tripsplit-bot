"""
TripSplit Bot — free-text message handler

Handles all non-command messages. Tries to:
1. Parse as an expense if it looks like one
2. Respond conversationally otherwise
"""

from datetime import date

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

from handlers.auth import get_display_name, unauthorised_msg, fmt_money, fmt_date
import claude_api
import validation
import sheets
import fx
from config import CATEGORIES


async def handle_freetext(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    msg = update.message.text.strip()
    intent = claude_api.classify_intent(msg)

    if intent == "expense":
        await _handle_expense_attempt(update, context, msg, username, display)
    else:
        # Greetings, questions, off-topic — respond conversationally
        active_trips = [t["name"] for t in sheets.load_trips() if t["status"] in ("active", "upcoming")]
        context_str = f"Active/upcoming trips: {', '.join(active_trips)}" if active_trips else "No active trips yet."
        reply = claude_api.freetext_response(msg, display, context_str)
        await update.message.reply_text(reply, parse_mode=ParseMode.MARKDOWN)


async def _handle_expense_attempt(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    msg: str,
    username: str,
    display: str,
):
    """Parse the message as an expense, validate, and present a confirmation card."""

    await update.message.reply_text("_Parsing your expense…_", parse_mode=ParseMode.MARKDOWN)

    parsed = claude_api.parse_expense(msg, display)
    if parsed is None:
        await update.message.reply_text(
            "😕 I couldn't parse that expense. Try being a bit more explicit:\n"
            "_paid $340 SQ SQ025 10 Oct Japan_\n\n"
            "Or use /log with explicit flags.",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    errors = []

    # ── Amount ────────────────────────────────────────────────────────────────
    amount_ok, amount, amount_err = validation.validate_amount(
        str(parsed.get("amount", "")) if parsed.get("amount") is not None else ""
    )
    if not amount_ok:
        errors.append(amount_err)

    # ── Currency ──────────────────────────────────────────────────────────────
    ccy_ok, currency, ccy_err = validation.validate_currency(parsed.get("currency", "SGD"))
    if not ccy_err:
        currency = currency or "SGD"
    else:
        errors.append(ccy_err)
        currency = "SGD"

    # ── FX conversion ─────────────────────────────────────────────────────────
    sgd_amount, fx_rate, fx_err = None, None, None
    if amount_ok and currency:
        sgd_amount, fx_rate, fx_err = fx.convert_to_sgd(amount, currency)
        if fx_err:
            errors.append(fx_err)

    # ── Payer ─────────────────────────────────────────────────────────────────
    payer_ok, payer, payer_err = validation.validate_payer(
        parsed.get("payer", "me"), username
    )
    if not payer_ok:
        errors.append(payer_err)

    # ── Trip ──────────────────────────────────────────────────────────────────
    trip_name = parsed.get("trip")
    trip = None
    if trip_name:
        trip = sheets.find_trip(trip_name)
        if not trip:
            # Try fuzzy match
            all_trips = sheets.load_trips()
            matches = [t for t in all_trips if trip_name.lower() in t["name"].lower()]
            if len(matches) == 1:
                trip = matches[0]
                trip_name = trip["name"]
            elif len(matches) > 1:
                errors.append(
                    f"Multiple trips match *\"{trip_name}\"*: "
                    + ", ".join(f"*{t['name']}*" for t in matches)
                    + ". Please be more specific."
                )
            else:
                # No match — try auto-detect from active trips
                active = [t for t in all_trips if t["status"] in ("active", "upcoming")]
                if len(active) == 1:
                    trip = active[0]
                    trip_name = trip["name"]
                else:
                    errors.append(
                        f"No trip found matching *\"{trip_name}\"*. "
                        "Use /trips to see registered trips."
                    )
    else:
        # Auto-detect
        active = [t for t in sheets.load_trips() if t["status"] in ("active", "upcoming")]
        if len(active) == 1:
            trip = active[0]
            trip_name = trip["name"]
        elif len(active) > 1:
            errors.append(
                "Multiple active trips — which one is this for? "
                + ", ".join(f"*{t['name']}*" for t in active)
            )

    # ── Expense date ──────────────────────────────────────────────────────────
    expense_date = None
    date_raw = parsed.get("date")
    if date_raw and trip:
        is_prebooking = parsed.get("is_prebooking", False)
        date_ok, expense_date, date_err = validation.validate_expense_date(
            date_raw, trip["start"], trip["end"], is_prebooking
        )
        if not date_ok:
            errors.append(date_err)
    elif not date_raw:
        expense_date = date.today()  # default to today

    # ── Category ─────────────────────────────────────────────────────────────
    category = parsed.get("category")
    if not category:
        category = "Misc"

    # ── Description gibberish check ───────────────────────────────────────────
    desc = parsed.get("description", "").strip()
    if validation.is_gibberish(desc):
        errors.append(
            f"Description *\"{desc}\"* looks odd. "
            "Please describe the expense clearly, e.g. *Singapore Airlines SQ025*."
        )

    # ── If there are errors, report them all at once ──────────────────────────
    if errors:
        error_text = "❌ *I found some issues with your expense:*\n\n"
        for e in errors:
            error_text += f"• {e}\n"
        error_text += "\nPlease correct and try again, or use /log with explicit flags."
        await update.message.reply_text(error_text, parse_mode=ParseMode.MARKDOWN)
        return

    # ── Build confirmation card ───────────────────────────────────────────────
    is_deposit = parsed.get("deposit_amount") is not None and parsed.get("total_amount") is not None
    settled = parsed.get("settled", True)
    nosplit = parsed.get("nosplit", False)

    amount_display = fx.format_conversion(amount, currency, sgd_amount, fx_rate)
    date_display = expense_date.strftime("%-d %b %Y") if expense_date else "Today"

    card = (
        f"✅ *Got it — please confirm:*\n\n"
        f"🏝 Trip:       *{trip_name}*\n"
        f"🗂 Category:   *{category}*\n"
        f"📝 Desc:       {desc}\n"
        f"📋 Details:    {parsed.get('details', '—')}\n"
        f"💰 Amount:     {amount_display}\n"
        f"👤 Paid by:    *{payer}*\n"
        f"📅 Date:       {date_display}\n"
        f"✔️ Settled:    {'Yes' if settled else 'No — to pay later'}\n"
    )
    if nosplit:
        card += "🚫 No-split:   This won't affect the IOU tally\n"
    if is_deposit:
        remainder = round(parsed["total_amount"] - parsed["deposit_amount"], 2)
        card += (
            f"\n⚠️ *Deposit detected!* I'll log two entries:\n"
            f"  #{1}: SGD {sgd_amount:,.2f} — deposit (settled)\n"
            f"  #{2}: SGD {remainder:,.2f} — remainder (unsettled, pay on day)\n"
        )
    if parsed.get("notes"):
        card += f"📌 Notes:      {parsed['notes']}\n"

    # Store pending expense in user_data for callback
    context.user_data["pending_expense"] = {
        "trip": trip_name,
        "date": expense_date.isoformat() if expense_date else date.today().isoformat(),
        "category": category,
        "description": desc,
        "details": parsed.get("details", ""),
        "payer": payer,
        "amount_sgd": sgd_amount,
        "orig_amount": amount if currency != "SGD" else "",
        "orig_currency": currency,
        "fx_rate": fx_rate if currency != "SGD" else "",
        "settled": settled,
        "nosplit": nosplit,
        "notes": parsed.get("notes", ""),
        "is_deposit": is_deposit,
        "deposit_remainder": round(parsed.get("total_amount", 0) - parsed.get("deposit_amount", 0), 2) if is_deposit else 0,
    }

    kb = [
        [
            InlineKeyboardButton("✅ Confirm", callback_data="expense_confirm"),
            InlineKeyboardButton("✏️ Edit", callback_data="expense_edit"),
            InlineKeyboardButton("❌ Cancel", callback_data="expense_cancel"),
        ]
    ]
    await update.message.reply_text(
        card,
        reply_markup=InlineKeyboardMarkup(kb),
        parse_mode=ParseMode.MARKDOWN
    )
