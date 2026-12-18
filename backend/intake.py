"""Stock intake: messy Excel/CSV files, typed-in register lines and register PHOTOS -> clean stock rows.

Every row is shown to the supplier as a preview (raw text next to the cleaned part
number) and saved only after they confirm. Nothing is silently thrown away.
"""
import base64
import io
import json
import os
import re

import pandas as pd

from .catalogue import BY_PART
from .normalise import normalise, status_for
from .rules import CATEGORY_LABELS

NAME_KEYS = ["item", "part", "description", "desc", "material", "particular", "name", "product", "spare"]
QTY_KEYS = ["qty", "quantity", "stock", "bal", "balance", "nos", "available", "closing"]
PRICE_KEYS = ["rate", "price", "cost", "mrp", "value"]


def parse_qty(value):
    """'6 nos' -> (6, ''), 'approx 5' -> (5, 'approximate'), '' -> (None, 'not recorded')."""
    if value is None:
        return None, "not recorded"
    s = str(value).strip()
    if s == "" or s.lower() in ("nan", "none", "-"):
        return None, "not recorded"
    m = re.search(r"\d+(?:\.\d+)?", s)
    if not m:
        return None, f"unclear quantity '{s}'"
    q = int(float(m.group(0)))
    rest = (s[:m.start()] + s[m.end():]).strip().lower()
    note = ""
    if re.search(r"approx|about|~|around", rest):
        note = "approximate"
    elif rest and not re.fullmatch(r"(nos?|no\.|pcs?|pieces?|units?|sets?|\.)?", rest):
        note = f"unit '{rest}'"
    return q, note


def parse_price(value):
    if value is None:
        return None
    m = re.search(r"\d+(?:\.\d+)?", str(value).replace(",", ""))
    return float(m.group(0)) if m else None


def preview_row(raw_name, qty, qty_note="", price=None):
    n = normalise(raw_name)
    st = status_for(n)
    item = BY_PART.get(n["part_no"]) if n["part_no"] else None
    return {
        "raw_name": raw_name, "qty": qty, "qty_note": qty_note, "price_inr": price,
        "part_no": n["part_no"], "part_name": item["name"] if item else None,
        "category": CATEGORY_LABELS.get(n["category"], n["category"]) if n["category"] else None,
        "confidence": n["confidence"], "method": n["method"], "status": st,
    }


def _find_col(header, keys):
    for i, h in enumerate(header):
        h = str(h).strip().lower()
        if any(k in h for k in keys):
            return i
    return None


def parse_table(content, filename):
    """Read a messy Excel/CSV stock sheet. Header row and column names are guessed."""
    name = filename.lower()
    if name.endswith((".xlsx", ".xlsm", ".xls")):
        df = pd.read_excel(io.BytesIO(content), header=None, dtype=str)
    else:
        text = content.decode("utf-8", errors="replace")
        df = pd.read_csv(io.StringIO(text), header=None, dtype=str, skip_blank_lines=False,
                         on_bad_lines="skip", engine="python")
    df = df.fillna("")
    rows = df.values.tolist()

    header_idx, name_col, qty_col, price_col = None, None, None, None
    for i, row in enumerate(rows[:15]):
        nc = _find_col(row, NAME_KEYS)
        if nc is not None:
            header_idx, name_col = i, nc
            qty_col = _find_col(row, QTY_KEYS)
            price_col = _find_col(row, PRICE_KEYS)
            break
    notes = []
    if header_idx is None:
        # No recognisable header: the most text-heavy column is the name, the most numeric is qty
        notes.append("No header row found: guessed columns from their content.")
        cols = list(zip(*rows)) if rows else []
        alpha = [sum(len(re.findall(r"[A-Za-z]", str(v))) for v in col) for col in cols]
        digit = [sum(1 for v in col if re.fullmatch(r"\s*\d+(\.\d+)?\s*\w*\s*", str(v) or "x")) for col in cols]
        name_col = max(range(len(cols)), key=lambda i: alpha[i]) if cols else 0
        others = [i for i in range(len(cols)) if i != name_col]
        qty_col = max(others, key=lambda i: digit[i]) if others else None
        data = rows
    else:
        data = rows[header_idx + 1:]
        notes.append(f"Header found on row {header_idx + 1}: name = column {name_col + 1}"
                     + (f", qty = column {qty_col + 1}" if qty_col is not None else ", no qty column")
                     + (f", price = column {price_col + 1}" if price_col is not None else ""))

    out = []
    for row in data:
        raw = str(row[name_col]).strip() if name_col is not None and name_col < len(row) else ""
        if not raw or not re.search(r"[A-Za-z0-9]", raw):
            continue
        q, qn = parse_qty(row[qty_col] if qty_col is not None and qty_col < len(row) else None)
        price = parse_price(row[price_col]) if price_col is not None and price_col < len(row) else None
        out.append(preview_row(raw, q, qn, price))
    return out, notes


QTY_TAIL = re.compile(r"^(.*?)(?:\s*[-:x×=]\s*|\s+)(\d{1,3})\s*(nos?|no\.|pcs?|pieces|units)?\.?\s*$", re.I)


def parse_lines(text):
    """Lines typed from a paper register: 'brg 6205 2rs - 6 nos', 'V belt A48  2'."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        name, qty, note = line, None, "not recorded"
        m = QTY_TAIL.match(line)
        if m:
            cand_name = m.group(1).strip(" -:")
            # keep the number as part of the name if removing it breaks recognition (e.g. "V belt B 52")
            full = normalise(line)
            short = normalise(cand_name)
            if not (full["part_no"] and full["part_no"] != short["part_no"]):
                name, qty, note = cand_name, int(m.group(2)), ""
        out.append(preview_row(name, qty, note))
    return out


GEMINI_PROMPT = (
    "This is a photo of a spare-parts stock register from a small factory in India. "
    "Read every item row. Return ONLY a JSON array of objects with keys "
    "\"item\" (the part description exactly as written, keep codes like 6205-2RS) and "
    "\"qty\" (the quantity exactly as written, or \"\" if none). Do not invent rows. "
    "Skip headers, totals, dates and signatures."
)


def read_photo(content, mime_type):
    """Send a register photo to a vision model and return preview rows.

    Needs the environment variable GEMINI_API_KEY (free key from Google AI Studio).
    GEMINI_MODEL can override the model name.
    """
    import httpx

    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Photo reading is off: set GEMINI_API_KEY on the server (free key from "
                           "Google AI Studio), or type the register lines in the text box instead.")
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "contents": [{"parts": [
            {"text": GEMINI_PROMPT},
            {"inline_data": {"mime_type": mime_type or "image/jpeg", "data": base64.b64encode(content).decode()}},
        ]}],
        "generationConfig": {"response_mime_type": "application/json", "temperature": 0},
    }
    r = httpx.post(url, params={"key": key}, json=body, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"Vision model error {r.status_code}: {r.text[:300]}")
    data = r.json()
    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        items = json.loads(text)
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        raise RuntimeError(f"Could not read the model's answer: {e}")
    out = []
    for it in items if isinstance(items, list) else []:
        raw = str(it.get("item", "")).strip()
        if not raw:
            continue
        q, qn = parse_qty(it.get("qty"))
        out.append(preview_row(raw, q, qn))
    return out
