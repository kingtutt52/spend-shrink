import sqlite3
from pathlib import Path
from contextlib import contextmanager

DB_PATH = Path(__file__).parent.parent / "data" / "transactions.db"


def init_db():
    DB_PATH.parent.mkdir(exist_ok=True)
    with get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS transactions (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                date        TEXT NOT NULL,
                description TEXT NOT NULL,
                amount      REAL NOT NULL,
                category    TEXT,
                bank_format TEXT,
                upload_id   TEXT,
                created_at  TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS category_cache (
                merchant_key TEXT PRIMARY KEY,
                category     TEXT NOT NULL,
                created_at   TEXT DEFAULT (datetime('now'))
            );

            -- dedup index so we don't double-import the same transactions
            CREATE UNIQUE INDEX IF NOT EXISTS idx_txn_dedup
                ON transactions(date, description, amount);
        """)


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def insert_transaction(txn: dict) -> int | None:
    """Returns new row id, or None if it was a duplicate."""
    with get_conn() as conn:
        try:
            cur = conn.execute(
                """INSERT INTO transactions (date, description, amount, category, bank_format, upload_id)
                   VALUES (:date, :description, :amount, :category, :bank_format, :upload_id)""",
                txn
            )
            return cur.lastrowid
        except sqlite3.IntegrityError:
            # duplicate — already in db
            return None


def get_transactions(
    upload_id: str | None = None,
    month: str | None = None,
    category: str | None = None,
    limit: int = 500,
) -> list[dict]:
    query = "SELECT * FROM transactions WHERE 1=1"
    params: list = []

    if upload_id:
        query += " AND upload_id = ?"
        params.append(upload_id)
    if month:
        # month is like "2024-01"
        query += " AND date LIKE ?"
        params.append(f"{month}%")
    if category:
        query += " AND category = ?"
        params.append(category)

    query += " ORDER BY date DESC LIMIT ?"
    params.append(limit)

    with get_conn() as conn:
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def update_category(txn_id: int, category: str):
    with get_conn() as conn:
        conn.execute(
            "UPDATE transactions SET category = ? WHERE id = ?",
            (category, txn_id)
        )


def get_uncategorized(upload_id: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM transactions WHERE upload_id = ? AND category IS NULL",
            (upload_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def get_cache(merchant_key: str) -> str | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT category FROM category_cache WHERE merchant_key = ?",
            (merchant_key,)
        ).fetchone()
        return row["category"] if row else None


def set_cache(merchant_key: str, category: str):
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO category_cache (merchant_key, category) VALUES (?, ?)",
            (merchant_key, category)
        )


def get_months() -> list[str]:
    """Return distinct months that have transactions."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT DISTINCT substr(date, 1, 7) as month FROM transactions ORDER BY month DESC"
        ).fetchall()
        return [r["month"] for r in rows]


def get_summary(month: str) -> dict:
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT category,
                      SUM(CASE WHEN amount < 0 THEN ABS(amount) ELSE 0 END) as spent,
                      SUM(CASE WHEN amount > 0 THEN amount ELSE 0 END) as income,
                      COUNT(*) as count
               FROM transactions
               WHERE date LIKE ?
               GROUP BY category""",
            (f"{month}%",)
        ).fetchall()
        return {r["category"]: dict(r) for r in rows}
