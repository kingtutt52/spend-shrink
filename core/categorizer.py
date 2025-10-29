"""
LLM-based transaction categorizer.

Uses claude-haiku-4-5 because we're sending potentially hundreds of
transactions and it's cheap + fast enough. For categorization you don't
need the big gun.

Caches results by normalized merchant name so repeat uploads don't
cost extra API calls.
"""

import re
import anthropic
from app.database import get_cache, set_cache, update_category, get_uncategorized

client = anthropic.Anthropic()

CATEGORIES = [
    "Groceries", "Dining", "Shopping", "Entertainment", "Travel",
    "Gas", "Healthcare", "Subscriptions", "Utilities", "Income",
    "Transfer", "Other"
]

# A few manual overrides for stuff the model sometimes gets wrong.
# Learned these from my own data — YMMV.
MANUAL_OVERRIDES = {
    "zelle": "Transfer",
    "venmo": "Transfer",
    "paypal transfer": "Transfer",
    "direct deposit": "Income",
    "payroll": "Income",
    "ach credit": "Income",
    "interest payment": "Income",
    "atm withdrawal": "Other",
}


def normalize_merchant(description: str) -> str:
    """
    Normalize merchant name for cache lookup.
    Strips transaction IDs, dates, and noise from descriptions.

    e.g. "WHOLEFDS MKT #10 00000000" -> "wholefds mkt"
         "AMZN MKTP US*AB1234XY" -> "amzn mktp us"
    """
    s = description.lower().strip()
    # remove trailing numbers/hashes that are txn IDs
    s = re.sub(r"\s+#\d+.*$", "", s)
    s = re.sub(r"\*[a-z0-9]+$", "", s)
    s = re.sub(r"\s+\d{6,}.*$", "", s)
    s = re.sub(r"\s+\d+$", "", s)
    # strip card/store numbers
    s = re.sub(r"\d{4,}", "", s)
    return s.strip()


def check_overrides(description: str) -> str | None:
    """Check manual overrides before hitting the API."""
    lower = description.lower()
    for keyword, category in MANUAL_OVERRIDES.items():
        if keyword in lower:
            return category
    return None


def categorize_batch(descriptions: list[str]) -> list[str]:
    """
    Categorize a batch of transaction descriptions using claude-haiku-4-5.
    Returns a list of categories in the same order.
    """
    if not descriptions:
        return []

    cats_str = ", ".join(CATEGORIES)
    desc_block = "\n".join(f"{i+1}. {d}" for i, d in enumerate(descriptions))

    prompt = f"""Categorize each transaction description below into exactly one of these categories:
{cats_str}

Rules:
- Subscriptions: Netflix, Spotify, gym memberships, SaaS tools, Apple/Google subscriptions, anything that looks recurring
- Groceries: supermarkets, Whole Foods, Trader Joe's, Costco food purchases
- Dining: restaurants, fast food, coffee shops, bars
- Transfer: Zelle, Venmo, PayPal transfers, bank-to-bank
- Income: payroll, direct deposit, interest, dividends
- Gas: gas stations only (not convenience stores that happen to sell gas)
- Shopping: Amazon, retail stores, online shopping that isn't groceries

Transactions:
{desc_block}

Respond with ONLY a numbered list matching the input order. One category per line. Nothing else.

Example:
1. Dining
2. Groceries
3. Subscriptions"""

    response = client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=500,
        messages=[{"role": "user", "content": prompt}]
    )

    text = response.content[0].text.strip()
    lines = text.splitlines()

    results = []
    for line in lines:
        # parse "1. Dining" -> "Dining"
        match = re.match(r"^\d+\.\s*(.+)", line.strip())
        if match:
            cat = match.group(1).strip()
            if cat in CATEGORIES:
                results.append(cat)
            else:
                results.append("Other")

    # if parsing went wrong, pad with Other
    while len(results) < len(descriptions):
        results.append("Other")

    return results[:len(descriptions)]


def categorize_upload(upload_id: str) -> int:
    """
    Categorize all uncategorized transactions for an upload.
    Uses cache to avoid redundant API calls.
    Returns number of transactions categorized.
    """
    txns = get_uncategorized(upload_id)
    if not txns:
        return 0

    to_categorize: list[tuple[int, str]] = []  # (id, description)

    for txn in txns:
        desc = txn["description"]

        # 1. check manual overrides
        override = check_overrides(desc)
        if override:
            update_category(txn["id"], override)
            continue

        # 2. check cache
        key = normalize_merchant(desc)
        cached = get_cache(key)
        if cached:
            update_category(txn["id"], cached)
            continue

        to_categorize.append((txn["id"], desc))

    # batch the remaining ones
    BATCH_SIZE = 50
    categorized = 0

    for i in range(0, len(to_categorize), BATCH_SIZE):
        batch = to_categorize[i : i + BATCH_SIZE]
        ids = [b[0] for b in batch]
        descs = [b[1] for b in batch]

        categories = categorize_batch(descs)

        for txn_id, desc, cat in zip(ids, descs, categories):
            update_category(txn_id, cat)
            # cache by normalized merchant
            key = normalize_merchant(desc)
            set_cache(key, cat)
            categorized += 1

    return categorized + (len(txns) - len(to_categorize))
