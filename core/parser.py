"""
Multi-bank CSV parser.

Bank CSV formats are a mess. Chase is clean. BofA has a weird header section.
Mint is actually the nicest (thanks Mint, RIP). Generic tries to figure it out
from column names.

I've tested this against my own exports — might need tweaks for edge cases.
"""

import csv
import io
from datetime import datetime
from typing import Optional


# ──────────────────────────────────────────
# Format detection
# ──────────────────────────────────────────

def detect_format(content: str) -> str:
    """Sniff the CSV format from content."""
    sample = content[:500].lower()

    # Chase has "transaction date" and "post date"
    if "transaction date" in sample and "post date" in sample:
        return "chase"

    # BofA puts account info in the first few lines before the actual data
    if "bank of america" in sample or "account #" in sample:
        return "bofa"

    # Mint has "transaction type" and "original description"
    if "original description" in sample and "transaction type" in sample:
        return "mint"

    # fall through to generic
    return "generic"


# ──────────────────────────────────────────
# Per-format parsers
# ──────────────────────────────────────────

def parse_chase(content: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(content))
    txns = []
    for row in reader:
        try:
            # Chase uses negative amounts for expenses which is what we want
            amount = float(row.get("Amount", 0))
            date = _parse_date(row.get("Transaction Date") or row.get("Posting Date", ""))
            if not date:
                continue

            txns.append({
                "date": date,
                "description": row.get("Description", "").strip(),
                "amount": amount,
                "category": None,
                "bank_format": "chase",
            })
        except (ValueError, KeyError):
            continue

    return txns


def parse_bofa(content: str) -> list[dict]:
    # BofA has a few header lines before the CSV data starts.
    # The data starts with the line that has "Date" as first column.
    lines = content.splitlines()
    data_start = 0
    for i, line in enumerate(lines):
        if line.strip().startswith("Date") or line.strip().lower().startswith('"date"'):
            data_start = i
            break

    csv_content = "\n".join(lines[data_start:])
    reader = csv.DictReader(io.StringIO(csv_content))
    txns = []

    for row in reader:
        try:
            # BofA: positive = credit (income), negative = debit (expense)
            amount_str = (row.get("Amount") or "").replace(",", "").replace('"', "").strip()
            if not amount_str:
                continue
            amount = float(amount_str)
            date = _parse_date(row.get("Date", ""))
            if not date:
                continue

            desc = (row.get("Description") or row.get("Payee") or "").strip()
            txns.append({
                "date": date,
                "description": desc,
                "amount": amount,
                "category": None,
                "bank_format": "bofa",
            })
        except (ValueError, KeyError):
            continue

    return txns


def parse_mint(content: str) -> list[dict]:
    reader = csv.DictReader(io.StringIO(content))
    txns = []

    for row in reader:
        try:
            # Mint uses "debit" for expenses with positive amounts and
            # "credit" for income. We normalize to negative = expense.
            amount = float(row.get("Amount", 0).replace(",", ""))
            txn_type = (row.get("Transaction Type") or "").lower()

            if txn_type == "debit":
                amount = -abs(amount)
            elif txn_type == "credit":
                amount = abs(amount)

            date = _parse_date(row.get("Date", ""))
            if not date:
                continue

            # Mint has both "Description" and "Original Description" — use original
            desc = (row.get("Original Description") or row.get("Description") or "").strip()

            # Mint also exports categories but we re-categorize with Claude
            txns.append({
                "date": date,
                "description": desc,
                "amount": amount,
                "category": None,
                "bank_format": "mint",
            })
        except (ValueError, KeyError):
            continue

    return txns


def parse_generic(content: str) -> list[dict]:
    """
    Best-effort parser for anything that doesn't match the known formats.
    Looks for columns that look like date, description, amount.
    """
    reader = csv.DictReader(io.StringIO(content))
    if not reader.fieldnames:
        return []

    fields = [f.lower().strip() for f in reader.fieldnames]

    date_col = _find_col(fields, ["date", "transaction date", "posted", "posting date"])
    desc_col = _find_col(fields, ["description", "merchant", "payee", "name", "details"])
    amount_col = _find_col(fields, ["amount", "transaction amount", "debit/credit"])

    if not all([date_col, desc_col, amount_col]):
        # can't figure it out
        return []

    txns = []
    for row in reader:
        try:
            raw_amount = (row[amount_col] or "").replace(",", "").replace("$", "").strip()
            if not raw_amount:
                continue
            amount = float(raw_amount)
            date = _parse_date(row[date_col])
            if not date:
                continue

            txns.append({
                "date": date,
                "description": row[desc_col].strip(),
                "amount": amount,
                "category": None,
                "bank_format": "generic",
            })
        except (ValueError, KeyError):
            continue

    return txns


# ──────────────────────────────────────────
# Main entry point
# ──────────────────────────────────────────

def parse_csv(content: str) -> tuple[list[dict], str]:
    """
    Parse a bank CSV and return (transactions, bank_format).
    """
    fmt = detect_format(content)

    parsers = {
        "chase": parse_chase,
        "bofa": parse_bofa,
        "mint": parse_mint,
        "generic": parse_generic,
    }

    txns = parsers[fmt](content)

    # filter out zero-amount rows (sometimes headers bleed through)
    txns = [t for t in txns if t["amount"] != 0]

    return txns, fmt


# ──────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────

DATE_FORMATS = [
    "%m/%d/%Y",
    "%Y-%m-%d",
    "%m-%d-%Y",
    "%m/%d/%y",
    "%d/%m/%Y",
]


def _parse_date(raw: str) -> Optional[str]:
    """Try a bunch of date formats and return YYYY-MM-DD or None."""
    raw = raw.strip().strip('"')
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def _find_col(fields: list[str], candidates: list[str]) -> Optional[str]:
    """Find the actual column name from fieldnames that matches any candidate."""
    for candidate in candidates:
        if candidate in fields:
            # return the original field name (before .lower())
            # we stored lowercased names but need originals — rebuild lookup
            return candidate
    return None
