"""
TripSplit Bot — expense command handlers
"""

from datetime import date

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

from handlers.auth import get_display_name, unauthorised_msg, fmt_money
import sheets
import validation
import fx
from config import COL_SETTLED, COL_DESCRIPTION, COL_CATEGORY, COL_AMOUNT_SGD, COL_NOTES


async def cmd_log(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /log --trip Japan --amount 340 --currency SGD --cat flight
         --desc "SQ025" --payer me --date 10Oct2026 --settled yes
    """
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    if not context.args:
        await update.message.reply_text(
            "*Usage:* `/log [--flags]`\n\n"
            "Flags (all optional if inferable):\n"
            "`--trip`      Trip name\n"
            "`--amount`    Amount\n"
            "`--currency`  Currency code (default SGD)\n"
            "`--cat`       Category\n"
            "`--desc`      Description\n"
            "`--payer`     me / partner / Ryan / Cheryl\n"
            "`--date`      Date of expense\n"
            "`--settled`   yes / no\n"
            "`--nosplit`   Include to exclude from IOU\n"
            "`--rate`      Manual FX rate\n\n"
            "Tip: plain English usually works better:\n"
            "_paid $340 SQ SQ025 10 Oct Japan_",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    # Parse flags from args
    raw = " ".join(context.args)
    flags = _parse_flags(raw)

    errors = []
    amount_ok, amount, amount_err = validation.validate_amount(flags.get("amount", ""))
    if not amount_ok:
        errors.append(amount_err)

    ccy_ok, currency, ccy_err = validation.validate_currency(flags.get("currency", "SGD"))
    if ccy_err:
        errors.append(ccy_err)
    currency = currency or "SGD"

    payer_ok, payer, payer_err = validation.validate_payer(flags.get("payer", "me"), username)
    if not payer_ok:
        errors.append(payer_err)

    trip_name = flags.get("trip")
    if trip_name:
        trip = sheets.find_trip(trip_name)
        if not trip:
            errors.append(f"No trip named *\"{trip_name}\"*. Use /trips to see all trips.")
    else:
        active = [t for t in sheets.load_trips() if t["status"] in ("active", "upcoming")]
        if len(active) == 1:
            trip = active[0]
            trip_name = trip["name"]
        else:
            errors.append("Please specify a trip with `--trip <name>`.")
            trip = None

    manual_rate = None
    if flags.get("rate"):
        try:
            manual_rate = float(flags["rate"])
        except ValueError:
            errors.append("Invalid `--rate` value. Must be a number, e.g. `--rate 110.5`.")

    sgd_amount, fx_rate, fx_err = None, None, None
    if amount_ok and currency:
        sgd_amount, fx_rate, fx_err = fx.convert_to_sgd(amount, currency, manual_rate)
        if fx_err:
            errors.append(fx_err)

    if errors:
        err_text = "❌ *Issues found:*\n" + "\n".join(f"• {e}" for e in errors)
        await update.message.reply_text(err_text, parse_mode=ParseMode.MARKDOWN)
        return

    settled = flags.get("settled", "yes").lower() not in ("no", "false", "n")
    nosplit = "nosplit" in flags

    expense = {
        "trip": trip_name,
        "date": flags.get("date", date.today().isoformat()),
        "category": flags.get("cat", "Misc"),
        "description": flags.get("desc", ""),
        "details": flags.get("details", ""),
        "payer": payer,
        "amount_sgd": sgd_amount,
        "orig_amount": amount if currency != "SGD" else "",
        "orig_currency": currency,
        "fx_rate": fx_rate if currency != "SGD" else "",
        "settled": settled,
        "nosplit": nosplit,
        "notes": flags.get("notes", ""),
    }

    exp_id = sheets.add_expense(expense)
    await update.message.reply_text(
        f"✅ Expense *#{exp_id}* logged!\n"
        f"💰 {fx.format_conversion(amount, currency, sgd_amount, fx_rate)}\n"
        f"🏝 {trip_name}  •  📝 {expense['description'] or '(no description)'}",
        parse_mode=ParseMode.MARKDOWN
    )


def _parse_flags(raw: str) -> dict:
    """Parse --flag value pairs from a string."""
    import re
    flags = {}
    pattern = re.finditer(r'--(\w+)\s+(?:"([^"]+)"|(\S+))', raw)
    for m in pattern:
        key = m.group(1).lower()
        val = m.group(2) or m.group(3)
        flags[key] = val
    if "--nosplit" in raw:
        flags["nosplit"] = True
    return flags


async def cmd_edit_expense(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    # /edit <ID> <field> <value>
    if not context.args or len(context.args) < 3:
        await update.message.reply_text(
            "Usage: `/edit <ID> <field> <new value>`\n"
            "Fields: `desc`, `category`, `amount`, `date`, `payer`, `settled`, `notes`\n"
            "Example: `/edit 0042 desc Singapore Airlines SQ026`",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    exp_id = context.args[0].zfill(4)
    field  = context.args[1].lower()
    value  = " ".join(context.args[2:])

    expense = sheets.get_expense(exp_id)
    if not expense:
        await update.message.reply_text(f"❌ Expense *#{exp_id}* not found.", parse_mode=ParseMode.MARKDOWN)
        return

    field_map = {
        "desc":        (COL_DESCRIPTION, value),
        "description": (COL_DESCRIPTION, value),
        "category":    (COL_CATEGORY, value),
        "cat":         (COL_CATEGORY, value),
        "settled":     (COL_SETTLED, "Yes" if value.lower() in ("yes","y","true") else "No"),
        "notes":       (COL_NOTES, value),
    }

    if field == "amount":
        ok, amt, err = validation.validate_amount(value)
        if not ok:
            await update.message.reply_text(f"❌ {err}", parse_mode=ParseMode.MARKDOWN)
            return
        sheets.update_expense_field(exp_id, COL_AMOUNT_SGD, str(amt))
        await update.message.reply_text(f"✅ Expense *#{exp_id}* updated: amount → SGD {amt:,.2f}", parse_mode=ParseMode.MARKDOWN)
        return

    if field in field_map:
        col, val = field_map[field]
        sheets.update_expense_field(exp_id, col, val)
        await update.message.reply_text(
            f"✅ Expense *#{exp_id}* updated: `{field}` → `{val}`",
            parse_mode=ParseMode.MARKDOWN
        )
    else:
        await update.message.reply_text(
            f"❌ Unknown field *\"{field}\"*.\n"
            "Valid fields: `desc`, `category`, `amount`, `settled`, `notes`",
            parse_mode=ParseMode.MARKDOWN
        )


async def cmd_delete_expense(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    if not context.args:
        await update.message.reply_text("Usage: `/delete <ID>`", parse_mode=ParseMode.MARKDOWN)
        return

    exp_id = context.args[0].zfill(4)
    expense = sheets.get_expense(exp_id)
    if not expense:
        await update.message.reply_text(f"❌ Expense *#{exp_id}* not found.", parse_mode=ParseMode.MARKDOWN)
        return

    kb = [[
        InlineKeyboardButton("🗑 Yes, delete it", callback_data=f"expense_delete_{exp_id}"),
        InlineKeyboardButton("❌ Cancel", callback_data="expense_delete_cancel"),
    ]]
    desc = expense.get("Description", "(no description)")
    await update.message.reply_text(
        f"Delete expense *#{exp_id}*: {desc}?\nThis cannot be undone.",
        reply_markup=InlineKeyboardMarkup(kb),
        parse_mode=ParseMode.MARKDOWN
    )


async def cmd_view_expense(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    if not context.args:
        await update.message.reply_text("Usage: `/view <ID>`", parse_mode=ParseMode.MARKDOWN)
        return

    exp_id = context.args[0].zfill(4)
    expense = sheets.get_expense(exp_id)
    if not expense:
        await update.message.reply_text(f"❌ Expense *#{exp_id}* not found.", parse_mode=ParseMode.MARKDOWN)
        return

    lines = [f"📋 *Expense #{exp_id}*\n"]
    for k, v in expense.items():
        if v:
            lines.append(f"*{k}:* {v}")

    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)
