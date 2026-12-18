"""Measures PartBridge AI on the labelled test set.

Run from the project root:
    python -m backend.evaluate

Ground truth comes from data/stock_truth.csv (the real part behind every messy
stock line) and data/test_requests.csv (the part each request intends). The
expected answer for each request is derived from that truth with the
engineering rules, independently of the normaliser, so the numbers measure
whether messy text -> correct decisions.
"""
import csv
import json
import os
import sqlite3
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["PARTBRIDGE_DB"] = os.path.join(tempfile.mkdtemp(), "eval.db")

from . import db  # noqa: E402
from .catalogue import BY_PART  # noqa: E402
from .matcher import match  # noqa: E402
from .ranker import rank  # noqa: E402
from .rules import check_compat  # noqa: E402
from .understand import parse_request  # noqa: E402


def load_csv(name):
    with open(os.path.join(ROOT, "data", name), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "n/a"


def main():
    con = db.init_db(reset=True)
    stock = db.stock_rows(con)
    biz = db.businesses(con)
    truth = {int(r["stock_id"]): r["true_part_no"] for r in load_csv("stock_truth.csv")}

    # 1. Normalisation of messy stock names
    norm_ok = sum(1 for s in stock if (s["part_no"] or "") == truth[s["stock_id"]])
    wrong_confident = [s for s in stock if s["part_no"] and s["part_no"] != truth[s["stock_id"]]
                       and (s["confidence"] or 0) >= 0.8]

    # 2. Requests
    tp_e = fp_e = fn_e = 0
    tp_s = fp_s = fn_s = 0
    unsafe = []
    part_ok = qty_ok = top1_ok = top1_n = 0
    times = []
    tests = load_csv("test_requests.csv")
    for t in tests:
        t0 = time.perf_counter()
        req = parse_request(t["text"])
        m = match(req, stock)
        ranked_exact = rank(m["exact"], req, biz[t["buyer_id"]], biz)
        times.append((time.perf_counter() - t0) * 1000)

        intended = t["intended_part"]
        need = json.loads(t["requirement_json"]) if t["requirement_json"] else None
        if intended:
            part_ok += req["part_no"] == intended
            target_cat, target_specs = BY_PART[intended]["category"], BY_PART[intended]["specs"]
        else:
            part_ok += req["mode"] == "need" and req["category"] == need["category"]
            target_cat = need["category"]
            target_specs = {k: v for k, v in need.items() if k != "category"}
        qty_ok += req["qty"] == int(t["intended_qty"])

        exp_exact, exp_safe = set(), set()
        for s in stock:
            if s["business_id"] == t["buyer_id"] or (s["qty"] is not None and s["qty"] <= 0):
                continue
            tp = truth[s["stock_id"]]
            if not tp:
                continue
            if intended and tp == intended:
                exp_exact.add(s["stock_id"])
                exp_safe.add(s["stock_id"])
            elif BY_PART[tp]["category"] == target_cat and check_compat(target_cat, target_specs, BY_PART[tp]["specs"])[0]:
                exp_safe.add(s["stock_id"])

        got_exact = {s["stock_id"] for s in m["exact"] if s["business_id"] != t["buyer_id"]}
        got_safe = got_exact | {s["stock_id"] for s in m["alternative"] if s["business_id"] != t["buyer_id"]}
        tp_e += len(got_exact & exp_exact); fp_e += len(got_exact - exp_exact); fn_e += len(exp_exact - got_exact)
        tp_s += len(got_safe & exp_safe); fp_s += len(got_safe - exp_safe); fn_s += len(exp_safe - got_safe)
        for sid in got_safe - exp_safe:
            unsafe.append((t["test_id"], sid, truth[sid]))
        if exp_exact and ranked_exact:
            top1_n += 1
            top1_ok += ranked_exact[0]["stock_id"] in exp_exact

    n = len(tests)
    print("PartBridge AI - evaluation on simulated data")
    print("=" * 60)
    print(f"Stock rows normalised to the correct part : {norm_ok}/{len(stock)} ({pct(norm_ok, len(stock))})")
    print(f"Confident but wrong normalisations         : {len(wrong_confident)}")
    print(f"Requests understood (part or need)         : {part_ok}/{n} ({pct(part_ok, n)})")
    print(f"Quantity read correctly                    : {qty_ok}/{n} ({pct(qty_ok, n)})")
    print(f"'Exact' precision                          : {pct(tp_e, tp_e + fp_e)}")
    print(f"'Exact' recall                             : {pct(tp_e, tp_e + fn_e)}")
    print(f"Exact+alternative precision                : {pct(tp_s, tp_s + fp_s)}")
    print(f"Exact+alternative recall                   : {pct(tp_s, tp_s + fn_s)}")
    print(f"UNSAFE suggestions (wrong part shown as fit): {len(unsafe)}")
    print(f"Top-ranked holder is a true exact match    : {top1_ok}/{top1_n}")
    print(f"Average time to shortlist                  : {sum(times) / len(times):.1f} ms")
    # 3. Held-out messy names written after the rules were built (not used for tuning)
    from .normalise import normalise
    hold = load_csv("holdout_names.csv")
    hold_ok = sum(1 for h in hold if (normalise(h["raw_name"])["part_no"] or "") == h["true_part_no"])
    print(f"Held-out messy names normalised correctly  : {hold_ok}/{len(hold)} ({pct(hold_ok, len(hold))})")
    print("-" * 60)
    print("Note: all data is simulated and the test set is small. Real accuracy needs a pilot with real registers.")
    if unsafe:
        print("Unsafe cases:", unsafe)
    for s in stock:
        if (s["part_no"] or "") != truth[s["stock_id"]]:
            print(f"  normalisation miss: '{s['raw_name']}' -> {s['part_no']} (truth: {truth[s['stock_id']] or 'unrecognisable'})")


if __name__ == "__main__":
    main()
