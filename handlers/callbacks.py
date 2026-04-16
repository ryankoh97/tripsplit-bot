"""
TripSplit Bot — callback query handler (inline keyboard buttons)
"""

from telegram import Update
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

import sheets
from handlers.auth import get_display_name, unauthorised_msg
from handlers.trips import cmd_deletetrip_confirm


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    username, display = get_display_name(update)
    if not display:
        await query.edit_message_text(unauthorised_msg())
        return

    data = query.data

    # ── Expense confirmation ───────────────────────────────────────────────────
    if data == "expense_confirm":
        pending = context.user_data.get("pending_expense")
        if not pending:
            await query.edit_message_text("⚠️ Session expired. Please re-enter the expense.")
            return

        exp_id = sheets.add_expense(pending)

        # If it's a deposit, also log the unsettled remainder
        remainder_id = None
        if pending.get("is_deposit") and pending.get("deposit_remainder", 0) > 0:
            remainder = dict(pending)
            remainder["amount_sgd"] = pending["deposit_remainder"]
            remainder["orig_amount"] = ""
            remainder["settled"] = False
            remainder["notes"] = f"Remainder for #{exp_id} — pay on day"
            remainder_id = sheets.add_expense(remainder)

        msg = f"✅ Expense *#{exp_id}* logged!\n"
        if remainder_id:
            msg += f"📋 Remainder *#{remainder_id}* logged as unsettled (SGD {pending['deposit_remainder']:,.2f}).\n"
        msg += "\nUse /summary to see the IOU tally."

        await query.edit_message_text(msg, parse_mode=ParseMode.MARKDOWN)
        context.user_data.pop("pending_expense", None)

    elif data == "expense_edit":
        await query.edit_message_text(
            "✏️ To edit, please re-enter the expense with corrections.\n"
            "Or use `/log` with explicit flags for full control.",
            parse_mode=ParseMode.MARKDOWN
        )
        context.user_data.pop("pending_expense", None)

    elif data == "expense_cancel":
        await query.edit_message_text("❌ Expense cancelled. Nothing was logged.")
        context.user_data.pop("pending_expense", None)

    # ── Trip deletion confirmation ────────────────────────────────────────────
    elif data == "deletetrip_yes":
        name = context.user_data.get("pending_delete_trip")
        if name:
            await cmd_deletetrip_confirm(name, update)
            context.user_data.pop("pending_delete_trip", None)
        else:
            await query.edit_message_text("⚠️ Session expired.")

    elif data == "deletetrip_cancel":
        await query.edit_message_text("✅ Deletion cancelled.")
        context.user_data.pop("pending_delete_trip", None)

    # ── New trip long-duration confirmation ───────────────────────────────────
    elif data == "newtrip_confirm":
        pending = context.user_data.get("pending_newtrip")
        if pending:
            import validation
            from datetime import date as date_type
            _, start, end, _ = validation.validate_trip_dates(pending["start"], pending["end"])
            sheets.add_trip(pending["name"], start, end)
            await query.edit_message_text(
                f"✅ Trip *{pending['name']}* registered!\n"
                f"📅 {start.strftime('%-d %b %Y')} – {end.strftime('%-d %b %Y')}",
                parse_mode=ParseMode.MARKDOWN
            )
            context.user_data.pop("pending_newtrip", None)
        else:
            await query.edit_message_text("⚠️ Session expired.")

    elif data == "newtrip_cancel":
        await query.edit_message_text("✅ Trip creation cancelled.")
        context.user_data.pop("pending_newtrip", None)

    # ── Settle confirmation ───────────────────────────────────────────────────
    elif data.startswith("settle_yes_"):
        exp_id = data.replace("settle_yes_", "")
        ok = sheets.settle_expense(exp_id)
        if ok:
            await query.edit_message_text(
                f"✅ Expense *#{exp_id}* marked as settled.",
                parse_mode=ParseMode.MARKDOWN
            )
        else:
            await query.edit_message_text(f"❌ Expense #{exp_id} not found.")

    elif data == "settle_cancel":
        await query.edit_message_text("✅ No changes made.")

    elif data.startswith("settleall_yes_"):
        trip = data.replace("settleall_yes_", "")
        count = sheets.settle_all_for_trip(trip)
        await query.edit_message_text(
            f"✅ Marked *{count}* expense(s) as settled for *{trip}*.",
            parse_mode=ParseMode.MARKDOWN
        )

    elif data == "settleall_cancel":
        await query.edit_message_text("✅ No changes made.")

    else:
        await query.edit_message_text(f"⚠️ Unknown action: {data}")
