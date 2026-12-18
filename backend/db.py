"""SQLite storage. One file (data/partbridge.db); rebuilt from the CSVs on first run or on reset."""
import csv
import json
import os
import sqlite3
from datetime import date, timedelta

from .normalise import normalise

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DB_PATH = os.environ.get("PARTBRIDGE_DB", os.path.join(DATA, "partbridge.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS businesses (
  business_id TEXT PRIMARY KEY, name TEXT, type TEXT, area TEXT, lat REAL, lon REAL, contact_person TEXT
);
CREATE TABLE IF NOT EXISTS stock (
  stock_id INTEGER PRIMARY KEY AUTOINCREMENT, business_id TEXT, raw_name TEXT,
  part_no TEXT, category TEXT, specs_json TEXT, confidence REAL, method TEXT,
  qty INTEGER, price_inr REAL, condition TEXT, updated_at TEXT, source TEXT
);
CREATE TABLE IF NOT EXISTS requests (
  request_id INTEGER PRIMARY KEY AUTOINCREMENT, buyer_id TEXT, text TEXT, parsed_json TEXT,
  results_json TEXT, qty INTEGER, urgency TEXT, status TEXT, created_at TEXT,
  broadcast_at TEXT, confirmed_at TEXT, completed_at TEXT, confirmed_alert_id INTEGER,
  stock_change_json TEXT
);
CREATE TABLE IF NOT EXISTS alerts (
  alert_id INTEGER PRIMARY KEY AUTOINCREMENT, request_id INTEGER, stock_id INTEGER, business_id TEXT,
  status TEXT, price_inr REAL, eta_minutes INTEGER, qty_offered INTEGER, note TEXT,
  created_at TEXT, responded_at TEXT
);
"""


def connect():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def stock_record(business_id, raw_name, qty, price, condition, updated_at, source):
    n = normalise(raw_name)
    return (business_id, raw_name, n["part_no"], n["category"], json.dumps(n["specs"]), n["confidence"],
            n["method"], qty, price, condition, updated_at, source)


INSERT_STOCK = """INSERT INTO stock (business_id, raw_name, part_no, category, specs_json, confidence, method,
                  qty, price_inr, condition, updated_at, source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)"""


def init_db(reset=False):
    if reset and os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    fresh = not os.path.exists(DB_PATH)
    con = connect()
    con.executescript(SCHEMA)
    cols = [r[1] for r in con.execute("PRAGMA table_info(requests)")]
    if "stock_change_json" not in cols:  # databases created before purchase history existed
        con.execute("ALTER TABLE requests ADD COLUMN stock_change_json TEXT")
    if fresh:
        with open(os.path.join(DATA, "businesses.csv"), newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                con.execute("INSERT INTO businesses VALUES (?,?,?,?,?,?,?)",
                            (r["business_id"], r["name"], r["type"], r["area"], float(r["lat"]), float(r["lon"]),
                             r["contact_person"]))
        today = date.today()
        with open(os.path.join(DATA, "stock.csv"), newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                updated = (today - timedelta(days=int(r["updated_days_ago"]))).isoformat()
                qty = int(r["qty"]) if r["qty"] else None
                price = float(r["price_inr"]) if r["price_inr"] else None
                con.execute(INSERT_STOCK, stock_record(r["business_id"], r["raw_name"], qty, price, r["condition"],
                                                       updated, "demo data (simulated)"))
        con.commit()
    return con


def businesses(con):
    return {r["business_id"]: dict(r) for r in con.execute("SELECT * FROM businesses")}


def stock_rows(con, business_id=None):
    order = " ORDER BY updated_at DESC, stock_id DESC" if business_id else " ORDER BY stock_id"  # a supplier sees newest first
    q = "SELECT * FROM stock" + (" WHERE business_id=?" if business_id else "") + order
    rows = con.execute(q, (business_id,) if business_id else ()).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["specs"] = json.loads(d.pop("specs_json") or "{}")
        out.append(d)
    return out
