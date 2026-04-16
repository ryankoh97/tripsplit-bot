"""
TripSplit Bot — trip management handlers
"""

import re
from datetime import date

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

from handlers.auth import get_display_name, unauthorised_msg, fmt_date
import sheets
import validation


# ── /newtrip ──────────────────────────────────────────────────────────────────

async def cmd_newtrip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    args = context.args  # everything after /newtrip
    if not args:
        await update.message.reply_text(
            "Usage: `/newtrip <name> <start date> <end date>`\n"
            "Example: `/newtrip Bali 20 Apr 2026 25 Apr 2026`",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    # Try to split into name + start + end
    # Strategy: last two parseable dates are start/end; everything before is the name
    raw = " ".join(args)
    parsed = _extract_name_and_dates(raw)
    if parsed is None:
        await update.message.reply_text(
            "I couldn't find two dates in that message.\n"
            "Format: `/newtrip Bali 20 Apr 2026 25 Apr 2026`",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    name_raw, start_raw, end_raw = parsed

    # Validate name
    name_ok, name, name_err = validation.validate_trip_name(name_raw)
    if not name_ok:
        await update.message.reply_text(f"❌ {name_err}", parse_mode=ParseMode.MARKDOWN)
        return

    # Validate dates
    dates_ok, start, end, dates_err = validation.validate_trip_dates(start_raw, end_raw)
    if not dates_ok:
        # Check if it's the long-trip warning that needs confirmation
        if "are you sure" in dates_err:
            context.user_data["pending_newtrip"] = {"name": name, "start": start_raw, "end": end_raw}
            kb = [[
                InlineKeyboardButton("✅ Yes, that's correct", callback_data="newtrip_confirm"),
                InlineKeyboardButton("❌ Cancel", callback_data="newtrip_cancel"),
            ]]
            await update.message.reply_text(
                f"⚠️ {dates_err}",
                reply_markup=InlineKeyboardMarkup(kb),
                parse_mode=ParseMode.MARKDOWN
            )
        else:
            await update.message.reply_text(f"❌ {dates_err}", parse_mode=ParseMode.MARKDOWN)
        return

    # Check for duplicate
    existing = sheets.find_trip(name)
    if existing:
        await update.message.reply_text(
            f"⚠️ A trip named *{name}* already exists "
            f"({fmt_date(existing['start'])} – {fmt_date(existing['end'])}).\n"
            "Use `/edittrip` to change its dates, or choose a different name.",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    today = date.today()
    status_label = "🟢 Active" if start <= today <= end else "🔵 Upcoming"
    if end < today:
        status_label = "🔴 Archived (trip already ended)"

    sheets.add_trip(name, start, end)
    await update.message.reply_text(
        f"✅ Trip registered!\n\n"
        f"🏝 *{name}*\n"
        f"📅 {fmt_date(start)} – {fmt_date(end)}\n"
        f"Status: {status_label}\n\n"
        "You can now log expenses to this trip.",
        parse_mode=ParseMode.MARKDOWN
    )


def _extract_name_and_dates(raw: str):
    """
    Attempts to find the last two parseable date tokens in the string.
    Returns (name_part, start_str, end_str) or None.
    """
    # Try splitting on common patterns
    # Greedy: try to parse from the end
    tokens = raw.split()
    found_dates = []
    date_spans = []

    # Try multi-token date patterns: "20 Apr 2026", "20/04/2026", "20Apr2026"
    i = len(tokens) - 1
    while i >= 0 and len(found_dates) < 2:
        # 3-token: "20 Apr 2026"
        if i >= 2:
            candidate = " ".join(tokens[i-2:i+1])
            d = validation.parse_date(candidate)
            if d:
                found_dates.insert(0, (d, candidate, i-2, i))
                i -= 3
                continue
        # 2-token: "20Apr" + "2026" (unlikely but try)
        # 1-token: "20/04/2026", "20Apr2026"
        candidate = tokens[i]
        d = validation.parse_date(candidate)
        if d:
            found_dates.insert(0, (d, candidate, i, i))
            i -= 1
            continue
        i -= 1

    if len(found_dates) < 2:
        return None

    (_, start_str, start_begin, _) = found_dates[0]
    (_, end_str, _, end_end) = found_dates[1]

    name_end_idx = found_dates[0][2]  # token index where first date starts
    name_part = " ".join(tokens[:name_end_idx]).strip()
    return name_part, start_str, end_str


# ── /trips ────────────────────────────────────────────────────────────────────

async def cmd_trips(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    trips = sheets.load_trips()
    active   = [t for t in trips if t["status"] == "active"]
    upcoming = [t for t in trips if t["status"] == "upcoming"]

    if not active and not upcoming:
        await update.message.reply_text(
            "No active or upcoming trips. Register one with `/newtrip`!",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    lines = ["🗺 *Your Trips*\n"]
    if active:
        lines.append("🟢 *Active*")
        for t in active:
            expenses = sheets.get_expenses_for_trip(t["name"])
            total = sum(float(e.get("Amount (SGD)", 0) or 0) for e in expenses)
            lines.append(f"  • *{t['name']}*  {fmt_date(t['start'])} – {fmt_date(t['end'])}")
            if total:
                lines.append(f"    💰 SGD {total:,.2f} logged so far")
        lines.append("")

    if upcoming:
        lines.append("🔵 *Upcoming*")
        for t in upcoming:
            lines.append(f"  • *{t['name']}*  {fmt_date(t['start'])} – {fmt_date(t['end'])}")
        lines.append("")

    lines.append("_Archived trips are hidden here but visible in /summary._")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


# ── /archivetrip ──────────────────────────────────────────────────────────────

async def cmd_archivetrip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    if not context.args:
        await update.message.reply_text(
            "Usage: `/archivetrip <trip name>`",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    name = " ".join(context.args)
    trip = sheets.find_trip(name)
    if not trip:
        await update.message.reply_text(
            f"No trip found matching *\"{name}\"*. Use /trips to see all trips.",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    sheets.archive_trip(name)
    await update.message.reply_text(
        f"✅ *{trip['name']}* has been archived.\n"
        "It will no longer appear in /trips but is still visible in /summary.",
        parse_mode=ParseMode.MARKDOWN
    )


# ── /edittrip ─────────────────────────────────────────────────────────────────

async def cmd_edittrip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    await update.message.reply_text(
        "Usage: `/edittrip <name> dates <new start> <new end>`\n"
        "Example: `/edittrip Japan dates 12 Oct 2026 22 Oct 2026`",
        parse_mode=ParseMode.MARKDOWN
    )


# ── /deletetrip ───────────────────────────────────────────────────────────────

async def cmd_deletetrip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    if not context.args:
        await update.message.reply_text(
            "Usage: `/deletetrip <trip name>`",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    name = " ".join(context.args)
    trip = sheets.find_trip(name)
    if not trip:
        await update.message.reply_text(
            f"No trip found matching *\"{name}\"*.",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    expenses = sheets.get_expenses_for_trip(name)
    context.user_data["pending_delete_trip"] = name
    kb = [[
        InlineKeyboardButton("⚠️ Yes, delete everything", callback_data=f"deletetrip_yes"),
        InlineKeyboardButton("❌ Cancel", callback_data="deletetrip_cancel"),
    ]]
    await update.message.reply_text(
        f"⚠️ *Are you sure you want to delete \"{name}\"?*\n"
        f"This will permanently delete the trip and *{len(expenses)} expense(s)*.\n"
        "This cannot be undone.",
        reply_markup=InlineKeyboardMarkup(kb),
        parse_mode=ParseMode.MARKDOWN
    )


async def cmd_deletetrip_confirm(name: str, update: Update):
    import gspread
    # Delete all expenses for trip, then the trip row
    ws_exp = sheets.get_tab("expenses")
    rows = ws_exp.get_all_values()
    to_delete = [i+2 for i, r in enumerate(rows[1:]) if r and r[2].lower() == name.lower()]
    for row_idx in reversed(to_delete):
        ws_exp.delete_rows(row_idx)

    ws_trips = sheets.get_tab("trips")
    trip_rows = ws_trips.get_all_values()
    for i, r in enumerate(trip_rows[1:], start=2):
        if r and r[0].lower() == name.lower():
            ws_trips.delete_rows(i)
            break

    await update.callback_query.edit_message_text(
        f"🗑 Trip *{name}* and all its expenses have been deleted.",
        parse_mode=ParseMode.MARKDOWN
    )
