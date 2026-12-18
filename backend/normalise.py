"""Turns messy part descriptions into a clean part number + specs.

Examples it handles:
    "brg 6205 2rs"         -> 6205-2RS  (bearing, 25 x 52 x 15 mm)
    "BRG.6204.2RSH"        -> 6204-2RS
    "63052RSH"             -> 6305-2RS
    "b 52 vbelt"           -> B-52
    "schneider LC1 D32"    -> LC1D32
    "SV half inch 230VAC"  -> SV-1_2IN-230VAC (solenoid valve 1/2", 230 V AC coil)

Order of methods (most reliable first):
  1. pattern    - regular expressions for structured codes (bearings, belts, contactors)
  2. attributes - category keywords + extracted specs leave exactly one catalogue part
  3. best_guess - several catalogue parts fit; TF-IDF picks the closest (flagged "check")
  4. text_only  - TF-IDF over the whole catalogue (low confidence, flagged)
  5. none       - not recognised; kept as text, never thrown away
"""
import re

from .catalogue import BEARING_BASES, BY_PART, CATALOGUE, tfidf_best

BEARING_RE = re.compile(r"(?<![\d/])(6[0-3]\d{2})\s*[-. ]?\s*(2\s*RS[1H]?|ZZ|2Z)?(?!\d)")
BELT_RE = re.compile(r"(?<![A-Z0-9])([ABC])\s*-?\s*(\d{2,3})(?!\d)")
CONTACTOR_RE = re.compile(r"LC1\s*-?\s*D\s*(\d{2})")

NUM_WORDS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5, "SIX": 6, "SEVEN": 7, "EIGHT": 8,
             "NINE": 9, "TEN": 10, "TWELVE": 12, "TWENTY": 20}


def clean(text):
    t = (text or "").upper()
    t = t.replace("″", '"').replace("”", '"').replace("“", '"').replace("''", '"')
    t = re.sub(r"(?<=[A-Z0-9])\.(?=[A-Z0-9])", " ", t)  # BRG.6205.2RS -> BRG 6205 2RS
    t = re.sub(r"\s+", " ", t).strip()
    return t


def category_hint(t):
    if BEARING_RE.search(t) and (re.search(r"\b(BEARING|BRG)\b", t) or re.fullmatch(r"[A-Z ]*6[0-3]\d{2}.*", t)):
        return "bearing"
    if re.search(r"\b(BEARING|BRG)\b", t):
        return "bearing"
    if CONTACTOR_RE.search(t) or "CONTACTOR" in t:
        return "contactor"
    if "BELT" in t or "FENNER" in t or re.fullmatch(r"[ABC]\s*-?\s*\d{2,3}", t):
        return "v_belt"
    if re.search(r"PT\s*-?\s*100|RTD|THERMO\s*COUPLE|\b[KJ][\s-]*TYPE\b|\bTYPE[\s-]*[KJ]\b|\bTC\b|\b[KJ]-TC\b|TEMP", t):
        return "temp_sensor"
    if re.search(r"PROX|INDUCTIVE", t):
        return "prox_sensor"
    if re.search(r"PRESS|TRANSMITTER|TRANSDUCER", t) or (re.search(r"\bBAR\b|\dBAR", t) and "4-20" in t.replace(" ", "")):
        return "pressure_sensor"
    if "SOLENOID" in t or re.search(r"\bSV\b|\bSOV\b", t):
        return "solenoid_valve"
    if "BALL VALVE" in t or re.search(r"\bBV\b", t):
        return "ball_valve"
    return None


def extract_attrs(t):
    """Pull specs that are written in the text. Returns (attrs, spans) where spans are text pieces used."""
    a, spans = {}, []

    def take(m):
        spans.append(m.group(0))

    m = re.search(r"PT\s*-?\s*100", t)
    if m:
        a["sensor_type"] = "PT100"
        take(m)
    elif re.search(r"\bK[\s-]*TYPE\b|\bTYPE[\s-]*K\b|\bTC[\s-]*K\b|\bK[\s-]*TC\b", t):
        a["sensor_type"] = "K"
    elif re.search(r"\bJ[\s-]*TYPE\b|\bTYPE[\s-]*J\b|\bTC[\s-]*J\b|THERMOCOUPLE\s*J\b", t):
        a["sensor_type"] = "J"

    m = re.search(r"(\d{3,4})\s*°?\s*(?:DEG\w*\s*)?C\b", t)
    if m:
        a["max_temp_c"] = int(m.group(1))
        take(m)

    m = re.search(r"\bM(8|12|18|30)\b", t)
    if m:
        a["thread"] = "M" + m.group(1)
        take(m)
    m = re.search(r"\b(PNP|NPN)\b", t)
    if m:
        a["output"] = m.group(1)
    m = re.search(r"4\s*-\s*20\s*M?A?", t)
    if m:
        a["output"] = "4-20mA"
        take(m)

    m = re.search(r"(?:0\s*-\s*)?(\d+(?:\.\d+)?)\s*BAR", t)
    if m:
        a["max_bar"] = float(m.group(1))
        take(m)
    m = re.search(r"\bPN\s*(\d{2})\b", t)
    if m:
        a["max_bar"] = float(m.group(1))
        take(m)

    m = re.search(r"(?<![\d.])(\d)\s*/\s*(\d)\s*(?:\"|INCH\b|IN\b)?", t)
    if m:
        a["size_in"] = round(int(m.group(1)) / int(m.group(2)), 3)
        take(m)
    elif re.search(r"\bHALF\b", t):
        a["size_in"] = 0.5
    else:
        m = re.search(r"(?<![\d/.\-A-Z])(\d(?:\.\d+)?)\s*(?:\"|INCH\b|IN\b)", t)
        if m:
            a["size_in"] = float(m.group(1))
            take(m)

    m = re.search(r"(\d{2,3})\s*V?\s*(AC|DC)\b", t)
    if m:
        v = int(m.group(1))
        a["coil_v"] = f"{230 if v in (220, 230, 240) else v}V{m.group(2)}"
        take(m)
    else:
        m = re.search(r"\b(220|230|240)\s*V\b", t)
        if m:
            a["coil_v"] = "230VAC"
            take(m)
        m2 = re.search(r"\b(12|24)\s*V\b", t)
        if m2 and "coil_v" not in a:
            a["coil_v"] = f"{m2.group(1)}VDC"
            take(m2)

    if "SCREW" in t:
        a["connection"] = "screwed"
    m = re.search(r"\b(\d{2})\s*(?:A|AMP|AMPS)\b", t)
    if m:
        a["current_a"] = int(m.group(1))
        take(m)
    return a, spans


def _result(part_no, method, confidence, attrs, spans, category=None, specs=None):
    item = BY_PART.get(part_no) if part_no else None
    return {
        "part_no": part_no,
        "category": item["category"] if item else category,
        "name": item["name"] if item else None,
        "specs": dict(item["specs"]) if item else (specs or {}),
        "method": method,
        "confidence": round(confidence, 2),
        "attrs": attrs,
        "spans": spans,
    }


def normalise(text):
    t = clean(text)
    attrs, spans = extract_attrs(t)

    # 1. structured codes
    m = BEARING_RE.search(t)
    if m and m.group(1) in BEARING_BASES:
        base, seal = m.group(1), (m.group(2) or "").replace(" ", "")
        seal = "2RS" if seal.startswith("2RS") else "ZZ" if seal in ("ZZ", "2Z") else ""
        pn = f"{base}-{seal}" if seal else base
        return _result(pn, "pattern", 0.95 if seal else 0.85, attrs, spans + [m.group(0)])
    m = CONTACTOR_RE.search(t)
    if m and f"LC1D{m.group(1)}" in BY_PART:
        return _result(f"LC1D{m.group(1)}", "pattern", 0.95, attrs, spans + [m.group(0)])
    hint = category_hint(t)
    if hint == "v_belt":
        m = BELT_RE.search(t)
        if m:
            pn = f"{m.group(1)}-{int(m.group(2))}"
            if pn in BY_PART:
                return _result(pn, "pattern", 0.95, attrs, spans + [m.group(0)])
            return _result(None, "pattern", 0.6, attrs, spans + [m.group(0)], category="v_belt",
                           specs={"section": m.group(1), "length_in": int(m.group(2))})

    # 2-3. category keyword + attributes
    if hint:
        pool = [c for c in CATALOGUE if c["category"] == hint]
        fits = []
        for c in pool:
            ok = True
            for k, v in attrs.items():
                if k in ("max_temp_c", "range_mm"):
                    continue  # ratings in free text are often requirements, not identity
                if k in c["specs"] and c["specs"][k] is not None and str(c["specs"][k]).upper() != str(v).upper():
                    if not (isinstance(v, float) and float(c["specs"][k]) == v):
                        ok = False
                        break
            if ok:
                fits.append(c["part_no"])
        if len(fits) == 1:
            return _result(fits[0], "attributes", 0.9, attrs, spans)
        if len(fits) > 1 and attrs:
            pn, sim = tfidf_best(t, set(fits), k=1)[0]
            return _result(pn, "best_guess", min(0.65, 0.4 + sim / 2), attrs, spans, category=hint)
        return _result(None, "category_only", 0.3, attrs, spans, category=hint, specs={})

    # 4. text only
    best = tfidf_best(t, k=1)
    if best and best[0][1] >= 0.6:
        return _result(best[0][0], "text_only", min(0.55, best[0][1]), attrs, spans)
    return _result(None, "none", 0.0, attrs, spans)


def status_for(result):
    """recognised / check / unrecognised - shown to suppliers when they upload stock."""
    if result["part_no"] and result["confidence"] >= 0.8:
        return "recognised"
    if result["part_no"] or result["category"]:
        return "check"
    return "unrecognised"
