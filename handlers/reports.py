"""
TripSplit Bot — reporting handlers
"""

from telegram import Update
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

from handlers.auth import get_display_name, unauthorised_msg, fmt_money
import sheets
from config import SHEET_URL, CATEGORIES


async def cmd_breakdown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    if not context.args:
        await update.message.reply_text("Usage: `/breakdown <trip name>`", parse_mode=ParseMode.MARKDOWN)
        return

    trip_name = " ".join(context.args)
    expenses = sheets.get_expenses_for_trip(trip_name)
    if not expenses:
        await update.message.reply_text(
            f"No expenses found for *{trip_name}*.",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    totals: dict[str, float] = {}
    grand_total = 0.0
    for e in expenses:
        cat = e.get("Category", "Misc")
        try:
            amt = float(e.get("Amount (SGD)", 0))
        except ValueError:
            amt = 0.0
        totals[cat] = totals.get(cat, 0.0) + amt
        grand_total += amt

    lines = [f"📊 *{trip_name} — Category Breakdown*\n"]
    for cat in CATEGORIES:
        if cat in totals:
            pct = totals[cat] / grand_total * 100 if grand_total else 0
            bar = "█" * int(pct / 5)
            lines.append(f"*{cat}*: {fmt_money(totals[cat])} ({pct:.0f}%) {bar}")

    lines.append(f"\n*Total: {fmt_money(grand_total)}*")
    lines.append(f"Per person (est.): *{fmt_money(grand_total / 2)}*")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


async def cmd_annual(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    trips = sheets.load_trips()
    if not trips:
        await update.message.reply_text("No trips registered yet.", parse_mode=ParseMode.MARKDOWN)
        return

    lines = ["📅 *Year-to-Date Overview*\n"]
    grand_total = 0.0

    for t in trips:
        expenses = sheets.get_expenses_for_trip(t["name"])
        total = sum(
            float(e.get("Amount (SGD)", 0) or 0)
            for e in expenses
        )
        grand_total += total
        status_icon = {"active": "🟢", "upcoming": "🔵", "archived": "⚫"}.get(t["status"], "")
        lines.append(f"{status_icon} *{t['name']}*: {fmt_money(total)}")

    lines.append(f"\n*Grand total: {fmt_money(grand_total)}*")
    lines.append(f"Per person: *{fmt_money(grand_total / 2)}*")
    lines.append(f"\n_Full breakdown with charts: /sheet_")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


async def cmd_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    if not context.args:
        await update.message.reply_text("Usage: `/search <keyword>`", parse_mode=ParseMode.MARKDOWN)
        return

    keyword = " ".join(context.args).lower()
    all_trips = sheets.load_trips()
    results = []

    for t in all_trips:
        expenses = sheets.get_expenses_for_trip(t["name"])
        for e in expenses:
            searchable = " ".join([
                e.get("Description", ""), e.get("Category", ""),
                e.get("Trip", ""), e.get("Details", "")
            ]).lower()
            if keyword in searchable:
                results.append(e)

    if not results:
        await update.message.reply_text(
            f"No expenses found matching *\"{keyword}\"*.",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    lines = [f"🔍 *Search results for \"{keyword}\"* ({len(results)} found)\n"]
    for e in results[:15]:  # cap at 15
        lines.append(
            f"#{e.get('ID','?')} — *{e.get('Trip','?')}* — "
            f"{e.get('Description','?')} — SGD {e.get('Amount (SGD)','?')}"
        )
    if len(results) > 15:
        lines.append(f"_…and {len(results)-15} more. See the full sheet: /sheet_")

    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


async def cmd_export(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    if not context.args:
        await update.message.reply_text("Usage: `/export <trip name>`", parse_mode=ParseMode.MARKDOWN)
        return

    trip_name = " ".join(context.args)
    expenses = sheets.get_expenses_for_trip(trip_name)
    trip = sheets.find_trip(trip_name)

    if not expenses or not trip:
        await update.message.reply_text(
            f"No data found for *{trip_name}*.",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    total = sum(float(e.get("Amount (SGD)", 0) or 0) for e in expenses)
    from handlers.iou import _iou_lines
    iou = sheets.calculate_iou(trip_name)

    from handlers.auth import fmt_date
    lines = [
        f"✈️ *{trip['name']} — Expense Summary*",
        f"📅 {fmt_date(trip['start'])} – {fmt_date(trip['end'])}",
        f"💰 Total: {fmt_money(total)}  |  Per person: {fmt_money(total/2)}",
        "",
        "📋 *All expenses:*",
    ]
    for e in expenses:
        settled = "✔" if e.get("Settled?") == "Yes" else "⚠️"
        lines.append(
            f"{settled} #{e.get('ID','?')} {e.get('Date','')} — "
            f"{e.get('Description','?')} — SGD {e.get('Amount (SGD)','?')} ({e.get('Paid by','?')})"
        )

    if iou:
        lines += ["", "💸 *IOU:*"] + _iou_lines(iou)

    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


async def cmd_sheet(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    if not SHEET_URL:
        await update.message.reply_text("⚠️ Google Sheet ID not configured.")
        return

    await update.message.reply_text(
        f"📊 [Open TripSplit Google Sheet]({SHEET_URL})",
        parse_mode=ParseMode.MARKDOWN
    )
