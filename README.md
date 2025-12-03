# spend-shrink

I exported 2 years of bank transactions and let an LLM tell me where my money was going.
The answer was embarrassing.

$340/month on subscriptions I forgot about. $600/month on food I definitely didn't
need to be spending. A gym membership I hadn't used since February.

So I turned this into an actual tool. You drop in a CSV from your bank, it categorizes
everything with Claude, finds your subscriptions, and gives you a plain-English breakdown
of where you're actually bleeding money.

---

## What it does

- **Parses CSVs** from Chase, Bank of America, Mint, and generic bank exports
- **Categorizes transactions** using Claude — smarter than keyword matching, handles
  weird merchant names like "SQ *COFFEE SHOP 2847" correctly
- **Finds subscriptions** by detecting recurring charges at consistent intervals
- **Generates insights** — an actual narrative about your spending, not just charts
- **Dashboard** — clean web UI with spending breakdowns, trends, and the subscription list

```
spend-shrink/
├── app/
│   ├── main.py         # FastAPI routes
│   ├── database.py     # SQLite storage
│   └── models.py       # Pydantic schemas
├── core/
│   ├── parser.py       # multi-bank CSV parsing
│   ├── categorizer.py  # LLM categorization via Claude
│   ├── subscriptions.py
│   └── insights.py     # AI narrative generation
├── static/
│   ├── index.html
│   ├── app.js
│   └── style.css
└── sample_data/
    └── sample_chase.csv
```

---

## Setup

```bash
git clone https://github.com/kingtutt52/spend-shrink.git
cd spend-shrink

pip install -r requirements.txt

# add your API key
cp .env.example .env
# edit .env and add your Anthropic API key

python main.py
# open http://localhost:8000
```

---

## Getting your CSV

**Chase:** Accounts → Download → CSV (last 12 months works well)

**Bank of America:** Online Banking → Download → Microsoft Excel format → it's actually a CSV

**Mint:** Transactions → Export

**Generic:** As long as it has columns for date, description, and amount it'll work.
The parser tries to figure out the format automatically.

---

## How the categorization works

Each transaction description gets sent to Claude with some context. Claude is way better
than regex keyword matching at handling things like:
- "WHOLEFDS MKT #10 00000000" → Groceries
- "TST* THE LOCAL TAPROOM" → Dining
- "AMZN MKTP US*AB1234XY" → Shopping (usually)

Categorizations get cached so the same merchant doesn't cost API calls on every upload.
Running this on a year of transactions costs maybe $0.05-0.10 in API calls.

Categories: Groceries, Dining, Shopping, Entertainment, Travel, Gas, Healthcare,
Subscriptions, Utilities, Income, Transfer, Other

---

## Subscription detection

Looks for charges that:
- Come from the same merchant
- Repeat at consistent intervals (weekly, monthly, annual)
- Have consistent amounts (within ~5% for services that round)

Catches stuff like Netflix, Spotify, gym memberships, cloud storage, those random
SaaS tools you signed up for once. Flags anything that looks like it repeats but
you might not remember signing up for.

---

## The AI insights

After categorization, you can generate a monthly summary. This hits Claude and comes
back with something like:

> "Your biggest change this month was a 40% increase in dining — 23 transactions vs
> 16 last month. Your top merchant was Chipotle (7 visits, $89 total). You have
> 8 active subscriptions totaling $127/month. Two of them you haven't mentioned in
> your transaction history before: Duolingo Plus and a $14.99 charge from 'ADOBE
> *CLOUD' that's been running for 14 months."

Not financial advice, just pattern recognition.

---

## Requirements

Python 3.10+, an Anthropic API key. Everything else is in requirements.txt.

No data leaves your machine except to the Anthropic API for categorization and insights.
Transactions are stored locally in SQLite.
