"""Generate the SIMULATED industrial network used by the PartBridge AI demo.

Everything this script writes is made-up demo data. Business names are
fictional. Run from the project root:

    python scripts/generate_data.py

Outputs (in data/):
  businesses.csv        12 fictional businesses in MIDC Hingna, Butibori and MIHAN
  catalogue.csv         ~45 common spare parts with their specs
  stock.csv             ~150 MESSY stock rows, as factories really write them
  stock_truth.csv       the correct part number for every stock row (for evaluation only)
  test_requests.csv     20 hand-written buyer requests with the intended part
  samples/              messy files to upload in the demo
"""
import csv
import json
import math
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
DATA = os.path.join(ROOT, "data")
SAMPLES = os.path.join(DATA, "samples")
os.makedirs(SAMPLES, exist_ok=True)

random.seed(27)

# --------------------------------------------------------------------------
# 1. Catalogue: common parts and their specs
# --------------------------------------------------------------------------
BEARINGS = {  # base: (inner, outer, width, dynamic load kN)
    "6202": (15, 35, 11, 7.8),
    "6203": (17, 40, 12, 9.9),
    "6204": (20, 47, 14, 13.5),
    "6205": (25, 52, 15, 14.8),
    "6206": (30, 62, 16, 20.3),
    "6207": (35, 72, 17, 27.0),
    "6305": (25, 62, 17, 23.4),
    "6306": (30, 72, 19, 29.6),
}
SEAL_NAMES = {"2RS": "rubber sealed both sides", "ZZ": "metal shielded both sides", None: "seal not stated"}

catalogue = []


def add(part_no, category, name, aliases, specs):
    catalogue.append({"part_no": part_no, "category": category, "name": name,
                      "aliases": "|".join(aliases), "specs": json.dumps(specs)})


for base, (i, o, w, load) in BEARINGS.items():
    for seal in (None, "2RS", "ZZ"):
        pn = base if seal is None else f"{base}-{seal}"
        add(pn, "bearing", f"Deep groove ball bearing {pn} ({SEAL_NAMES[seal]})",
            [f"bearing {base}", f"ball bearing {pn}", f"brg {pn}", f"deep groove bearing {base}"],
            {"inner_mm": i, "outer_mm": o, "width_mm": w, "dynamic_load_kN": load, "seal": seal})

for sec, length in [("A", 42), ("A", 48), ("B", 52), ("B", 60), ("B", 68), ("C", 75)]:
    add(f"{sec}-{length}", "v_belt", f"Classical V-belt {sec}-{length} (section {sec}, {length} in)",
        [f"v belt {sec}{length}", f"{sec} section belt {length} inch", "vee belt", "fan belt"],
        {"section": sec, "length_in": length})

add("PT100-3W", "temp_sensor", "PT100 RTD temperature sensor, 3-wire",
    ["pt100 rtd", "rtd sensor", "temperature sensor pt100", "resistance thermometer"],
    {"sensor_type": "PT100", "output": "RTD", "max_temp_c": 400})
add("TC-K", "temp_sensor", "K-type thermocouple, up to 1200°C",
    ["k type thermocouple", "furnace temperature probe", "high temperature sensor", "thermocouple k"],
    {"sensor_type": "K", "output": "mV", "max_temp_c": 1200})
add("TC-J", "temp_sensor", "J-type thermocouple, up to 750°C",
    ["j type thermocouple", "thermocouple j", "temperature probe"],
    {"sensor_type": "J", "output": "mV", "max_temp_c": 750})

for thread, out, rng in [("M18", "PNP", 8), ("M18", "NPN", 8), ("M12", "PNP", 4)]:
    add(f"PROX-{thread}-{out}", "prox_sensor", f"Inductive proximity sensor {thread} {out} NO, {rng} mm",
        [f"proximity sensor {thread} {out}", f"inductive sensor {thread}", "prox switch", "metal detection sensor"],
        {"thread": thread, "output": out, "range_mm": rng})

for bar in (10, 16):
    add(f"PTX-{bar}BAR-4-20MA", "pressure_sensor", f"Pressure transmitter 0–{bar} bar, 4–20 mA",
        [f"pressure transmitter {bar} bar", "pressure sensor 4-20ma", "pressure transducer"],
        {"output": "4-20mA", "max_bar": bar})

for size, coil, bar, sname in [(0.5, "24VDC", 10, "1/2"), (0.5, "230VAC", 10, "1/2"), (1.0, "24VDC", 10, "1")]:
    add(f"SV-{sname.replace('/', '_')}IN-{coil}", "solenoid_valve",
        f"Solenoid valve {sname}\" 2/2 way, coil {coil}",
        [f"solenoid valve {sname} inch {coil}", "solenoid valve", "sov", "magnetic valve"],
        {"size_in": size, "coil_v": coil, "max_bar": bar})

for pn in (16, 40):
    add(f"BV-1IN-PN{pn}", "ball_valve", f"Ball valve 1\" screwed, PN{pn}",
        [f"ball valve 1 inch pn{pn}", "ball valve screwed", "quarter turn valve"],
        {"size_in": 1.0, "connection": "screwed", "max_bar": pn})

for code, amps in [("LC1D18", 18), ("LC1D25", 25), ("LC1D32", 32)]:
    add(code, "contactor", f"Power contactor {code}, {amps} A, 3-pole, 230 V AC coil",
        [f"contactor {code}", f"{amps} amp contactor", "power contactor", "starter contactor"],
        {"current_a": amps, "poles": 3, "coil_v": "230VAC"})

# --------------------------------------------------------------------------
# 2. Businesses (fictional) with real-area coordinates
# --------------------------------------------------------------------------
HINGNA = (21.1050, 78.9750)
BUTIBORI = (20.9420, 78.9480)
MIHAN = (21.0620, 79.0380)


def offset(origin, north_km, east_km):
    lat = origin[0] + north_km / 111.0
    lon = origin[1] + east_km / (111.0 * math.cos(math.radians(origin[0])))
    return round(lat, 5), round(lon, 5)


businesses = [
    # id, name, type, area, (north_km, east_km) from area centre, origin
    ("F1", "Shree Auto Components", "factory", "MIDC Hingna", (0.0, 0.0), HINGNA),
    ("F2", "Nagpur Precision Castings", "factory", "MIDC Hingna", (0.4, 2.95), HINGNA),
    ("F3", "Orange City Packaging", "factory", "MIDC Butibori", (0.6, -0.8), BUTIBORI),
    ("F4", "Wardha Road Agro Foods", "factory", "MIHAN", (0.9, 0.4), MIHAN),
    ("F5", "Butibori Steel Fabricators", "factory", "MIDC Butibori", (-0.7, 1.1), BUTIBORI),
    ("F6", "MIHAN Aero Parts", "factory", "MIHAN", (-0.5, -1.2), MIHAN),
    ("D1", "Hingna Bearing House", "dealer", "MIDC Hingna", (-3.0, 3.9), HINGNA),
    ("D2", "Central India Industrial Supplies", "dealer", "MIHAN", (0.2, 1.5), MIHAN),
    ("D3", "Butibori Electricals & Automation", "dealer", "MIDC Butibori", (0.1, 0.3), BUTIBORI),
    ("D4", "Vidarbha Belts & Transmission", "dealer", "MIDC Hingna", (1.8, -2.6), HINGNA),
    ("R1", "Sai Motor Rewinding & Repair", "repair_shop", "MIDC Hingna", (1.95, 0.4), HINGNA),
    ("R2", "MIDC Machine Repair Works", "repair_shop", "MIDC Butibori", (-1.1, -0.4), BUTIBORI),
]

with open(os.path.join(DATA, "businesses.csv"), "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["business_id", "name", "type", "area", "lat", "lon", "contact_person"])
    people = ["Mr. Deshmukh", "Ms. Wankhede", "Mr. Bhoyar", "Ms. Thakre", "Mr. Kale", "Mr. Raut",
              "Mr. Agrawal", "Ms. Jain", "Mr. Meshram", "Mr. Khandelwal", "Mr. Shende", "Mr. Gawande"]
    for (bid, name, typ, area, (n, e), origin), person in zip(businesses, people):
        lat, lon = offset(origin, n, e)
        wr.writerow([bid, name, typ, area, lat, lon, person])

with open(os.path.join(DATA, "catalogue.csv"), "w", newline="") as f:
    wr = csv.DictWriter(f, fieldnames=["part_no", "category", "name", "aliases", "specs"])
    wr.writeheader()
    wr.writerows(catalogue)

# --------------------------------------------------------------------------
# 3. Messy stock rows
# --------------------------------------------------------------------------
BRANDS = ["SKF", "NBC", "FAG", "ZKL", "NTN", ""]


def messy_name(part_no):
    """Write a part the way a small factory might in its register."""
    r = random.random
    if "-" in part_no and part_no[:4].isdigit() or part_no.isdigit():
        base = part_no[:4]
        seal = part_no[5:] if "-" in part_no else ""
        seal_forms = {"2RS": ["2RS", "2RS1", "2RSH", "2 RS", "2rs"], "ZZ": ["ZZ", "2Z", "zz"], "": [""]}[seal]
        s = random.choice(seal_forms)
        brand = random.choice(BRANDS)
        pattern = random.choice([
            "{b}-{s}", "{b} {s}", "brg {b} {s}", "BRG.{b}.{s}", "Bearing {b}-{s} {br}",
            "{br} {b}-{s}", "ball bearing {b} {s} C3", "{b}{s}",
        ])
        out = pattern.format(b=base, s=s, br=brand).replace("..", ".").strip(" .-")
        return " ".join(out.split())
    if part_no[0] in "ABC" and part_no[1] == "-":
        sec, length = part_no.split("-")
        return random.choice([f"{sec}{length}", f"{sec}-{length}", f"V belt {sec} {length}",
                              f"{sec.lower()} {length} vbelt", f"Fenner {sec}{length}", f"V-Belt {sec}-{length} inch"])
    table = {
        "PT100-3W": ["PT100", "PT-100 RTD 3 wire", "RTD pt100 sensor", "temp sensor pt 100", "Pt100 probe 6mm"],
        "TC-K": ["K type thermocouple", "thermocouple K-type 1200C", "TC K type", "furnace temp probe K type", "K-TC 8mm"],
        "TC-J": ["J type thermocouple", "TC J type", "thermocouple j"],
        "PROX-M18-PNP": ["proximity sensor M18 PNP", "inductive prox m18 pnp NO", "M18 PNP proxy sensor", "prox switch M18 PNP"],
        "PROX-M18-NPN": ["proximity sensor M18 NPN", "m18 npn prox"],
        "PROX-M12-PNP": ["proximity M12 PNP", "M12 PNP inductive sensor"],
        "PTX-10BAR-4-20MA": ["pressure transmitter 0-10 bar 4-20mA", "press. transmitter 0-10bar 4-20 ma", "pressure sensor 10 bar 4-20mA"],
        "PTX-16BAR-4-20MA": ["pressure transmitter 0-16 bar 4-20mA", "pressure transducer 16bar 4-20ma"],
        "SV-1_2IN-24VDC": ["solenoid valve 1/2 inch 24V DC", "SV 1/2\" 24VDC", "1/2 solenoid valve 24 vdc 2/2"],
        "SV-1_2IN-230VAC": ["solenoid valve 1/2\" 230V AC", "SV half inch 230VAC", "solenoid valve 1/2 230 vac"],
        "SV-1IN-24VDC": ["solenoid valve 1 inch 24VDC", "SV 1\" 24 VDC"],
        "BV-1IN-PN16": ["ball valve 1\" screwed PN16", "1 inch ball valve PN16", "BV 1in pn16"],
        "BV-1IN-PN40": ["ball valve 1 inch PN40 screwed", "1\" ball valve PN 40 SS screwed"],
        "LC1D18": ["LC1D18", "contactor LC1D18 230V", "schneider LC1-D18"],
        "LC1D25": ["LC1D25", "contactor LC1D25 230V", "schneider LC1-D25", "LC1 D25 contactor"],
        "LC1D32": ["LC1D32", "contactor LC1-D32 230VAC", "schneider LC1 D32"],
    }
    return random.choice(table[part_no])


# Which kinds of parts each business type tends to hold
BEARING_PARTS = [c["part_no"] for c in catalogue if c["category"] == "bearing" and "-" in c["part_no"]]
BELT_PARTS = [c["part_no"] for c in catalogue if c["category"] == "v_belt"]
ELEC_PARTS = [c["part_no"] for c in catalogue if c["category"] in ("contactor", "prox_sensor", "solenoid_valve")]
INSTR_PARTS = [c["part_no"] for c in catalogue if c["category"] in ("temp_sensor", "pressure_sensor", "ball_valve")]
POOLS = {
    "F": BEARING_PARTS + BELT_PARTS + ELEC_PARTS + INSTR_PARTS,
    "D1": BEARING_PARTS, "D2": BEARING_PARTS + INSTR_PARTS + ELEC_PARTS, "D3": ELEC_PARTS + INSTR_PARTS,
    "D4": BELT_PARTS + BEARING_PARTS, "R": BEARING_PARTS + ELEC_PARTS + BELT_PARTS,
}

stock = []  # dicts with truth


def add_stock(bid, true_part, raw, qty, days_ago, price=None, condition="new"):
    stock.append({"business_id": bid, "raw_name": raw, "qty": qty, "updated_days_ago": days_ago,
                  "price_inr": price, "condition": condition, "true_part_no": true_part})


# Fixed demo scenario rows (the bearing story in the project guide)
add_stock("F2", "6205-2RS", "brg 6205 2rs", 4, 21, 420, "new (spare)")
add_stock("D1", "6205-2RS", "SKF 6205-2RS1", 10, 2, 450)
add_stock("R1", "6205-ZZ", "6205 ZZ bearing", 6, 5, 380, "new")
add_stock("D2", "6305-2RS", "6305-2RS NBC", 8, 3, 520)
add_stock("D4", "6205-2RS", "6205 2RS", 2, 1, 440)
add_stock("R2", "6205", "Bearing 6205 NBC", None, 45, None, "used, good")
add_stock("F5", "6205-ZZ", "6205-2Z FAG", 3, 12, None, "new (spare)")
# Furnace sensor story
add_stock("D3", "TC-K", "thermocouple K-type 1200C", 5, 4, 1850)
add_stock("D2", "PT100-3W", "RTD pt100 sensor", 7, 6, 950)
add_stock("F4", "TC-J", "J type thermocouple", 2, 15, None, "new (spare)")
# Contactor story
add_stock("D3", "LC1D32", "schneider LC1 D32", 3, 2, 2100)
add_stock("R1", "LC1D18", "contactor LC1D18 230V", 2, 9, 1200, "used, tested")

# Fill the rest randomly
for bid, *_ in businesses:
    pool = POOLS["F"] if bid.startswith("F") else POOLS["R"] if bid.startswith("R") else POOLS[bid]
    n = random.randint(9, 14)
    for part in random.sample(pool, min(n, len(pool))):
        qty = random.choice([1, 2, 2, 3, 4, 5, 6, 8, 10, 12, 20, None])
        if bid.startswith("D"):
            qty = qty if qty is not None else 10
        days = random.choice([0, 1, 2, 3, 5, 7, 10, 14, 21, 30, 45, 60])
        add_stock(bid, part, messy_name(part), qty, days, None, random.choice(["new", "new", "new (spare)", "used, good"]))

# A few honestly unrecognisable rows, as in real registers
for bid, raw in [("F3", "bearing big size (old m/c)"), ("R2", "sensor - misc"), ("F6", "belt for compressor"),
                 ("F1", "spare valve (yellow)")]:
    add_stock(bid, "", raw, random.choice([1, 2, 3]), random.choice([20, 40, 90]))

for idx, s in enumerate(stock, start=1):
    s["stock_id"] = idx

with open(os.path.join(DATA, "stock.csv"), "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["stock_id", "business_id", "raw_name", "qty", "price_inr", "condition", "updated_days_ago"])
    for s in stock:
        wr.writerow([s["stock_id"], s["business_id"], s["raw_name"], "" if s["qty"] is None else s["qty"],
                     "" if s["price_inr"] is None else s["price_inr"], s["condition"], s["updated_days_ago"]])

with open(os.path.join(DATA, "stock_truth.csv"), "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["stock_id", "true_part_no"])
    for s in stock:
        wr.writerow([s["stock_id"], s["true_part_no"]])

# --------------------------------------------------------------------------
# 4. Hand-written test requests (intended part written by hand)
#    intended_part blank = request names a need, not a part (see requirement_json)
# --------------------------------------------------------------------------
tests = [
    ("T01", "F1", "Need 4 bearings 6205-2RS urgently, line down", "6205-2RS", 4, ""),
    ("T02", "F1", "brg 6205 2rs qty 4", "6205-2RS", 4, ""),
    ("T03", "F3", "require 2 nos 6206 ZZ bearing", "6206-ZZ", 2, ""),
    ("T04", "F4", "need temperature sensor for furnace up to 800 C", "", 1, '{"category":"temp_sensor","max_temp_c":800}'),
    ("T05", "F6", "PT100 sensor 3 wire, 1 no", "PT100-3W", 1, ""),
    ("T06", "F5", "contactor LC1D25 230V urgent", "LC1D25", 1, ""),
    ("T07", "F2", "V belt B52 x 3", "B-52", 3, ""),
    ("T08", "F1", "proximity sensor M18 PNP 2 pcs", "PROX-M18-PNP", 2, ""),
    ("T09", "F4", "pressure transmitter 0-10 bar 4-20mA", "PTX-10BAR-4-20MA", 1, ""),
    ("T10", "F3", "solenoid valve 1/2 inch 24V DC breakdown", "SV-1_2IN-24VDC", 1, ""),
    ("T11", "F5", "1 inch ball valve PN16 qty 2", "BV-1IN-PN16", 2, ""),
    ("T12", "F6", "6305 2RS bearing 2 nos", "6305-2RS", 2, ""),
    ("T13", "F1", "need 6204-2RS x 6", "6204-2RS", 6, ""),
    ("T14", "F2", "K type thermocouple", "TC-K", 1, ""),
    ("T15", "F3", "A48 belt 2 nos", "A-48", 2, ""),
    ("T16", "F4", "schneider LC1-D18 contactor", "LC1D18", 1, ""),
    ("T17", "F5", "M12 PNP inductive sensor urgent", "PROX-M12-PNP", 1, ""),
    ("T18", "F6", "solenoid valve half inch 230VAC", "SV-1_2IN-230VAC", 1, ""),
    ("T19", "F1", "6202 ZZ bearing qty 4", "6202-ZZ", 4, ""),
    ("T20", "F2", "need 6207 2RS bearing", "6207-2RS", 1, ""),
]
with open(os.path.join(DATA, "test_requests.csv"), "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["test_id", "buyer_id", "text", "intended_part", "intended_qty", "requirement_json"])
    wr.writerows(tests)

# --------------------------------------------------------------------------
# 5. Sample messy files for the live upload demo
# --------------------------------------------------------------------------
try:
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Stores"
    ws.append(["NAGPUR PRECISION CASTINGS - STORES REGISTER"])
    ws.append([])
    ws.append(["Sr", "Item Description", "Bal. Qty", "Rate", "Remark"])
    rows = [
        (1, "brg 6206 2rs", "6 nos", 510, "rack 3"),
        (2, "BRG.6204.ZZ", "4", "", ""),
        (3, "V belt B 60", "3 pcs", 320, "compressor spare"),
        (4, "prox switch M18 PNP", "2", 780, ""),
        (5, "contactor LC1D25 230V", "", 1650, "qty to check"),
        (6, "Bearing 6305-2RS SKF", "approx 5", 560, ""),
        (7, "misc. washers", "1 box", "", ""),
    ]
    for r in rows:
        ws.append(list(r))
    wb.save(os.path.join(SAMPLES, "factory_stock_messy.xlsx"))
except ImportError:
    pass

with open(os.path.join(SAMPLES, "dealer_stock.csv"), "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["Part", "Qty", "Price"])
    wr.writerows([["SKF 6205-2RS1", 12, 450], ["6206 ZZ", 8, 495], ["B52", 10, 300],
                  ["thermocouple K-type 1200C", 3, 1850], ["LC1D32", 4, 2100]])

with open(os.path.join(SAMPLES, "register_typed_from_paper.txt"), "w") as f:
    f.write("brg 6205 2rs - 6 nos\nV belt A48  2\nPT-100 RTD 3 wire : 1 no\n"
            "solenoid valve 1/2 230 vac x 2\nold motor brush set - 4\n")

print(f"catalogue: {len(catalogue)} parts | businesses: {len(businesses)} | stock rows: {len(stock)} | tests: {len(tests)}")

# Copy sample files where the frontend can offer them as one-click demos
import shutil
FRONT_SAMPLES = os.path.join(ROOT, "frontend", "samples")
os.makedirs(FRONT_SAMPLES, exist_ok=True)
for fn in os.listdir(SAMPLES):
    shutil.copy(os.path.join(SAMPLES, fn), os.path.join(FRONT_SAMPLES, fn))
