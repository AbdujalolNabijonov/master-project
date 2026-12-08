# db.py
# The database. SQLite is built into Python, so there is nothing to install.
# Everything is saved in one file: data/irrigation.db
#   readings : every sensor reading + what the program decided
#   notes    : extra information that a person adds to a reading
#   state    : small settings, for example irrigation ON/OFF
import sqlite3
import json
import datetime

DB_FILE = "data/irrigation.db"


def connect():
    conn = sqlite3.connect(DB_FILE, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def fetch(sql, args=()):
    """Run a SELECT and return a list of dicts."""
    conn = connect()
    try:
        return [dict(row) for row in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def insert(sql, args=()):
    """Run an INSERT and return the id of the new row."""
    conn = connect()
    try:
        cursor = conn.execute(sql, args)
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def change(sql, args=()):
    """Run an UPDATE and return how many rows changed."""
    conn = connect()
    try:
        cursor = conn.execute(sql, args)
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()


def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def setup():
    """Make the tables if they do not exist yet."""
    conn = connect()
    conn.execute("PRAGMA journal_mode=WAL")   # lets the page read while new data is written
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS readings (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at    TEXT,
            field_id      TEXT,
            source        TEXT,      -- simulator, sensor or manual
            soil_moisture REAL,
            temperature   REAL,
            light         REAL,
            humidity      REAL,
            status        TEXT,      -- OPTIMAL, NEEDS_WATER or RISK_OF_ROT
            action        TEXT,
            passages      TEXT,      -- the 2 RAG passages, saved as JSON text
            answer        TEXT,
            llm_mode      TEXT,
            irrigation    TEXT,      -- ON or OFF when this reading arrived
            decision      TEXT,      -- empty, approved or rejected (by a person)
            decided_at    TEXT
        );
        CREATE TABLE IF NOT EXISTS notes (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            reading_id    INTEGER,
            created_at    TEXT,
            author        TEXT,
            observation   TEXT,
            action_taken  TEXT,
            note          TEXT,
            by_system     INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS state (
            name  TEXT PRIMARY KEY,
            value TEXT
        );
        CREATE INDEX IF NOT EXISTS notes_by_reading ON notes (reading_id);
    """)
    conn.commit()
    conn.close()


# ---------- small settings (irrigation ON/OFF) ----------

def get_state(name, default):
    rows = fetch("SELECT value FROM state WHERE name = ?", (name,))
    return rows[0]["value"] if rows else default


def set_state(name, value):
    change("INSERT OR REPLACE INTO state (name, value) VALUES (?, ?)", (name, value))


# ---------- readings ----------

def save_reading(r):
    """r is a dict with all the fields. Returns the new reading id."""
    return insert(
        """INSERT INTO readings (created_at, field_id, source, soil_moisture, temperature, light, humidity,
                                status, action, passages, answer, llm_mode, irrigation)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (now(), r["field_id"], r["source"], r["soil_moisture"], r["temperature"], r["light"], r["humidity"],
         r["status"], r["action"], json.dumps(r["passages"]), r["answer"], r["llm_mode"], r["irrigation"]))


def get_reading(reading_id):
    """One reading with its notes, or None."""
    rows = fetch("SELECT * FROM readings WHERE id = ?", (reading_id,))
    if not rows:
        return None
    reading = rows[0]
    reading["passages"] = json.loads(reading["passages"] or "[]")
    reading["notes"] = fetch("SELECT * FROM notes WHERE reading_id = ? ORDER BY id", (reading_id,))
    return reading


def latest_reading():
    rows = fetch("SELECT id FROM readings ORDER BY id DESC LIMIT 1")
    return get_reading(rows[0]["id"]) if rows else None


def recent(count):
    """The last `count` readings, oldest first (for the chart)."""
    rows = fetch("""SELECT id, created_at, soil_moisture, temperature, light, humidity, status
                    FROM readings ORDER BY id DESC LIMIT ?""", (count,))
    return rows[::-1]


def list_readings(limit, offset, status="", source="", only_notes=False):
    """A page of readings for the Saved data tab, newest first. Returns (total, rows)."""
    where, args = [], []
    if status:
        where.append("r.status = ?")
        args.append(status)
    if source:
        where.append("r.source = ?")
        args.append(source)
    if only_notes:
        where.append("EXISTS (SELECT 1 FROM notes n WHERE n.reading_id = r.id AND n.by_system = 0)")
    clause = ("WHERE " + " AND ".join(where)) if where else ""

    total = fetch("SELECT COUNT(*) AS c FROM readings r " + clause, args)[0]["c"]
    rows = fetch(
        """SELECT r.id, r.created_at, r.source, r.soil_moisture, r.temperature, r.light, r.humidity,
                  r.status, r.decision, r.llm_mode, r.irrigation,
                  (SELECT COUNT(*) FROM notes n WHERE n.reading_id = r.id AND n.by_system = 0) AS note_count
           FROM readings r """ + clause + " ORDER BY r.id DESC LIMIT ? OFFSET ?",
        args + [limit, offset])
    return total, rows


def set_decision(reading_id, decision):
    """A person approves or rejects. Only works once per reading. Returns True if saved."""
    return change("UPDATE readings SET decision = ?, decided_at = ? WHERE id = ? AND decision IS NULL",
                  (decision, now(), reading_id)) == 1


# ---------- notes (extra information from a person) ----------

def add_note(reading_id, author, observation, action_taken, note, by_system=False):
    return insert(
        """INSERT INTO notes (reading_id, created_at, author, observation, action_taken, note, by_system)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (reading_id, now(), author, observation, action_taken, note, 1 if by_system else 0))


# ---------- numbers for the Saved data tab ----------

def stats():
    total = fetch("SELECT COUNT(*) AS c FROM readings")[0]["c"]
    by_status = {row["status"]: row["c"] for row in
                 fetch("SELECT status, COUNT(*) AS c FROM readings GROUP BY status")}
    with_notes = fetch("SELECT COUNT(DISTINCT reading_id) AS c FROM notes WHERE by_system = 0")[0]["c"]
    approved = fetch("SELECT COUNT(*) AS c FROM readings WHERE decision = 'approved'")[0]["c"]
    return {"total": total, "by_status": by_status, "with_notes": with_notes, "approved": approved}


def all_for_csv():
    """Every reading, each with its notes joined into one text. For the CSV download."""
    readings = fetch("SELECT * FROM readings ORDER BY id")
    notes = {}
    for n in fetch("SELECT * FROM notes ORDER BY id"):
        notes.setdefault(n["reading_id"], []).append(n)
    for r in readings:
        r["passages"] = " ".join(p["id"] for p in json.loads(r["passages"] or "[]"))
        r["notes"] = " | ".join(
            f"{n['author']}: {n['observation'] or ''} {n['action_taken'] or ''} {n['note'] or ''}".strip()
            for n in notes.get(r["id"], []))
    return readings
