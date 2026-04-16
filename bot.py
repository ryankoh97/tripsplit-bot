"""
TripSplit Bot — main entry point
"""

import logging
import os
from telegram import Update, BotCommand, MenuButtonCommands
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, filters, ContextTypes
)

from handlers.trips import (
    cmd_newtrip, cmd_trips, cmd_archivetrip,
    cmd_edittrip, cmd_deletetrip, cmd_deletetrip_confirm
)
from handlers.expenses import cmd_log, cmd_edit_expense, cmd_delete_expense, cmd_view_expense
from handlers.iou import cmd_summary, cmd_settle, cmd_settleall, cmd_transfer, cmd_unsettled
from handlers.reports import cmd_breakdown, cmd_annual, cmd_search, cmd_export, cmd_sheet
from handlers.utils import cmd_start, cmd_help, cmd_status, cmd_whoami, cmd_rate, cmd_categories
from handlers.freetext import handle_freetext
from handlers.callbacks import handle_callback

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

BOT_COMMANDS = [
    # Trips
    BotCommand("newtrip",     "Register a new trip"),
    BotCommand("trips",       "List active & upcoming trips"),
    BotCommand("archivetrip", "Manually archive a trip"),
    BotCommand("edittrip",    "Update trip dates"),
    BotCommand("deletetrip",  "Delete a trip and its expenses"),
    # Expenses
    BotCommand("log",         "Log an expense with explicit fields"),
    BotCommand("edit",        "Edit a logged expense by ID"),
    BotCommand("delete",      "Delete an expense by ID"),
    BotCommand("view",        "View a single expense in detail"),
    # IOU & settlement
    BotCommand("summary",     "Net IOU per trip and overall"),
    BotCommand("settle",      "Mark one expense as settled"),
    BotCommand("settleall",   "Mark all expenses in a trip as settled"),
    BotCommand("transfer",    "Log a lump-sum transfer between partners"),
    BotCommand("unsettled",   "List all unsettled expenses"),
    # Reports
    BotCommand("breakdown",   "Category breakdown for a trip"),
    BotCommand("annual",      "Year-to-date spend across all trips"),
    BotCommand("search",      "Search expenses by keyword"),
    BotCommand("export",      "Generate a shareable trip summary"),
    BotCommand("sheet",       "Get the Google Sheet link"),
    # Utility
    BotCommand("start",       "Welcome message & quick-start"),
    BotCommand("help",        "Help for all or one specific command"),
    BotCommand("status",      "Bot health check"),
    BotCommand("whoami",      "Confirm your user profile"),
    BotCommand("rate",        "Check current SGD exchange rate"),
    BotCommand("categories",  "List all expense categories"),
]


async def post_init(application: Application) -> None:
    """Register commands so they appear in Telegram's menu."""
    await application.bot.set_my_commands(BOT_COMMANDS)
    await application.bot.set_chat_menu_button(menu_button=MenuButtonCommands())
    logger.info("Bot commands registered.")


def main():
    token = os.environ["TELEGRAM_TOKEN"]
    app = (
        Application.builder()
        .token(token)
        .post_init(post_init)
        .build()
    )

    # ── Trip commands ──────────────────────────────────────────────────────
    app.add_handler(CommandHandler("newtrip",     cmd_newtrip))
    app.add_handler(CommandHandler("trips",       cmd_trips))
    app.add_handler(CommandHandler("archivetrip", cmd_archivetrip))
    app.add_handler(CommandHandler("edittrip",    cmd_edittrip))
    app.add_handler(CommandHandler("deletetrip",  cmd_deletetrip))

    # ── Expense commands ───────────────────────────────────────────────────
    app.add_handler(CommandHandler("log",    cmd_log))
    app.add_handler(CommandHandler("edit",   cmd_edit_expense))
    app.add_handler(CommandHandler("delete", cmd_delete_expense))
    app.add_handler(CommandHandler("view",   cmd_view_expense))

    # ── IOU commands ───────────────────────────────────────────────────────
    app.add_handler(CommandHandler("summary",   cmd_summary))
    app.add_handler(CommandHandler("settle",    cmd_settle))
    app.add_handler(CommandHandler("settleall", cmd_settleall))
    app.add_handler(CommandHandler("transfer",  cmd_transfer))
    app.add_handler(CommandHandler("unsettled", cmd_unsettled))

    # ── Report commands ────────────────────────────────────────────────────
    app.add_handler(CommandHandler("breakdown", cmd_breakdown))
    app.add_handler(CommandHandler("annual",    cmd_annual))
    app.add_handler(CommandHandler("search",    cmd_search))
    app.add_handler(CommandHandler("export",    cmd_export))
    app.add_handler(CommandHandler("sheet",     cmd_sheet))

    # ── Utility commands ───────────────────────────────────────────────────
    app.add_handler(CommandHandler("start",      cmd_start))
    app.add_handler(CommandHandler("help",       cmd_help))
    app.add_handler(CommandHandler("status",     cmd_status))
    app.add_handler(CommandHandler("whoami",     cmd_whoami))
    app.add_handler(CommandHandler("rate",       cmd_rate))
    app.add_handler(CommandHandler("categories", cmd_categories))

    # ── Inline keyboard callbacks ──────────────────────────────────────────
    app.add_handler(CallbackQueryHandler(handle_callback))

    # ── Free-text fallback (catches everything else) ───────────────────────
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_freetext))

    logger.info("TripSplit Bot is running.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
