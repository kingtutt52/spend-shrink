# spend-shrink — AI-Powered Personal Finance Analysis

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Claude API](https://img.shields.io/badge/AI-Claude%20API-blueviolet.svg)](https://www.anthropic.com/)
[![FastAPI](https://img.shields.io/badge/backend-FastAPI-009688.svg)](https://fastapi.tiangolo.com/)
[![SQLite](https://img.shields.io/badge/storage-SQLite-003B57.svg)](https://www.sqlite.org/)
[![Local First](https://img.shields.io/badge/privacy-local--first-brightgreen.svg)]()

**Drop in your bank CSV. Claude categorizes every transaction, finds subscriptions you forgot about, and delivers a plain-English breakdown of where your money is actually going.**

> **Powered by Claude. Your data never leaves your machine.**

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                      spend-shrink Pipeline                           │
└──────────────────────────────────────────────────────────────────────┘

  ┌──────────────┐     ┌────────────────────┐     ┌──────────────────┐
  │  CSV Upload  │────▶│ Parse Transactions │────▶│    Claude        │
  │              │     │                    │     │  Categorization  │
  │  Chase · BofA│     │  Auto-detect format│     │                  │
  │  Mint · CSV  │     │  Normalize schema  │     │  12 categories   │
  │              │     │  Dedup + validate  │     │  Cached by merch │
  └──────────────┘     └────────────────────┘     └────────┬─────────┘
                                                            │
         ┌──────────────────────────────────────────────────┘
         ▼
  ┌──────────────────────┐     ┌────────────────────────────────────┐
  │ Subscription         │────▶│       Insights Report              │
  │ Detection            │     │                                    │
  │                      │     │  Narrative monthly summary         │
  │  Interval analysis   │     │  Spending trends · anomalies       │
  │  Amount tolerance 5% │     │  Subscription audit · action items │
  │  Flags forgotten subs│     │                                    │
  └──────────────────────┘     └────────────────────────────────────┘
```

---

## Why This Exists

Exported 2 years of bank transactions. Found $340/month on subscriptions I'd forgotten about. $600/month on food. A gym membership untouched since February. Turned the script into a proper tool.

---

## Supported Bank Formats

| Bank | Format | Notes |
|---|---|---|
| Chase | CSV (Accounts → Download) | Auto-detected; handles debit + credit cards |
| Bank of America | CSV ("Microsoft Excel" export) | Despite the label, it's a CSV |
| Mint | CSV (Transactions → Export) | Pre-processed categories preserved optionally |
| Generic | CSV with date + description + amount | Parser infers column layout automatically |

If your bank exports OFX/QFX, convert with any free OFX-to-CSV tool first. The parser handles most column orderings and date formats automatically.

---

## Install

```bash
git clone https://github.com/kingtutt52/spend-shrink.git
cd spend-shrink
pip install -r requirements.txt

# Add your Anthropic API key
cp .env.example .env
# Edit .env: ANTHROPIC_API_KEY=sk-ant-...

python main.py
# Open http://localhost:8000
```

---

## Example AI Insights Output

```
Monthly Summary — January 2024
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Total Spending:  $4,847  |  vs Last Month: +$312 (+6.9%)

Top Categories:
  Housing        $1,850  ████████████████████  38.2%
  Dining           $743  ████████               15.3%
  Groceries        $418  ████                    8.6%
  Subscriptions    $284  ███                     5.9%
  Shopping         $271  ███                     5.6%

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
AI INSIGHTS

Your biggest increase this month was dining — $743 vs $534 last month (+39%).
Your top merchant was Chipotle (8 visits, $104 total). Consider whether this
reflects a genuine preference shift or convenience creep.

SUBSCRIPTION AUDIT — 9 active subscriptions totaling $284/month ($3,408/year)
  ✓ Netflix          $15.49/mo    (36 months)
  ✓ Spotify          $10.99/mo    (28 months)
  ✓ Adobe Creative   $54.99/mo    (14 months)   ← $660/year — are you using this?
  ✓ iCloud 200GB      $2.99/mo    (22 months)
  ⚠ Duolingo Plus    $83.99/yr    — first seen 11 months ago, annual renewal upcoming
  ⚠ NordVPN          $11.99/mo    — 3 months of activity, then gap, then resumed
  ⚠ ADOBE *STOCK     $29.99/mo    — overlaps with Creative Cloud; possible redundancy

Potential savings identified: $125.97/month if flagged subscriptions are cancelled.
```

---

## How Categorization Works

Transaction descriptions get sent to Claude with context — no raw amounts or account numbers, just the merchant string. Claude handles ambiguous merchant names that break keyword matching:

| Raw Description | Category |
|---|---|
| `WHOLEFDS MKT #10 00000000` | Groceries |
| `TST* THE LOCAL TAPROOM` | Dining |
| `AMZN MKTP US*AB1234XY` | Shopping |
| `SQ *COFFEE SHOP 2847` | Dining |
| `RECURRING CHARGE ADOBE *CLOUD` | Subscriptions |
| `PAYROLL DEPOSIT EMPLOYER LLC` | Income |

Categorizations are cached by normalized merchant name — the same merchant never costs a second API call.

**12 categories:** Groceries, Dining, Shopping, Entertainment, Travel, Gas, Healthcare, Subscriptions, Utilities, Income, Transfer, Other

---

## Subscription Detection

Detects subscriptions by identifying charges that:
- Come from the same merchant (fuzzy-matched after normalization)
- Repeat at consistent intervals: weekly, monthly (28–31 day window), or annual
- Have consistent amounts within ~5% tolerance (handles rounding, tax, currency fluctuation)

Catches Netflix and Spotify but also: cloud storage tiers, SaaS tools, gym memberships, annual domain renewals, and services you signed up for once and forgot. Each flagged subscription shows the first charge date, total amount paid to date, and upcoming renewal if annual.

---

## Privacy

**All transaction data stays on your machine.**

| Data | Where it goes |
|---|---|
| Raw transactions (date, amount, account) | Local SQLite only — never sent anywhere |
| Merchant name/description | Sent to Anthropic API for categorization |
| Amounts, balances, account numbers | Never sent to any external service |
| Categorization results | Cached locally; same merchant = zero additional API calls |

The only external call is merchant name → Claude categorization. Nothing with financial identifiers leaves your machine. SQLite database is stored at `data/spend.db` — you can inspect, export, or delete it at any time.

---

## Cost Comparison

| Tool | Cost | Data Privacy | AI Categorization | Local Storage |
|---|---|---|---|---|
| **spend-shrink** | **~$0.10/year** | Full local control | Claude (merchant names only) | SQLite |
| Mint | $5–10/month ($60–120/yr) | Intuit servers | Rule-based keyword match | Their cloud |
| YNAB | $14.99/month ($179/yr) | Their servers | Manual + rule-based | Their cloud |
| Personal Capital | Free (upsell) | Empower servers | Basic categorization | Their cloud |
| Copilot | $8.99/month ($108/yr) | Their servers | ML categorization | Their cloud |

spend-shrink costs roughly what you spend on one coffee per year in API calls. The caching means the cost barely grows with re-uploads.

---

## Project Structure

```
spend-shrink/
├── app/
│   ├── main.py             # FastAPI routes: upload, categorize, insights, dashboard
│   ├── database.py         # SQLite via SQLAlchemy; transaction + category storage
│   └── models.py           # Pydantic schemas for API + DB models
├── core/
│   ├── parser.py           # multi-bank CSV auto-detection + normalization
│   ├── categorizer.py      # Claude API calls + merchant-level caching
│   ├── subscriptions.py    # interval/amount analysis; recurring charge detection
│   └── insights.py         # monthly narrative generation via Claude
├── static/
│   ├── index.html          # single-page dashboard
│   ├── app.js              # fetch + render charts
│   └── style.css
└── sample_data/
    └── sample_chase.csv    # anonymized test data
```

---

## Tech Stack

| Component | Technology |
|---|---|
| Language | Python 3.10+ |
| AI / Categorization | Anthropic Claude API (claude-3-haiku for speed/cost) |
| Backend | FastAPI |
| Storage | SQLite (local, no server required) |
| Data Parsing | pandas |
| Frontend | Vanilla JS + HTML (no framework dependency) |
| ORM | SQLAlchemy |
| Validation | Pydantic v2 |

---

## Roadmap

- [ ] **Multi-account aggregation** — combine checking, savings, and credit card CSVs into a unified view
- [ ] **Budget goal setting** — set monthly targets per category; track actuals vs budget with alerts
- [ ] **Anomaly alerts** — flag unusual charges (amount spike, new merchant, irregular timing)
- [ ] **Export to CSV/PDF** — monthly reports for tax prep or financial review
- [ ] **Year-over-year comparison** — same month last year vs this year across all categories
- [ ] **Bank API integration** — Plaid connection as an alternative to manual CSV export

---

## License

MIT. Fork it, run it locally, own your data.

---

*Built by [Austin Tuttle](https://github.com/kingtutt52) — Lead AI/ML Engineer, Georgia Tech M.S. Data Science.*
