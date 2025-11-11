"""
AI narrative insights using claude-opus-4-6.

This is where the actual value is — not charts, but a plain-English explanation
of what happened with your money and what changed from last month.

We use streaming so the UI can show text appearing in real-time rather than
waiting 10s for the full response.
"""

import anthropic
from app.database import get_summary, get_transactions, get_months
from core.subscriptions import detect_subscriptions

client = anthropic.Anthropic()


def _format_summary(month: str) -> dict:
    summary = get_summary(month)

    total_spent = sum(
        v["spent"] for v in summary.values() if v.get("spent")
    )
    total_income = sum(
        v["income"] for v in summary.values() if v.get("income")
    )

    by_category = {
        cat: {"spent": v.get("spent", 0), "count": v.get("count", 0)}
        for cat, v in summary.items()
        if v.get("spent", 0) > 0
    }

    return {
        "total_spent": round(total_spent, 2),
        "total_income": round(total_income, 2),
        "by_category": by_category,
    }


def _top_merchants(month: str, n: int = 5) -> list[dict]:
    txns = get_transactions(month=month, limit=1000)
    from collections import defaultdict
    merchant_spend: dict[str, float] = defaultdict(float)
    merchant_count: dict[str, int] = defaultdict(int)

    for t in txns:
        if t["amount"] < 0:
            merchant_spend[t["description"]] += abs(t["amount"])
            merchant_count[t["description"]] += 1

    top = sorted(merchant_spend.items(), key=lambda x: x[1], reverse=True)[:n]
    return [
        {"merchant": m, "total": round(v, 2), "visits": merchant_count[m]}
        for m, v in top
    ]


def generate_insights_stream(month: str):
    """
    Generator that yields text chunks for the given month's spending narrative.
    Meant to be streamed to the client via SSE.
    """
    current = _format_summary(month)
    top_merchants = _top_merchants(month)

    # get previous month for comparison
    months = get_months()
    prev_month = None
    if month in months:
        idx = months.index(month)
        if idx + 1 < len(months):
            prev_month = months[idx + 1]

    prev_summary_text = ""
    if prev_month:
        prev = _format_summary(prev_month)
        prev_summary_text = f"""
Previous month ({prev_month}) for comparison:
- Total spent: ${prev['total_spent']:,.2f}
- By category: {prev['by_category']}
"""

    subs = detect_subscriptions()
    sub_total = sum(s["amount"] for s in subs if s["interval"] == "monthly")
    sub_list = "\n".join(
        f"  - {s['merchant']}: ${s['amount']}/mo" for s in subs[:10]
    )

    prompt = f"""You're helping someone understand their personal spending for {month}.
Be direct, specific, and a little blunt — like a financially-savvy friend, not a financial advisor.
Don't add disclaimers. Don't say "as an AI". Just talk about the numbers.

Spending data for {month}:
- Total spent: ${current['total_spent']:,.2f}
- Total income: ${current['total_income']:,.2f}
- Net: ${current['total_income'] - current['total_spent']:,.2f}
- By category: {current['by_category']}

Top merchants:
{chr(10).join(f"  - {m['merchant']}: ${m['total']:.2f} ({m['visits']} transactions)" for m in top_merchants)}
{prev_summary_text}
Active subscriptions (~${sub_total:.0f}/month total):
{sub_list if sub_list else "  None detected yet"}

Write 3-4 paragraphs covering:
1. The big picture: how did this month look overall? Any surprises?
2. What's eating the most money and is it worth it?
3. Subscription audit — anything they might want to cut?
4. One concrete thing they could do differently next month.

Be specific with dollar amounts. Call out specific merchants by name when relevant."""

    with client.messages.stream(
        model="claude-opus-4-6",
        max_tokens=800,
        messages=[{"role": "user", "content": prompt}]
    ) as stream:
        for text in stream.text_stream:
            yield text


def generate_insights(month: str) -> str:
    """Non-streaming version that returns the full narrative."""
    return "".join(generate_insights_stream(month))
