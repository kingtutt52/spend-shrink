import uuid
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, StreamingResponse
from pathlib import Path

from app.database import (
    init_db, insert_transaction, get_transactions,
    get_months, get_summary
)
from app.models import UploadResponse
from core.parser import parse_csv
from core.categorizer import categorize_upload
from core.subscriptions import detect_subscriptions
from core.insights import generate_insights_stream

app = FastAPI(title="spend-shrink")

# serve the frontend
STATIC_DIR = Path(__file__).parent.parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.on_event("startup")
def startup():
    init_db()


@app.get("/", response_class=HTMLResponse)
def root():
    return (STATIC_DIR / "index.html").read_text()


# ──────────────────────────────────────────
# Upload
# ──────────────────────────────────────────

@app.post("/api/upload", response_model=UploadResponse)
async def upload_csv(file: UploadFile = File(...)):
    content = (await file.read()).decode("utf-8", errors="replace")
    upload_id = str(uuid.uuid4())[:8]

    txns, fmt = parse_csv(content)
    if not txns:
        raise HTTPException(400, "Couldn't parse any transactions from that file. "
                            "Check the format and try again.")

    inserted = 0
    for t in txns:
        t["upload_id"] = upload_id
        t["category"] = None
        row_id = insert_transaction(t)
        if row_id:
            inserted += 1

    return UploadResponse(
        upload_id=upload_id,
        count=len(txns),
        new_transactions=inserted,
        bank_format=fmt,
        message=f"Imported {inserted} new transactions ({len(txns) - inserted} duplicates skipped)"
    )


# ──────────────────────────────────────────
# Categorize
# ──────────────────────────────────────────

@app.post("/api/categorize/{upload_id}")
def categorize(upload_id: str):
    n = categorize_upload(upload_id)
    return {"categorized": n}


# ──────────────────────────────────────────
# Transactions
# ──────────────────────────────────────────

@app.get("/api/transactions")
def transactions(
    upload_id: str | None = None,
    month: str | None = None,
    category: str | None = None,
    limit: int = 200,
):
    return get_transactions(upload_id=upload_id, month=month, category=category, limit=limit)


@app.get("/api/months")
def months():
    return get_months()


@app.get("/api/summary/{month}")
def summary(month: str):
    return get_summary(month)


# ──────────────────────────────────────────
# Subscriptions
# ──────────────────────────────────────────

@app.get("/api/subscriptions")
def subscriptions():
    return detect_subscriptions()


# ──────────────────────────────────────────
# Insights (streaming)
# ──────────────────────────────────────────

@app.get("/api/insights/{month}")
def insights(month: str):
    """Server-sent events stream of the AI narrative."""
    def event_stream():
        for chunk in generate_insights_stream(month):
            # SSE format
            chunk_escaped = chunk.replace("\n", "\\n")
            yield f"data: {chunk_escaped}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
