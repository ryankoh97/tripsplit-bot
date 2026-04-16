"""
TripSplit Bot — utility handlers
"""

from telegram import Update
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

from handlers.auth import get_display_name, unauthorised_msg
import sheets
import fx
from config import CATEGORIES, SHEET_URL


HELP_TEXT = {
    "newtrip":     "`/newtrip <n> <start> <end>`\nRegister a trip. E.g. `/newtrip Bali 20 Apr 2026 25 Apr 2026`",
    "trips":       "`/trips`\nList all active and upcoming trips.",
    "archivetrip": "`/archivetrip <n>`\nManually archive a trip before its end date.",
    "edittrip":    "`/edittrip <n> dates <new start> <new end>`\nUpdate trip dates.",
    "deletetrip":  "`/deletetrip <n>`\nPermanently delete a trip and all its expenses.",
    "log":         "`/log [--flags]`\nLog an expense with explicit flags.\nFlags: `--trip --amount --currency --cat --desc --payer --date --settled --nosplit --rate`",
    "edit":        "`/edit <ID> <field> <value>`\nEdit a field of an existing expense.\nFields: `desc`, `category`, `amount`, `settled`, `notes`",
    "delete":      "`/delete <ID>`\nDelete an expense by ID.",
    "view":        "`/view <ID>`\nView all details of one expense.",
    "summary":     "`/summary [trip]`\nNet IOU per trip and overall. Optional trip filter.",
    "settle":      "`/settle <ID>`\nMark a specific expense as settled.",
    "settleall":   "`/settleall <trip>`\nMark all expenses in a trip as settled.",
    "transfer":    "`/transfer @partner SGD <amount> <trip>`\nLog a bank transfer to zero out a trip's IOU.",
    "unsettled":   "`/unsettled [trip]`\nList all unsettled expenses, optionally filtered.",
    "breakdown":   "`/breakdown <trip>`\nCategory spending breakdown for a trip.",
    "annual":      "`/annual`\nYear-to-date spend across all trips.",
    "search":      "`/search <keyword>`\nSearch expenses by description, category, or trip.",
    "export":      "`/export <trip>`\nGenerate a shareable summary for a trip.",
    "sheet":       "`/sheet`\nGet the Google Sheet link.",
    "start":       "`/start`\nWelcome message and quick-start guide.",
    "help":        "`/help [command]`\nThis help message, or detailed help for one command.",
    "status":      "`/status`\nCheck bot health (Sheets + Claude API connection).",
    "whoami":      "`/whoami`\nConfirm your registered user profile.",
    "rate":        "`/rate <currency>`\nCheck the current SGD exchange rate.",
    "categories":  "`/categories`\nList all expense categories.",
}

QUICK_START = """
*Log an expense* — just message naturally:
  `paid $340 SQ SQ025 10 Oct Japan`
  `partner paid ¥5000 ramen Shinjuku Japan`
  `deposit 50 TeamLab full price 120, 15 Jun Japan`

*Register a trip:*  `/newtrip Bali 20 Apr 2026 25 Apr 2026`
*See your trips:*   `/trips`
*Check the IOU:*    `/summary`
*Unsettled items:*  `/unsettled`
*Google Sheet:*     `/sheet`
*Full help:*        `/help`
"""


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    await update.message.reply_text(
        f"👋 Hey {display}! Welcome to *TripSplit Bot* ✈️\n\n"
        "I track your travel expenses and keep the IOU tally between you and your partner.\n"
        + QUICK_START,
        parse_mode=ParseMode.MARKDOWN
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    if context.args:
        cmd = context.args[0].lstrip("/").lower()
        if cmd in HELP_TEXT:
            await update.message.reply_text(HELP_TEXT[cmd], parse_mode=ParseMode.MARKDOWN)
        else:
            await update.message.reply_text(
                f"No help found for `/{cmd}`. Try `/help` to see all commands.",
                parse_mode=ParseMode.MARKDOWN
            )
        return

    # Full help
    sections = {
        "🏝 Trip Management": ["newtrip", "trips", "archivetrip", "edittrip", "deletetrip"],
        "💸 Expenses": ["log", "edit", "delete", "view"],
        "🤝 IOU & Settlement": ["summary", "settle", "settleall", "transfer", "unsettled"],
        "📊 Reports": ["breakdown", "annual", "search", "export", "sheet"],
        "🔧 Utility": ["start", "help", "status", "whoami", "rate", "categories"],
    }
    lines = ["📖 *TripSplit Bot — All Commands*\n"]
    for section, cmds in sections.items():
        lines.append(f"\n{section}")
        for cmd in cmds:
            # First line of each help entry (the command signature)
            first_line = HELP_TEXT[cmd].split("\n")[0]
            lines.append(f"  {first_line}")
    lines.append("\n_Use `/help <command>` for detailed help on any command._")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    statuses = []

    # Check Sheets
    try:
        sheets.get_sheet()
        statuses.append("✅ Google Sheets: connected")
    except Exception as e:
        statuses.append(f"❌ Google Sheets: {e}")

    # Check FX API
    rate = fx.get_sgd_rate("USD")
    if rate:
        statuses.append(f"✅ FX API: live (USD → SGD: {rate:.4f})")
    else:
        statuses.append("⚠️ FX API: unavailable (will affect currency conversion)")

    # Check Claude API
    try:
        import anthropic, os
        client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=10,
            messages=[{"role": "user", "content": "ping"}]
        )
        statuses.append("✅ Claude API: connected")
    except Exception as e:
        statuses.append(f"❌ Claude API: {e}")

    await update.message.reply_text(
        "🔧 *Bot Status*\n\n" + "\n".join(statuses),
        parse_mode=ParseMode.MARKDOWN
    )


async def cmd_whoami(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    await update.message.reply_text(
        f"👤 You are logged in as *{display}* (@{username}).",
        parse_mode=ParseMode.MARKDOWN
    )


async def cmd_rate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    if not context.args:
        await update.message.reply_text(
            "Usage: `/rate <currency>`\nExample: `/rate JPY`",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    ccy = context.args[0].upper()
    rate = fx.get_sgd_rate(ccy)
    if rate:
        await update.message.reply_text(
            f"💱 *{ccy} → SGD*\n1 {ccy} = SGD {rate:.4f}",
            parse_mode=ParseMode.MARKDOWN
        )
    else:
        await update.message.reply_text(
            f"⚠️ Couldn't fetch the rate for *{ccy}*. "
            "Check the currency code and try again.",
            parse_mode=ParseMode.MARKDOWN
        )


async def cmd_categories(update: Update, context: ContextTypes.DEFAULT_TYPE):
    username, display = get_display_name(update)
    if not display:
        await update.message.reply_text(unauthorised_msg())
        return

    lines = ["🗂 *Expense Categories*\n"]
    icons = {
        "Flight": "✈️", "Accommodation": "🏨", "Food & Drink": "🍜",
        "Activity": "🎡", "Transport": "🚕", "Shopping": "🛍",
        "Insurance": "🛡", "Visa / Admin": "📄", "Misc": "📦"
    }
    for cat in CATEGORIES:
        icon = icons.get(cat, "•")
        lines.append(f"{icon} *{cat}*")
    lines.append("\n_Claude will auto-detect the category from your message._")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)
