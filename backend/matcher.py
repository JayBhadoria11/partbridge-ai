"""Matching engine: labels every stock record against a request.

Labels
  exact        same clean part number
  alternative  different part, but every hard engineering rule passes  -> engineer must verify
  unverified   record could not be read as a known part, but its text is similar -> check by phone
  rejected     same category but a hard rule fails (wrong size, too low a rating) -> never suggested

Similar text alone never makes a part "fit": text similarity only decides which
unrecognised records are worth a phone call, and which rejected look-alikes to show.
"""
from .catalogue import text_similarity
from .rules import check_compat

MAX_REJECTED_SHOWN = 6
UNVERIFIED_MIN_SIM = 0.35


def match(req, stock_rows):
    exact, alternatives, unverified, rejected = [], [], [], []
    target_cat = req["category"]
    target_pn = req["part_no"]
    query_text = f"{target_pn or ''} {req.get('part_name') or ''} {req['text']}"

    for row in stock_rows:
        if row["qty"] is not None and row["qty"] <= 0:
            continue
        item = dict(row)
        if req["mode"] == "part" and row["part_no"] and row["part_no"] == target_pn:
            item.update(label="exact", fit_notes=[], reject_reasons=[])
            exact.append(item)
            continue
        if req["mode"] in ("part", "need") and row["category"] == target_cat and row["specs"]:
            ok, reasons, notes = check_compat(target_cat, req["target_specs"], row["specs"])
            if ok:
                item.update(label="alternative", fit_notes=notes, reject_reasons=[])
                alternatives.append(item)
            else:
                item.update(label="rejected", fit_notes=notes, reject_reasons=reasons)
                rejected.append(item)
            continue
        if not row["part_no"]:
            unverified.append(item)  # filtered by text similarity below

    # Unrecognised records: keep only those whose text is genuinely close to the request
    if unverified:
        sims = text_similarity(query_text, [u["raw_name"] for u in unverified])
        kept = []
        for u, s in zip(unverified, sims):
            same_cat = target_cat and u.get("category") == target_cat
            if s >= UNVERIFIED_MIN_SIM or (same_cat and s >= 0.2):
                u.update(label="unverified", text_sim=round(s, 2), reject_reasons=[],
                         fit_notes=["Record not recognised as a known part: confirm the part and specs by phone"])
                kept.append(u)
        unverified = kept

    # Show only the most similar-looking rejected records ("look-alikes")
    if rejected:
        sims = text_similarity(query_text, [f"{r['part_no'] or ''} {r['raw_name']}" for r in rejected])
        for r, s in zip(rejected, sims):
            r["text_sim"] = round(s, 2)
        rejected.sort(key=lambda r: -r["text_sim"])
        rejected = rejected[:MAX_REJECTED_SHOWN]

    return {"exact": exact, "alternative": alternatives, "unverified": unverified, "rejected": rejected}
