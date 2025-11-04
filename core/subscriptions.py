"""
Subscription detection.

Finds charges that repeat at consistent intervals from the same merchant.
Catches the stuff you forgot you signed up for.

The tricky part is that merchant names aren't always consistent across
months (Spotify sometimes shows up as "SPOTIFY", sometimes "Spotify USA",
sometimes "SPOTIFY P0LLMXP2NR"). We normalize pretty aggressively.
"""

import re
from collections import defaultdict
from datetime import datetime, timedelta
from app.database import get_conn


def get_all_transactions() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM transactions WHERE amount < 0 ORDER BY date"
        ).fetchall()
        return [dict(r) for r in rows]


def normalize_for_subscription(description: str) -> str:
    """
    More aggressive normalization than the categorizer uses.
    We want 'SPOTIFY P0LLMXP2NR' and 'SPOTIFY USA' to match.
    """
    s = description.lower()
    # strip common noise
    s = re.sub(r"\s*(p[0-9a-z]{6,})\s*", " ", s)   # stripe/paypal IDs
    s = re.sub(r"\*[a-z0-9]+", "", s)
    s = re.sub(r"#\d+", "", s)
    s = re.sub(r"\b(inc|llc|corp|ltd|usa|us)\b", "", s)
    s = re.sub(r"\d{3,}", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def detect_subscriptions() -> list[dict]:
    """
    Find recurring charges and return a list of subscription objects.
    """
    txns = get_all_transactions()

    # group by normalized merchant name
    by_merchant: dict[str, list[dict]] = defaultdict(list)
    for t in txns:
        key = normalize_for_subscription(t["description"])
        by_merchant[key].append(t)

    subscriptions = []

    for merchant_key, charges in by_merchant.items():
        if len(charges) < 2:
            continue

        # check if amounts are consistent (within 5%)
        amounts = [abs(c["amount"]) for c in charges]
        avg_amount = sum(amounts) / len(amounts)
        if avg_amount < 1.0:
            continue

        max_deviation = max(abs(a - avg_amount) / avg_amount for a in amounts)
        if max_deviation > 0.05:
            # amounts vary too much to be a subscription
            # (unless it's a utility — those can vary a lot but still recurring)
            if max_deviation > 0.30:
                continue

        # check interval regularity
        dates = sorted(datetime.strptime(c["date"], "%Y-%m-%d") for c in charges)
        gaps = [(dates[i+1] - dates[i]).days for i in range(len(dates)-1)]

        if not gaps:
            continue

        avg_gap = sum(gaps) / len(gaps)
        interval = _classify_interval(avg_gap)

        if not interval:
            continue

        # check that gaps are consistent (not just coincidentally same amount)
        gap_std = _std(gaps)
        if gap_std > avg_gap * 0.4:
            # too irregular
            continue

        annual_cost = _estimate_annual(avg_amount, interval)
        last_date = dates[-1].strftime("%Y-%m-%d")

        # use the most common description as the display name
        display_name = _best_name(charges)

        subscriptions.append({
            "merchant": display_name,
            "amount": round(avg_amount, 2),
            "interval": interval,
            "last_charge": last_date,
            "occurrences": len(charges),
            "annual_cost": round(annual_cost, 2),
        })

    # sort by annual cost desc
    subscriptions.sort(key=lambda s: s["annual_cost"], reverse=True)
    return subscriptions


def _classify_interval(avg_gap_days: float) -> str | None:
    if 25 <= avg_gap_days <= 35:
        return "monthly"
    elif 6 <= avg_gap_days <= 8:
        return "weekly"
    elif 340 <= avg_gap_days <= 390:
        return "annual"
    elif 85 <= avg_gap_days <= 100:
        return "quarterly"
    return None


def _estimate_annual(amount: float, interval: str) -> float:
    multipliers = {
        "monthly": 12,
        "weekly": 52,
        "annual": 1,
        "quarterly": 4,
    }
    return amount * multipliers.get(interval, 12)


def _std(values: list[float]) -> float:
    if len(values) < 2:
        return 0
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / len(values)
    return variance ** 0.5


def _best_name(charges: list[dict]) -> str:
    """Pick the cleanest-looking description from a group."""
    from collections import Counter
    descs = [c["description"] for c in charges]
    # most common description, stripped
    return Counter(descs).most_common(1)[0][0]
