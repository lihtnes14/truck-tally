import json
import sqlite3
import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from .config import DB_PATH


def _connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    with _connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                customer_name TEXT NOT NULL DEFAULT 'Walk-in / Cash',
                bill_number TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                entry_date TEXT,
                dc_number TEXT,
                stops_json TEXT NOT NULL DEFAULT '[]',
                route TEXT,
                price TEXT,
                transcript TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_entries_session_id ON entries(session_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_entries_date ON entries(entry_date)")


def _now_str() -> str:
    return datetime.now().strftime("%d-%m-%Y %H:%M")


def _next_bill_number(conn: sqlite3.Connection) -> str:
    today_tag = date.today().strftime("%Y%m%d")
    prefix = f"INV-{today_tag}-"
    count = conn.execute(
        "SELECT COUNT(*) FROM sessions WHERE bill_number LIKE ?", (f"{prefix}%",)
    ).fetchone()[0]
    return f"{prefix}{count + 1:03d}"


def create_session(
    title: str | None = None,
    customer_name: str = "Walk-in / Cash",
    db_path: Path = DB_PATH,
) -> dict:
    session_id = str(uuid.uuid4())
    now = _now_str()
    with _connect(db_path) as conn:
        bill_number = _next_bill_number(conn)
        resolved_title = (title or "").strip() or f"Bill {bill_number}"
        resolved_customer = (customer_name or "").strip() or "Walk-in / Cash"
        conn.execute(
            """
            INSERT INTO sessions (id, title, customer_name, bill_number, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (session_id, resolved_title, resolved_customer, bill_number, now, now),
        )
    return get_session(session_id, db_path=db_path)


def list_sessions(db_path: Path = DB_PATH) -> list[dict]:
    with _connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT s.id, s.title, s.customer_name, s.bill_number, s.created_at, s.updated_at,
                   COUNT(e.id) AS entry_count
            FROM sessions s
            LEFT JOIN entries e ON e.session_id = s.id
            GROUP BY s.id
            ORDER BY s.rowid DESC
            """
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            prices = conn.execute(
                "SELECT price FROM entries WHERE session_id = ? AND price IS NOT NULL",
                (item["id"],),
            ).fetchall()
            total = sum((Decimal(p["price"]) for p in prices), Decimal("0.00"))
            item["total"] = float(total.quantize(Decimal("0.01")))
            result.append(item)
        return result


def get_session(session_id: str, db_path: Path = DB_PATH) -> dict | None:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT id, title, customer_name, bill_number, created_at, updated_at FROM sessions WHERE id = ?",
            (session_id,),
        ).fetchone()
        if not row:
            return None
        entries = conn.execute(
            """
            SELECT id, session_id, entry_date, dc_number, stops_json, route, price, transcript, created_at
            FROM entries
            WHERE session_id = ?
            ORDER BY id ASC
            """,
            (session_id,),
        ).fetchall()

        parsed_entries = []
        total = Decimal("0.00")
        for e in entries:
            d = dict(e)
            d["stops"] = json.loads(d.pop("stops_json") or "[]")
            d["date"] = d.pop("entry_date")
            if d["price"] is not None:
                dec_price = Decimal(d["price"])
                total += dec_price
                d["price"] = float(dec_price)
            parsed_entries.append(d)

        session = dict(row)
        session["entries"] = parsed_entries
        session["total"] = float(total.quantize(Decimal("0.01")))
        return session


def update_session(
    session_id: str,
    title: str | None = None,
    customer_name: str | None = None,
    db_path: Path = DB_PATH,
) -> dict | None:
    with _connect(db_path) as conn:
        row = conn.execute("SELECT id, title, customer_name FROM sessions WHERE id = ?", (session_id,)).fetchone()
        if not row:
            return None
        new_title = title.strip() if title and title.strip() else row["title"]
        new_customer = customer_name.strip() if customer_name is not None and customer_name.strip() else row["customer_name"]
        conn.execute(
            "UPDATE sessions SET title = ?, customer_name = ?, updated_at = ? WHERE id = ?",
            (new_title, new_customer, _now_str(), session_id),
        )
    return get_session(session_id, db_path=db_path)


def delete_session(session_id: str, db_path: Path = DB_PATH) -> bool:
    with _connect(db_path) as conn:
        cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        return cur.rowcount > 0


def add_entry(
    session_id: str,
    entry_date: str | None = None,
    dc_number: str | None = None,
    stops: list[str] | None = None,
    route: str | None = None,
    price: float | Decimal | None = None,
    transcript: str | None = None,
    db_path: Path = DB_PATH,
) -> dict:
    clean_stops = [s.strip() for s in (stops or []) if s and s.strip()]
    resolved_route = route or (" → ".join(clean_stops) if clean_stops else None)
    price_str = str(Decimal(str(price)).quantize(Decimal("0.01"))) if price is not None else None
    now = _now_str()
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO entries (session_id, entry_date, dc_number, stops_json, route, price, transcript, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                entry_date,
                dc_number,
                json.dumps(clean_stops),
                resolved_route,
                price_str,
                transcript,
                now,
            ),
        )
        conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))
    return get_session(session_id, db_path=db_path)


def update_entry(
    session_id: str,
    entry_id: int,
    fields: dict,
    db_path: Path = DB_PATH,
) -> dict | None:
    with _connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM entries WHERE id = ? AND session_id = ?", (entry_id, session_id)
        ).fetchone()
        if not row:
            return None

        entry_date = row["entry_date"]
        dc_number = row["dc_number"]
        stops_json = row["stops_json"]
        route = row["route"]
        price = row["price"]

        if "date" in fields:
            entry_date = (fields["date"] or "").strip() or None
        if "dc_number" in fields:
            dc_number = (fields["dc_number"] or "").strip() or None
        if "route" in fields:
            cleaned_route = (fields["route"] or "").strip() or None
            route = cleaned_route
            stops = [s.strip() for s in cleaned_route.replace("->", "→").split("→") if s.strip()] if cleaned_route else []
            stops_json = json.dumps(stops)
        if "price" in fields:
            raw_price = fields["price"]
            if raw_price is None or str(raw_price).strip() == "":
                price = None
            else:
                price = str(Decimal(str(raw_price).strip()).quantize(Decimal("0.01")))

        conn.execute(
            """
            UPDATE entries
            SET entry_date = ?, dc_number = ?, stops_json = ?, route = ?, price = ?
            WHERE id = ? AND session_id = ?
            """,
            (entry_date, dc_number, stops_json, route, price, entry_id, session_id),
        )
        conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (_now_str(), session_id))
    return get_session(session_id, db_path=db_path)


def delete_entry(session_id: str, entry_id: int, db_path: Path = DB_PATH) -> dict | None:
    with _connect(db_path) as conn:
        cur = conn.execute("DELETE FROM entries WHERE id = ? AND session_id = ?", (entry_id, session_id))
        if cur.rowcount == 0:
            return None
        conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (_now_str(), session_id))
    return get_session(session_id, db_path=db_path)
