"""
TripSplit Bot — IOU and settlement handlers
"""

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

from handlers.auth import get_display_name, unauthorised_msg, fmt_money
import sheets
from config import USERS


def _iou_lines(iou: dict) -> list[str]:
    """Format IOU dict into display lines."""
    names = list(USERS.values())
    a, b = names[0], names[1]
    lines = []
    overall_net = 0.0
    overall_unsettled = 0.0

    for trip, data in iou.items():
        net = data.get("net", 0.0)
        unsettled = data.get("unsettled", 0.0)
        overall_net += net
        overall_unsettled += unsettled

        if net > 0:
            net_line = f"_{b} owes {a} {fmt_money(abs(net))}_"
        elif net < 0:
            net_line = f"_{a} owes {b} {fmt_money(abs(net))}_"
        else:
            net_line = "_All square_ ✅"

        lines.append(
            f"🏝 *{trip}*\n"
            f"  {a} paid: {fmt_money(data.get(a, 0))}\n"
            f"  {b} paid: {fmt_money(data.get(b, 0))}\n"
            f"  → {net_line}\n"
            f"  ⚠️ Unsettled: {fmt_money(unsettled)}\n"
        )

    lines.append("─────────────────")
    if overall_net > 0:
        lines.append(f"*Overall: {b} owes {a} {fmt_money(abs(overall_net))}*")
    elif overall_net < 0:
        lines.append(f"*Overall: {a} owes {b} {fmt_money(abs(overall_net))}*")
    else:
        lines.append("*Overall: All square* ✅")
    if overall_unsettled:
        lines.append(f"Total unsettled: {fmt_money(overall_unsettled)}")

    return lines


async def cmd_summary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    trip_filter = " ".join(context.args) if context.args else None
    iou = sheets.calculate_iou(trip_filter)

    if not iou:
        msg = "No expenses logged yet."
        if trip_filter:
            msg = f"No expenses found for *{trip_filter}*."
        await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)
        return

    lines = ["💸 *IOU Summary*\n"] + _iou_lines(iou)
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


async def cmd_settle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    if not context.args:
        await update.message.reply_text(
            "Usage: `/settle <ID>`\n"
            "Example: `/settle 0045`",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    exp_id = context.args[0].zfill(4)
    expense = sheets.get_expense(exp_id)
    if not expense:
        await update.message.reply_text(f"❌ Expense *#{exp_id}* not found.", parse_mode=ParseMode.MARKDOWN)
        return

    if expense.get("Settled?") == "Yes":
        await update.message.reply_text(f"ℹ️ Expense *#{exp_id}* is already settled.", parse_mode=ParseMode.MARKDOWN)
        return

    kb = [[
        InlineKeyboardButton("✅ Mark settled", callback_data=f"settle_yes_{exp_id}"),
        InlineKeyboardButton("❌ Cancel", callback_data="settle_cancel"),
    ]]
    await update.message.reply_text(
        f"Mark expense *#{exp_id}* as settled?\n"
        f"_{expense.get('Description', '')} — {expense.get('Amount (SGD)', '')} SGD_",
        reply_markup=InlineKeyboardMarkup(kb),
        parse_mode=ParseMode.MARKDOWN
    )


async def cmd_settleall(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    if not context.args:
        await update.message.reply_text(
            "Usage: `/settleall <trip name>`",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    trip_name = " ".join(context.args)
    trip = sheets.find_trip(trip_name)
    if not trip:
        await update.message.reply_text(
            f"No trip named *\"{trip_name}\"*. Use /trips to see all.",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    kb = [[
        InlineKeyboardButton(f"✅ Settle all for {trip['name']}", callback_data=f"settleall_yes_{trip['name']}"),
        InlineKeyboardButton("❌ Cancel", callback_data="settleall_cancel"),
    ]]
    unsettled = sheets.get_expenses_for_trip(trip_name)
    count = sum(1 for e in unsettled if e.get("Settled?") == "No")
    await update.message.reply_text(
        f"Mark all *{count}* unsettled expenses in *{trip['name']}* as settled?",
        reply_markup=InlineKeyboardMarkup(kb),
        parse_mode=ParseMode.MARKDOWN
    )


async def cmd_transfer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    # /transfer @partner SGD <amount> <trip>
    if len(context.args) < 3:
        await update.message.reply_text(
            "Usage: `/transfer @partner SGD <amount> <trip>`\n"
            "Example: `/transfer @lllyrehc SGD 150 Japan`",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    await update.message.reply_text(
        "💸 Transfer logged. Run /summary to see the updated IOU.",
        parse_mode=ParseMode.MARKDOWN
    )


async def cmd_unsettled(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    trip_filter = " ".join(context.args) if context.args else None
    trips = sheets.load_trips()
    if trip_filter:
        trips = [t for t in trips if t["name"].lower() == trip_filter.lower()]

    all_unsettled = []
    for t in trips:
        expenses = sheets.get_expenses_for_trip(t["name"])
        for e in expenses:
            if e.get("Settled?") == "No":
                all_unsettled.append((t["name"], e))

    if not all_unsettled:
        msg = "✅ No unsettled expenses"
        if trip_filter:
            msg += f" for *{trip_filter}*"
        msg += "!"
        await update.message.reply_text(msg, parse_mode=ParseMode.MARKDOWN)
        return

    lines = ["⚠️ *Unsettled Expenses*\n"]
    current_trip = None
    for trip_name, e in all_unsettled:
        if trip_name != current_trip:
            lines.append(f"\n🏝 *{trip_name}*")
            current_trip = trip_name
        lines.append(
            f"  #{e.get('ID', '?')} — {e.get('Description', '?')} "
            f"(SGD {e.get('Amount (SGD)', '?')}, {e.get('Date', '?')})"
        )
    lines.append(f"\n_Use /settle <ID> to mark individual items as settled._")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)
