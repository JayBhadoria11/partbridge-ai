"""PartBridge AI - FastAPI backend. Also serves the HTML/CSS/JS frontend.

Run from the project root:
    uvicorn backend.main:app --reload
then open http://127.0.0.1:8000
"""
import json
import os
import threading
import time
from collections import Counter
from datetime import date, datetime
from typing import List, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import broadcast as bc
from . import db
from .intake import parse_lines, parse_table, read_photo
from .matcher import match
from .ranker import combination_plan, rank
from .rules import CATEGORY_LABELS
from .understand import parse_request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND = os.path.join(ROOT, "frontend")


def _load_env_file(path):
    """Read KEY=value lines from a .env file (never committed: it is in .gitignore)."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if key and value and not os.environ.get(key):
                os.environ[key] = value


_load_env_file(os.path.join(ROOT, ".env"))

KEY_FILE = os.path.join(ROOT, "gemini_key.txt")


def _load_key_file():
    """The simplest setup: a Notepad file gemini_key.txt next to start.bat with the key on one line."""
    if os.environ.get("GEMINI_API_KEY") or not os.path.exists(KEY_FILE):
        return
    with open(KEY_FILE, encoding="utf-8-sig") as f:
        for line in f:
            line = line.strip().strip('"').strip("'")
            if line.upper().startswith("GEMINI_API_KEY="):
                line = line.split("=", 1)[1].strip()
            if line and not line.startswith("#"):
                os.environ["GEMINI_API_KEY"] = line
                return


_load_key_file()

app = FastAPI(title="PartBridge AI", version="1.0")
LOCK = threading.Lock()
CON = db.init_db()


# ---------------------------------------------------------------- helpers
def _public_row(r):
    keep = ["stock_id", "business_id", "business_name", "business_type", "area", "raw_name", "part_no", "category",
            "qty", "price_inr", "condition", "updated_at", "source", "label", "fit_notes", "reject_reasons",
            "km", "days_old", "partial", "score", "factors", "weights", "reason", "lat", "lon", "confidence",
            "method", "text_sim"]
    out = {k: r.get(k) for k in keep if k in r}
    out["category_label"] = CATEGORY_LABELS.get(r.get("category"), r.get("category"))
    return out


def _request_view(request_id):
    r = CON.execute("SELECT * FROM requests WHERE request_id=?", (request_id,)).fetchone()
    if r is None:
        raise HTTPException(404, "request not found")
    biz = db.businesses(CON)
    alerts = []
    for a in CON.execute("SELECT * FROM alerts WHERE request_id=? ORDER BY alert_id", (request_id,)):
        d = dict(a)
        d["business_name"] = biz[d["business_id"]]["name"]
        alerts.append(d)
    out = dict(r)
    out["parsed"] = json.loads(out.pop("parsed_json"))
    out["results"] = json.loads(out.pop("results_json"))
    sc = out.pop("stock_change_json", None)
    out["stock_change"] = json.loads(sc) if sc else None
    out["buyer_name"] = biz[out["buyer_id"]]["name"]
    out["alerts"] = alerts
    out["server_time"] = bc.now()
    return out


# ---------------------------------------------------------------- read endpoints
ENV_PATH = os.path.join(ROOT, ".env")


def _masked_key():
    k = os.environ.get("GEMINI_API_KEY", "")
    return ("…" + k[-4:]) if len(k) >= 8 else None


@app.get("/api/health")
def health():
    return {"ok": True, "photo_reading": bool(os.environ.get("GEMINI_API_KEY")), "key_hint": _masked_key()}


class KeyIn(BaseModel):
    api_key: str


def _is_local(request: Request):
    host = request.client.host if request.client else ""
    return host in ("127.0.0.1", "::1", "localhost", "testclient") or os.environ.get("ALLOW_KEY_SETUP") == "1"


def _write_env_key(key):
    """Save the key to gemini_key.txt (git-ignored), the one place PartBridge AI keeps it."""
    with open(KEY_FILE, "w", encoding="utf-8") as f:
        f.write(key + "\n")


@app.post("/api/settings/gemini-key")
def set_gemini_key(body: KeyIn, request: Request):
    """Paste-and-go setup: checks the key with Google, saves it to .env, turns photo reading on at once.
    Only allowed from this computer, so a deployed site can't be reconfigured by visitors."""
    if not _is_local(request):
        raise HTTPException(403, "The API key can only be set from the computer running PartBridge AI.")
    key = body.api_key.strip().strip('"').strip("'")
    if key.upper().startswith("GEMINI_API_KEY="):
        key = key.split("=", 1)[1].strip()
    if len(key) < 20 or " " in key:
        raise HTTPException(400, "That doesn't look like an API key. Copy the whole key from Google AI Studio.")
    warning = None
    try:
        import httpx
        r = httpx.get("https://generativelanguage.googleapis.com/v1beta/models", params={"key": key, "pageSize": 1},
                      timeout=10)
        google_error = {}
        try:
            google_error = r.json().get("error", {}) if r.headers.get("content-type", "").startswith("application/json") else {}
        except ValueError:
            pass
        if r.status_code in (400, 401, 403) and "key" in str(google_error.get("message", "")).lower():
            raise HTTPException(400, "Google rejected this key. Check you copied it fully, or create a new one in Google AI Studio.")
        if r.status_code != 200 and not google_error:
            warning = "Saved, but Google could not be reached to check the key. It will be tried on the first photo."
    except HTTPException:
        raise
    except Exception:
        warning = "Saved, but the key could not be checked (no internet?). It will be tried on the first photo."
    _write_env_key(key)
    os.environ["GEMINI_API_KEY"] = key
    return {"ok": True, "photo_reading": True, "key_hint": _masked_key(), "warning": warning}


@app.delete("/api/settings/gemini-key")
def remove_gemini_key(request: Request):
    if not _is_local(request):
        raise HTTPException(403, "The API key can only be changed from the computer running PartBridge AI.")
    if os.path.exists(KEY_FILE):
        os.remove(KEY_FILE)
    os.environ.pop("GEMINI_API_KEY", None)
    return {"ok": True, "photo_reading": False}


@app.get("/api/businesses")
def get_businesses():
    with LOCK:
        biz = db.businesses(CON)
        counts = Counter(r["business_id"] for r in CON.execute("SELECT business_id FROM stock WHERE COALESCE(qty,1)>0"))
    return [dict(b, stock_rows=counts.get(k, 0)) for k, b in biz.items()]


@app.get("/api/stock")
def get_stock(business_id: Optional[str] = None):
    with LOCK:
        rows = db.stock_rows(CON, business_id)
        biz = db.businesses(CON)
    for r in rows:
        r["business_name"] = biz[r["business_id"]]["name"]
    return [_public_row(r) for r in rows]


# ---------------------------------------------------------------- buyer: request + match
class RequestIn(BaseModel):
    buyer_id: str
    text: str
    qty: Optional[int] = None
    urgency: Optional[str] = "auto"


@app.post("/api/request")
def create_request(body: RequestIn):
    t0 = time.perf_counter()
    with LOCK:
        biz = db.businesses(CON)
        if body.buyer_id not in biz:
            raise HTTPException(400, "unknown buyer")
        buyer = biz[body.buyer_id]
        req = parse_request(body.text, body.qty, body.urgency)
        m = match(req, db.stock_rows(CON))
        ranked = {k: rank(m[k], req, buyer, biz) for k in ("exact", "alternative", "unverified")}
        rejected = rank([dict(r, label="unverified") for r in m["rejected"]], req, buyer, biz)
        for r in rejected:
            r["label"] = "rejected"
            r["reason"] = "Rejected: " + "; ".join(r["reject_reasons"])
        plan = combination_plan(ranked["exact"], req["qty"])
        ms = round((time.perf_counter() - t0) * 1000)
        results = {
            "exact": [_public_row(r) for r in ranked["exact"]],
            "alternative": [_public_row(r) for r in ranked["alternative"]],
            "unverified": [_public_row(r) for r in ranked["unverified"]],
            "rejected": [_public_row(r) for r in rejected],
            "combination_plan": plan,
            "suggested_broadcast": [r["stock_id"] for r in ranked["exact"][:bc.TOP_N[req["urgency"]]]],
            "elapsed_ms": ms,
        }
        cur = CON.execute(
            "INSERT INTO requests (buyer_id, text, parsed_json, results_json, qty, urgency, status, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (body.buyer_id, body.text, json.dumps(req), json.dumps(results), req["qty"], req["urgency"], "open",
             bc.now()))
        CON.commit()
        return _request_view(cur.lastrowid)


@app.get("/api/requests")
def list_requests(buyer_id: str, limit: int = 50):
    """Purchase history for one buyer, newest first."""
    with LOCK:
        biz = db.businesses(CON)
        rows = CON.execute("SELECT * FROM requests WHERE buyer_id=? ORDER BY request_id DESC LIMIT ?",
                           (buyer_id, limit)).fetchall()
        out = []
        for r in rows:
            p = json.loads(r["parsed_json"])
            item = {
                "request_id": r["request_id"], "text": r["text"], "part_no": p.get("part_no"),
                "category": CATEGORY_LABELS.get(p.get("category"), p.get("category")),
                "qty": r["qty"], "urgency": r["urgency"], "status": r["status"],
                "created_at": r["created_at"], "confirmed_at": r["confirmed_at"], "completed_at": r["completed_at"],
                "holder": None, "price_inr": None, "qty_received": None, "minutes": None,
            }
            if r["confirmed_alert_id"]:
                a = CON.execute("SELECT * FROM alerts WHERE alert_id=?", (r["confirmed_alert_id"],)).fetchone()
                item["holder"] = biz[a["business_id"]]["name"]
                item["price_inr"] = a["price_inr"]
                item["qty_received"] = a["qty_offered"] or r["qty"]
            if r["completed_at"]:
                item["minutes"] = round((datetime.fromisoformat(r["completed_at"]) -
                                         datetime.fromisoformat(r["created_at"])).total_seconds() / 60, 1)
            out.append(item)
    done = [i for i in out if i["status"] == "completed"]
    spend = sum((i["price_inr"] or 0) * (i["qty_received"] or 0) for i in done)
    return {
        "requests": out,
        "summary": {
            "total": len(out), "completed": len(done),
            "in_progress": sum(1 for i in out if i["status"] in ("open", "broadcast", "confirmed", "no_response")),
            "spend_inr": spend,
            "avg_minutes": round(sum(i["minutes"] for i in done) / len(done), 1) if done else None,
        },
    }


@app.get("/api/request/{request_id}")
def get_request(request_id: int):
    with LOCK:
        return _request_view(request_id)


class BroadcastIn(BaseModel):
    stock_ids: Optional[List[int]] = None


@app.post("/api/request/{request_id}/broadcast")
def broadcast(request_id: int, body: BroadcastIn):
    with LOCK:
        view = _request_view(request_id)
        if view["status"] not in ("open", "no_response"):
            raise HTTPException(400, f"request is already {view['status']}")
        res = view["results"]
        pool = {r["stock_id"]: r for k in ("exact", "alternative", "unverified") for r in res[k]}
        ids = body.stock_ids or res["suggested_broadcast"]
        chosen = [pool[i] for i in ids if i in pool]
        if not chosen:
            raise HTTPException(400, "no holders selected to alert")
        links = bc.create_alerts(CON, request_id, chosen, view["buyer_name"], view["parsed"])
        out = _request_view(request_id)
        wa = {l["alert_id"]: l["whatsapp"] for l in links}
        for a in out["alerts"]:
            a["whatsapp"] = wa.get(a["alert_id"])
        return out


@app.post("/api/request/{request_id}/handover")
def handover(request_id: int):
    with LOCK:
        try:
            change = bc.handover(CON, request_id)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return _request_view(request_id)


# ---------------------------------------------------------------- supplier: alerts
@app.get("/api/alerts")
def get_alerts(business_id: str):
    with LOCK:
        biz = db.businesses(CON)
        rows = CON.execute("""SELECT a.*, r.text, r.qty AS need_qty, r.urgency, r.buyer_id, r.parsed_json, r.status AS request_status,
                              r.created_at AS request_created, s.raw_name, s.qty AS have_qty, s.part_no
                              FROM alerts a JOIN requests r ON r.request_id=a.request_id
                              JOIN stock s ON s.stock_id=a.stock_id
                              WHERE a.business_id=? ORDER BY a.alert_id DESC""", (business_id,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        p = json.loads(d.pop("parsed_json"))
        d["buyer_name"] = biz[d["buyer_id"]]["name"]
        d["buyer_area"] = biz[d["buyer_id"]]["area"]
        d["requested_part"] = p.get("part_no") or p.get("text")
        out.append(d)
    return out


class RespondIn(BaseModel):
    action: str  # confirm | decline
    price_inr: Optional[float] = None
    eta_minutes: Optional[int] = None
    qty: Optional[int] = None
    note: Optional[str] = None


@app.post("/api/alerts/{alert_id}/respond")
def respond(alert_id: int, body: RespondIn):
    if body.action not in ("confirm", "decline"):
        raise HTTPException(400, "action must be confirm or decline")
    with LOCK:
        try:
            bc.respond(CON, alert_id, body.action, body.price_inr, body.eta_minutes, body.qty, body.note)
        except ValueError as e:
            raise HTTPException(400, str(e))
        a = CON.execute("SELECT request_id FROM alerts WHERE alert_id=?", (alert_id,)).fetchone()
        return _request_view(a["request_id"])


# ---------------------------------------------------------------- supplier: stock intake
@app.post("/api/stock/upload")
async def upload_stock(file: UploadFile = File(...)):
    content = await file.read()
    try:
        rows, notes = parse_table(content, file.filename or "upload.csv")
    except Exception as e:
        raise HTTPException(400, f"Could not read this file: {e}")
    return {"rows": rows, "notes": notes, "source": f"file: {file.filename}"}


class TextIn(BaseModel):
    text: str


@app.post("/api/stock/text")
def stock_text(body: TextIn):
    return {"rows": parse_lines(body.text), "notes": ["One line per item; quantity read from the end of the line."],
            "source": "typed register lines"}


@app.post("/api/stock/photo")
async def stock_photo(file: UploadFile = File(...)):
    content = await file.read()
    try:
        rows = read_photo(content, file.content_type)
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    return {"rows": rows, "notes": ["Read from photo by vision AI: check every row before saving."],
            "source": f"register photo: {file.filename}"}


class ConfirmRow(BaseModel):
    raw_name: str
    qty: Optional[int] = None
    price_inr: Optional[float] = None


class ConfirmIn(BaseModel):
    business_id: str
    rows: List[ConfirmRow]
    source: Optional[str] = "upload"


@app.post("/api/stock/confirm")
def confirm_stock(body: ConfirmIn):
    with LOCK:
        if body.business_id not in db.businesses(CON):
            raise HTTPException(400, "unknown business")
        today = date.today().isoformat()
        for r in body.rows:
            CON.execute(db.INSERT_STOCK, db.stock_record(body.business_id, r.raw_name, r.qty, r.price_inr, "as uploaded",
                                                         today, body.source))
        CON.commit()
    return {"saved": len(body.rows)}


class QtyIn(BaseModel):
    qty: Optional[int] = None


@app.post("/api/stock/{stock_id}/qty")
def set_qty(stock_id: int, body: QtyIn):
    with LOCK:
        CON.execute("UPDATE stock SET qty=?, updated_at=? WHERE stock_id=?", (body.qty, date.today().isoformat(), stock_id))
        CON.commit()
    return {"ok": True}


# ---------------------------------------------------------------- dashboard
@app.get("/api/stats")
def stats():
    with LOCK:
        stock = db.stock_rows(CON)
        reqs = [dict(r) for r in CON.execute("SELECT * FROM requests")]
    recognised = sum(1 for s in stock if s["part_no"] and (s["confidence"] or 0) >= 0.8)
    by_cat = Counter(CATEGORY_LABELS.get(s["category"], "Unrecognised") if s["category"] else "Unrecognised"
                     for s in stock)
    parts = Counter()
    for r in reqs:
        p = json.loads(r["parsed_json"])
        parts[p.get("part_no") or (CATEGORY_LABELS.get(p.get("category")) or "other")] += 1
    mins = []
    for r in reqs:
        if r["confirmed_at"]:
            mins.append((datetime.fromisoformat(r["confirmed_at"]) - datetime.fromisoformat(r["created_at"])).total_seconds() / 60)
    return {
        "stock_rows": len(stock), "recognised_rows": recognised,
        "stock_by_category": by_cat.most_common(),
        "requests_total": len(reqs),
        "requests_by_status": Counter(r["status"] for r in reqs).most_common(),
        "top_requested": parts.most_common(8),
        "avg_minutes_to_confirm": round(sum(mins) / len(mins), 1) if mins else None,
    }


@app.post("/api/admin/reset")
def reset():
    global CON
    with LOCK:
        CON.close()
        CON = db.init_db(reset=True)
    return {"ok": True}


app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
