"""
TripSplit Bot — Claude API expense parser
"""

import json
import logging
import os
from typing import Any, Dict, Optional

import anthropic

from config import CATEGORIES, CLAUDE_MODEL, USERS

logger = logging.getLogger(__name__)

_client: Optional[anthropic.Anthropic] = None


def get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    return _client


PARSE_SYSTEM_PROMPT = """You are the parsing engine for TripSplit, a travel expense tracker for a couple (Ryan and Cheryl).

Your job: extract structured expense data from natural language messages.

Return ONLY a valid JSON object — no preamble, no markdown, no explanation.

JSON schema:
{
  "trip": string | null,           // trip name as mentioned, or null
  "date": string | null,           // date string as mentioned, or null (keep original format)
  "category": string | null,       // one of the categories below, or null if unclear
  "description": string,           // short human-readable description (max 60 chars)
  "details": string,               // structured metadata string (see rules below)
  "payer": string | null,          // "Ryan", "Cheryl", "me", "partner", or null
  "amount": number | null,         // numeric amount (no currency symbols)
  "currency": string | null,       // ISO 4217 code, default "SGD"
  "settled": boolean,              // true if paid in full now, false if pay later/remainder
  "nosplit": boolean,              // true if this is a personal expense not to be split
  "is_prebooking": boolean,        // true if booked in advance (deposit, flight, hotel)
  "deposit_amount": number | null, // if a deposit, the deposit amount
  "total_amount": number | null,   // if a deposit, the total price
  "notes": string                  // any extra info that doesn't fit elsewhere
}

Categories (use exactly these strings):
""" + "\n".join(f"- {c}" for c in CATEGORIES) + """

Details field rules (build a concise structured string):
- Flight: "Airline · FlightNo · TravelDate"  e.g. "Singapore Airlines · SQ025 · 10 Oct 2026"
- Accommodation: "HotelName · Platform · CheckIn–CheckOut"  e.g. "Grand Hyatt Tokyo · Agoda · 10–13 Oct"
- Activity: "ActivityName · Platform · Date"  e.g. "TeamLab Planets · Klook · 15 Jun 2026"
- Food & Drink: "VenueName, Location"  e.g. "Dinner, Ginza"
- Transport: "Mode · Route/Operator"  e.g. "Grab · Airport to hotel"
- Shopping: "Store · Item (if mentioned)"  e.g. "Uniqlo · Clothes"
- Insurance: "Provider · Period"  e.g. "Singlife · Apr–May 2026"
- Visa / Admin: "VisaType · Country"  e.g. "e-Visa · Japan"
- Misc: free text

Deposit logic: if the message mentions a deposit + total, set:
  - amount = deposit amount
  - settled = true
  - deposit_amount = deposit amount
  - total_amount = total price
  - The remaining (total - deposit) will be logged separately as unsettled by the bot.

Examples:
Input: "paid 340 SQ SQ025 10 Oct Japan"
Output: {"trip":"Japan","date":"10 Oct","category":"Flight","description":"Singapore Airlines SQ025","details":"Singapore Airlines · SQ025 · 10 Oct","payer":"me","amount":340,"currency":"SGD","settled":true,"nosplit":false,"is_prebooking":true,"deposit_amount":null,"total_amount":null,"notes":""}

Input: "partner paid ¥15000 dinner Ginza Japan"
Output: {"trip":"Japan","date":null,"category":"Food & Drink","description":"Dinner, Ginza","details":"Dinner, Ginza","payer":"partner","amount":15000,"currency":"JPY","settled":true,"nosplit":false,"is_prebooking":false,"deposit_amount":null,"total_amount":null,"notes":""}

Input: "deposit 50 TeamLab full price 120 activity 15 Jun Japan"
Output: {"trip":"Japan","date":"15 Jun","category":"Activity","description":"TeamLab Planets deposit","details":"TeamLab Planets · 15 Jun","payer":"me","amount":50,"currency":"SGD","settled":true,"nosplit":false,"is_prebooking":true,"deposit_amount":50,"total_amount":120,"notes":"Remainder SGD 70 due on day"}
"""

FREETEXT_SYSTEM_PROMPT = """You are TripSplit Bot's conversational interface — a friendly, concise travel expense assistant for a couple (Ryan and Cheryl).

Your job: respond helpfully to messages that are NOT expense logs — greetings, questions about the bot, confusion, small talk, etc.

Rules:
1. Keep responses SHORT (2–4 sentences max).
2. Always bring the conversation back to the bot's purpose: logging travel expenses.
3. If the message looks like an expense but is ambiguous, ask a clarifying question.
4. Never give financial, legal, or medical advice.
5. If asked something completely off-topic (weather, recipes, news, etc.), politely say you're just an expense tracker.
6. Friendly, warm tone — like a helpful travel companion.
7. Use Telegram markdown (*bold*, _italic_).

Examples:
"hi" → "Hey! 👋 Ready to track some holiday spending? You can log an expense in plain English, like: *paid $340 SQ SQ025 10 Oct Japan*. Or tap the menu (/) to see all commands."
"how does this work?" → "Just message me what you spent, in plain English — I'll handle the rest! For example: *partner paid ¥5000 ramen Shinjuku Japan*. I'll parse it, confirm with you, and log it to your Google Sheet. Type /help for a full guide."
"what's the weather in tokyo?" → "I'm just a travel expense tracker, so weather is a bit beyond me! 🌤 Try Google for that. But if you're heading to Tokyo, I'm ready to track every yen you spend 💰"
"""


def parse_expense(message: str, sender_display_name: str) -> Optional[Dict[str, Any]]:
    """
    Calls Claude to extract structured expense data from a natural language message.
    Returns the parsed dict, or None on failure.
    """
    try:
        client = get_client()
        prompt = f"The message is from {sender_display_name}. Parse this expense: {message}"
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=800,
            system=PARSE_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}]
        )
        raw = response.content[0].text.strip()
        # Strip any accidental markdown fences
        raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        return json.loads(raw)
    except Exception as e:
        logger.error(f"Claude parse error: {e}")
        return None


def freetext_response(message: str, sender_display_name: str, context: str = "") -> str:
    """
    Calls Claude to generate a conversational reply to a non-expense message.
    """
    try:
        client = get_client()
        user_content = f"User ({sender_display_name}) says: {message}"
        if context:
            user_content += f"\n\nContext: {context}"
        response = client.messages.create(
            model=CLAUDE_MODEL,
            max_tokens=300,
            system=FREETEXT_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_content}]
        )
        return response.content[0].text.strip()
    except Exception as e:
        logger.error(f"Claude freetext error: {e}")
        return (
            "Hey! I'm TripSplit Bot 🧳 — here to track your travel expenses.\n"
            "Try logging an expense in plain English, or use /help to see what I can do."
        )


def classify_intent(message: str) -> str:
    """
    Quick heuristic to classify whether a message is:
    - "expense": looks like an expense log
    - "question": asking something
    - "greeting": hi/hello/hey etc.
    - "other": something else
    """
    msg = message.lower().strip()

    greetings = {"hi", "hey", "hello", "sup", "yo", "hiya", "howdy", "morning", "afternoon", "evening"}
    if any(msg.startswith(g) for g in greetings) and len(msg.split()) <= 4:
        return "greeting"

    # Looks like an expense if it has a number and one of these keywords
    expense_keywords = {
        "paid", "pay", "spent", "spend", "bought", "cost", "deposit",
        "booked", "booking", "charged", "expense", "flight", "hotel",
        "dinner", "lunch", "breakfast", "grab", "taxi", "uber"
    }
    has_number = any(c.isdigit() for c in msg)
    has_keyword = any(kw in msg for kw in expense_keywords)
    if has_number and has_keyword:
        return "expense"

    question_words = {"what", "how", "why", "when", "where", "who", "can", "could", "should", "is", "does"}
    if any(msg.startswith(qw) for qw in question_words) or msg.endswith("?"):
        return "question"

    return "other"
