"""
TripSplit Bot — Google Sheets client
"""

import json
import os
import logging
from datetime import date
from typing import Any, Dict, List, Optional

import gspread
from google.oauth2.service_account import Credentials

from config import SHEET_ID, SHEET_TABS, TRIP_COL_STATUS, TRIP_COL_START, TRIP_COL_END, TRIP_COL_NAME

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

_client: Optional[gspread.Client] = None
_sheet: Optional[gspread.Spreadsheet] = None


def get_sheet() -> gspread.Spreadsheet:
    global _client, _sheet
    if _sheet is not None:
        return _sheet

    creds_raw = os.environ.get("GOOGLE_CREDS_JSON", "")
    if not creds_raw:
        raise RuntimeError("GOOGLE_CREDS_JSON environment variable not set.")

    creds_dict = json.loads(creds_raw)
    creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
    _client = gspread.authorize(creds)
    _sheet = _client.open_by_key(SHEET_ID)
    return _sheet


def get_tab(tab_key: str) -> gspread.Worksheet:
    return get_sheet().worksheet(SHEET_TABS[tab_key])


# ── Trips ──────────────────────────────────────────────────────────────────────

def load_trips() -> List[Dict]:
    """
    Returns all trips as a list of dicts, with status auto-calculated.
    """
    ws = get_tab("trips")
    rows = ws.get_all_values()
    if len(rows) <= 1:
        return []

    today = date.today()
    trips = []
    for row in rows[1:]:  # skip header
        if not row or not row[0]:
            continue
        try:
            start = date.fromisoformat(row[TRIP_COL_START])
            end   = date.fromisoformat(row[TRIP_COL_END])
        except (ValueError, IndexError):
            continue

        if end < today:
            status = "archived"
        elif start <= today <= end:
            status = "active"
        else:
            status = "upcoming"

        trips.append({
            "name":   row[TRIP_COL_NAME],
            "start":  start,
            "end":    end,
            "status": status,
            "notes":  row[4] if len(row) > 4 else "",
            "row_index": rows.index(row) + 1,  # 1-based for Sheets API
        })
    return trips


def find_trip(name: str) -> Optional[Dict]:
    """Case-insensitive trip lookup."""
    for t in load_trips():
        if t["name"].lower() == name.lower():
            return t
    return None


def add_trip(name: str, start: date, end: date, notes: str = "") -> None:
    ws = get_tab("trips")
    ws.append_row([
        name,
        start.isoformat(),
        end.isoformat(),
        "upcoming" if start > date.today() else "active",
        notes,
    ])


def archive_trip(name: str) -> bool:
    ws = get_tab("trips")
    rows = ws.get_all_values()
    for i, row in enumerate(rows[1:], start=2):
        if row and row[0].lower() == name.lower():
            ws.update_cell(i, TRIP_COL_STATUS + 1, "archived")
            return True
    return False


# ── Expenses ───────────────────────────────────────────────────────────────────

def next_expense_id() -> str:
    ws = get_tab("expenses")
    rows = ws.get_all_values()
    # Find max existing ID
    max_id = 0
    for row in rows[1:]:
        if row and row[0]:
            try:
                max_id = max(max_id, int(row[0]))
            except ValueError:
                pass
    return str(max_id + 1).zfill(4)


def add_expense(expense: Dict) -> str:
    """Appends an expense row and returns the assigned ID."""
    ws = get_tab("expenses")
    exp_id = next_expense_id()
    ws.append_row([
        exp_id,
        expense.get("date", ""),
        expense.get("trip", ""),
        expense.get("category", ""),
        expense.get("description", ""),
        expense.get("details", ""),
        expense.get("payer", ""),
        expense.get("amount_sgd", 0),
        expense.get("orig_amount", ""),
        expense.get("orig_currency", "SGD"),
        expense.get("fx_rate", ""),
        "Yes" if expense.get("settled", True) else "No",
        "Yes" if expense.get("nosplit", False) else "No",
        expense.get("notes", ""),
    ])
    return exp_id


def get_expense(exp_id: str) -> Optional[Dict]:
    ws = get_tab("expenses")
    rows = ws.get_all_values()
    headers = rows[0] if rows else []
    for row in rows[1:]:
        if row and row[0] == exp_id.zfill(4):
            return dict(zip(headers, row))
    return None


def update_expense_field(exp_id: str, col_index: int, value: str) -> bool:
    ws = get_tab("expenses")
    rows = ws.get_all_values()
    for i, row in enumerate(rows[1:], start=2):
        if row and row[0] == exp_id.zfill(4):
            ws.update_cell(i, col_index + 1, value)
            return True
    return False


def delete_expense(exp_id: str) -> bool:
    ws = get_tab("expenses")
    rows = ws.get_all_values()
    for i, row in enumerate(rows[1:], start=2):
        if row and row[0] == exp_id.zfill(4):
            ws.delete_rows(i)
            return True
    return False


def get_expenses_for_trip(trip_name: str) -> List[Dict]:
    ws = get_tab("expenses")
    rows = ws.get_all_values()
    if not rows:
        return []
    headers = rows[0]
    return [
        dict(zip(headers, row))
        for row in rows[1:]
        if row and row[2].lower() == trip_name.lower()
    ]


def settle_expense(exp_id: str) -> bool:
    from config import COL_SETTLED
    return update_expense_field(exp_id, COL_SETTLED, "Yes")


def settle_all_for_trip(trip_name: str) -> int:
    ws = get_tab("expenses")
    rows = ws.get_all_values()
    from config import COL_SETTLED, COL_TRIP
    count = 0
    for i, row in enumerate(rows[1:], start=2):
        if row and row[COL_TRIP].lower() == trip_name.lower() and row[COL_SETTLED] == "No":
            ws.update_cell(i, COL_SETTLED + 1, "Yes")
            count += 1
    return count


# ── IOU calculations ───────────────────────────────────────────────────────────

def calculate_iou(trip_name: Optional[str] = None) -> Dict:
    """
    Returns per-trip and overall IOU dict.
    Structure: { trip_name: { "Ryan": float, "Cheryl": float, "net": float, "unsettled": float } }
    """
    from config import USERS, COL_TRIP, COL_PAYER, COL_AMOUNT_SGD, COL_SETTLED, COL_NOSPLIT

    expenses = get_tab("expenses").get_all_values()
    if len(expenses) <= 1:
        return {}

    display_names = list(USERS.values())
    results: Dict[str, Dict] = {}

    for row in expenses[1:]:
        if not row or not row[0]:
            continue
        t     = row[COL_TRIP]
        payer = row[COL_PAYER]
        nosplit = row[COL_NOSPLIT] == "Yes" if len(row) > COL_NOSPLIT else False

        if trip_name and t.lower() != trip_name.lower():
            continue
        if nosplit:
            continue

        try:
            amount = float(row[COL_AMOUNT_SGD])
        except (ValueError, IndexError):
            continue

        if t not in results:
            results[t] = {n: 0.0 for n in display_names}
            results[t]["unsettled"] = 0.0

        if payer in display_names:
            results[t][payer] += amount

        if len(row) > COL_SETTLED and row[COL_SETTLED] == "No":
            results[t]["unsettled"] += amount

    # Calculate net for each trip (positive = A is owed, negative = A owes)
    for t, data in results.items():
        a, b = display_names[0], display_names[1]
        data["net"] = round((data[a] - data[b]) / 2, 2)

    return results
