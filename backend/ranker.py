"""Ranks matching holders with a transparent weighted score and writes the reason line.

Score = w_fit*Fit + w_stock*Stock + w_dist*Distance + w_fresh*Freshness   (each factor 0..1)

  Fit        exact 1.0 · possible alternative 0.6 · unverified text match 0.3
  Stock      1.0 if enough, else have / need (partial); 0.5 if quantity unknown
  Distance   1 - km / 30, never below 0
  Freshness  1 - days since update / 30, never below 0

Critical requests weight distance more, because the line is already down.
"""
import math
from datetime import date

WEIGHTS = {
    "normal": {"fit": 0.40, "stock": 0.20, "distance": 0.25, "freshness": 0.15},
    "high": {"fit": 0.40, "stock": 0.15, "distance": 0.30, "freshness": 0.15},
    "critical": {"fit": 0.40, "stock": 0.10, "distance": 0.35, "freshness": 0.15},
}
FIT = {"exact": 1.0, "alternative": 0.6, "unverified": 0.3}
LABEL_TEXT = {"exact": "Exact match", "alternative": "Possible alternative (engineer must verify)",
              "unverified": "Unverified text match"}
MAX_KM = 30.0
MAX_DAYS = 30.0


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def days_since(iso_date, today=None):
    today = today or date.today()
    return max(0, (today - date.fromisoformat(iso_date[:10])).days)


def rank(candidates, req, buyer, businesses):
    w = WEIGHTS.get(req["urgency"], WEIGHTS["normal"])
    need = req["qty"]
    out = []
    for c in candidates:
        if c["business_id"] == buyer["business_id"]:
            continue  # don't recommend the buyer's own stores
        b = businesses[c["business_id"]]
        km = haversine_km(buyer["lat"], buyer["lon"], b["lat"], b["lon"])
        days = days_since(c["updated_at"])
        fit = FIT[c["label"]]
        if c["qty"] is None:
            stock_s, stock_txt, partial = 0.5, "quantity not recorded, confirm", False
        elif c["qty"] >= need:
            stock_s, stock_txt, partial = 1.0, f"{c['qty']} in stock (need {need})", False
        else:
            stock_s, stock_txt, partial = c["qty"] / need, f"only {c['qty']} of {need} needed (partial)", True
        dist_s = max(0.0, 1 - km / MAX_KM)
        fresh_s = max(0.0, 1 - days / MAX_DAYS)
        score = w["fit"] * fit + w["stock"] * stock_s + w["distance"] * dist_s + w["freshness"] * fresh_s
        age = "updated today" if days == 0 else f"updated {days} day{'s' if days != 1 else ''} ago"
        if days > 30:
            age += " (old record, confirm first)"
        reason = f"{LABEL_TEXT[c['label']]} · {stock_txt} · {km:.1f} km · {age}"
        item = dict(c)
        item.update(
            business_name=b["name"], business_type=b["type"], area=b["area"], lat=b["lat"], lon=b["lon"],
            km=round(km, 1), days_old=days, partial=partial, score=round(score, 3),
            factors={"fit": round(fit, 2), "stock": round(stock_s, 2), "distance": round(dist_s, 2),
                     "freshness": round(fresh_s, 2)},
            weights=w, reason=reason,
        )
        out.append(item)
    # Hard constraint first: holders who can supply the full quantity come before partial ones
    out.sort(key=lambda x: (x["partial"], -x["score"]))
    return out


def combination_plan(ranked_exact, need):
    """If no single exact holder has enough, combine the best-scoring exact holders."""
    if not ranked_exact or any((c["qty"] or 0) >= need for c in ranked_exact):
        return None
    plan, total = [], 0
    for c in ranked_exact:
        if c["qty"]:
            take = min(c["qty"], need - total)
            plan.append({"stock_id": c["stock_id"], "business_name": c["business_name"], "take": take, "km": c["km"]})
            total += take
            if total >= need:
                break
    return {"parts": plan, "total": total, "enough": total >= need}
