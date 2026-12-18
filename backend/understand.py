"""Request understanding: plain words in, structured request out.

"Need 4 bearings 6205-2RS urgently, line down"
  -> part 6205-2RS (bearing, 25 x 52 x 15 mm), quantity 4, urgency critical

"need temperature sensor for furnace up to 800 C"
  -> no exact part; a NEED: category temperature sensor, max temperature >= 800 °C
"""
import re

from .normalise import NUM_WORDS, clean, normalise
from .rules import CATEGORY_LABELS, COMPAT, fmt_spec

CRITICAL_WORDS = r"URGENT|LINE DOWN|LINE STOP|BREAKDOWN|BROKE ?DOWN|STOPPED|ASAP|EMERGENCY|IMMEDIATE|PRODUCTION STOP"
HIGH_WORDS = r"TODAY|TOMORROW|24 ?H(OU)?RS?|WITHIN A DAY|SOON"


def extract_qty(t, spans):
    s = t
    for sp in sorted(spans, key=len, reverse=True):
        if sp:
            s = s.replace(sp, " ")
    s = re.sub(r"\s+", " ", s).strip()
    patterns = [
        r"QTY\s*[:=\-]?\s*(\d{1,3})\b",
        r"\b(\d{1,3})\s*(?:NOS?\b|NO\.|PCS\b|PC\b|PIECES?\b|UNITS?\b|SETS?\b)",
        r"\bX\s*(\d{1,3})\b",
        r"(?:NEED|REQUIRE[D]?|WANT|REQ)\s+(\d{1,3})\b",
        r"^(\d{1,3})\s+[A-Z]",
    ]
    for p in patterns:
        m = re.search(p, s)
        if m:
            return int(m.group(1)), "stated"
    m = re.search(r"\b(" + "|".join(NUM_WORDS) + r")\b", s)
    if m:
        return NUM_WORDS[m.group(1)], "stated"
    return 1, "not stated, assumed 1"


def extract_urgency(t):
    if re.search(CRITICAL_WORDS, t):
        return "critical"
    if re.search(HIGH_WORDS, t):
        return "high"
    return "normal"


def parse_request(text, qty=None, urgency=None):
    t = clean(text)
    n = normalise(text)
    q, q_src = extract_qty(t, n["spans"])
    if qty:
        q, q_src = int(qty), "entered"
    u = extract_urgency(t)
    u_src = "from words" if u != "normal" else "default"
    if urgency and urgency != "auto":
        u, u_src = urgency, "selected"

    req = {
        "text": text, "qty": q, "qty_source": q_src, "urgency": u, "urgency_source": u_src,
        "category": n["category"], "part_no": None, "part_name": None, "target_specs": {},
        "method": n["method"], "confidence": n["confidence"], "mode": "unknown", "notes": [],
    }

    # requirement values written in the text (e.g. "up to 800 C") are minimums
    req_specs = {}
    if n["category"] in COMPAT:
        rule = COMPAT[n["category"]]
        for k, v in n["attrs"].items():
            if k in rule["eq"] or k in rule["ge"]:
                req_specs[k] = v

    if n["part_no"] and n["method"] in ("pattern", "attributes"):
        req["mode"] = "part"
        req["part_no"] = n["part_no"]
        req["part_name"] = n["name"]
        specs = dict(n["specs"])
        for k in ("max_temp_c",):  # a stated minimum rating overrides the catalogue value
            if k in req_specs:
                specs[k] = req_specs[k]
        req["target_specs"] = specs
    elif n["category"] and req_specs:
        req["mode"] = "need"
        req["target_specs"] = req_specs
        req["notes"].append("No exact part named: showing parts that meet the stated need. An engineer must choose.")
    elif n["category"]:
        req["mode"] = "vague"
        req["notes"].append(f"Please add a part number or key sizes for the {CATEGORY_LABELS[n['category']].lower()}.")
    else:
        req["mode"] = "unknown"
        req["notes"].append("Part not recognised: showing text matches only. Add a part number for a safe match.")

    if req["mode"] == "part" and req["part_no"] and req["category"] == "bearing" and "-" not in req["part_no"]:
        req["notes"].append("Seal type (2RS rubber / ZZ metal) not stated: all seal types shown as alternatives.")

    chips = []
    if req["category"]:
        chips.append(("Category", CATEGORY_LABELS.get(req["category"], req["category"])))
    if req["part_no"]:
        chips.append(("Part", req["part_no"]))
    for k, v in req["target_specs"].items():
        if v is not None and k not in ("seal",):
            is_min = req["mode"] == "need" and k in COMPAT.get(req["category"], {}).get("ge", [])
            chips.append(("Needs" if is_min else "Spec", ("at least " if is_min else "") + fmt_spec(k, v)))
    chips.append(("Quantity", f"{q} ({q_src})"))
    chips.append(("Urgency", f"{u} ({u_src})"))
    req["chips"] = [{"label": a, "value": b} for a, b in chips]
    return req
