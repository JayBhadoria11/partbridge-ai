"""Urgent broadcast and request tracking.

A critical request alerts the top holders at the same time. The first holder to
confirm wins; the other alerts are closed. On handover the holder's stock is
reduced automatically.

Request status:  open -> broadcast -> confirmed -> completed   (or: no_response)
Alert status:    alerted -> confirmed / declined / closed
"""
import json
from datetime import datetime, timezone
from urllib.parse import quote

TOP_N = {"critical": 3, "high": 2, "normal": 1}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def whatsapp_link(buyer_name, req, row):
    """wa.me link with the message pre-filled. No phone number is used for the demo
    (the user picks the contact in WhatsApp); with real members, add their number."""
    part = req.get("part_no") or req["text"]
    urgent = "URGENT - line down. " if req["urgency"] == "critical" else ""
    msg = (f"PartBridge AI: {urgent}{buyer_name} needs {req['qty']} x {part}. "
           f"Your stock record shows '{row['raw_name']}'"
           + (f" (qty {row['qty']})" if row.get("qty") is not None else "")
           + ". Please confirm availability, price and pickup time on PartBridge.")
    return "https://wa.me/?text=" + quote(msg)


def create_alerts(con, request_id, chosen_rows, buyer_name, req):
    created = []
    for row in chosen_rows:
        cur = con.execute(
            "INSERT INTO alerts (request_id, stock_id, business_id, status, created_at) VALUES (?,?,?,?,?)",
            (request_id, row["stock_id"], row["business_id"], "alerted", now()))
        created.append({"alert_id": cur.lastrowid, "stock_id": row["stock_id"], "business_id": row["business_id"],
                        "business_name": row.get("business_name"), "whatsapp": whatsapp_link(buyer_name, req, row)})
    con.execute("UPDATE requests SET status='broadcast', broadcast_at=? WHERE request_id=?", (now(), request_id))
    con.commit()
    return created


def respond(con, alert_id, action, price=None, eta=None, qty=None, note=None):
    a = con.execute("SELECT * FROM alerts WHERE alert_id=?", (alert_id,)).fetchone()
    if a is None:
        raise ValueError("alert not found")
    r = con.execute("SELECT * FROM requests WHERE request_id=?", (a["request_id"],)).fetchone()
    if a["status"] != "alerted":
        raise ValueError(f"alert is already {a['status']}")
    if action == "decline":
        con.execute("UPDATE alerts SET status='declined', note=?, responded_at=? WHERE alert_id=?",
                    (note, now(), alert_id))
        left = con.execute("SELECT COUNT(*) FROM alerts WHERE request_id=? AND status='alerted'",
                           (a["request_id"],)).fetchone()[0]
        if left == 0 and r["status"] == "broadcast":
            con.execute("UPDATE requests SET status='no_response' WHERE request_id=?", (a["request_id"],))
        con.commit()
        return
    if r["status"] not in ("broadcast", "no_response"):
        raise ValueError("this request has already been confirmed by another holder")
    con.execute("UPDATE alerts SET status='confirmed', price_inr=?, eta_minutes=?, qty_offered=?, note=?, "
                "responded_at=? WHERE alert_id=?", (price, eta, qty, note, now(), alert_id))
    con.execute("UPDATE alerts SET status='closed' WHERE request_id=? AND status='alerted'", (a["request_id"],))
    con.execute("UPDATE requests SET status='confirmed', confirmed_at=?, confirmed_alert_id=? WHERE request_id=?",
                (now(), alert_id, a["request_id"]))
    con.commit()


def handover(con, request_id):
    r = con.execute("SELECT * FROM requests WHERE request_id=?", (request_id,)).fetchone()
    if r is None or r["status"] != "confirmed":
        raise ValueError("request is not confirmed yet")
    a = con.execute("SELECT * FROM alerts WHERE alert_id=?", (r["confirmed_alert_id"],)).fetchone()
    s = con.execute("SELECT * FROM stock WHERE stock_id=?", (a["stock_id"],)).fetchone()
    taken = a["qty_offered"] or r["qty"]
    before = s["qty"]
    after = None if before is None else max(0, before - taken)
    con.execute("UPDATE stock SET qty=?, updated_at=? WHERE stock_id=?", (after, now()[:10], s["stock_id"]))
    con.execute("UPDATE alerts SET status='handed_over' WHERE alert_id=?", (a["alert_id"],))
    change = {"stock_id": s["stock_id"], "before": before, "taken": taken, "after": after}
    con.execute("UPDATE requests SET status='completed', completed_at=?, stock_change_json=? WHERE request_id=?",
                (now(), json.dumps(change), request_id))
    con.commit()
    return change
