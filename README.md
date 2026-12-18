# PartBridge AI

**Find the Part. Find the Supplier. Reduce the Downtime.**

**Live demo:** https://partbridge-ai-949m.onrender.com  (free hosting: the first visit after a quiet spell can take ~50 seconds to wake up)
Team SyntaxError · Junction 2027 (Advantage Vidarbha 2027) · Problem 2: The Missing Spare Part

When one small part stops a production line, the same part is often lying unused in a factory, dealer or repair shop a few kilometres away. PartBridge AI makes that hidden local stock visible and reachable fast:

1. **Reads messy stock records:** Excel/CSV with any column names, register lines typed from paper, or a **photo of a handwritten register** (vision AI). Names like `brg 6205 2rs`, `BRG.6204.2RSH`, `63052RSH` and `schneider LC1 D32` are cleaned to standard part numbers.
2. **Understands plain-language requests,** e.g. *"Need 4 bearings 6205-2RS urgently, line down"* or *"temperature sensor for furnace up to 800 C"* (no part number).
3. **Matches safely:** Exact / Possible alternative (engineer must verify) / Unverified / Rejected. Look-alikes with the wrong size or rating are rejected, and the reason is shown.
4. **Ranks nearby holders** with a transparent score (fit, stock, distance, freshness) and explains each choice.
5. **Urgent broadcast:** a critical request alerts the top 3 holders at once, with WhatsApp links. The first to confirm wins, and stock updates on handover.

> All businesses and stock are **simulated demo data**. The business names are fictional.

| Ranked matches with reasons | Messy Excel intake | Request to handover |
| --- | --- | --- |
| ![Results](docs/screenshots/1_results.png) | ![Upload](docs/screenshots/5_upload_preview.png) | ![Handover](docs/screenshots/4_handover.png) |

---

## Run it (5 minutes)

You need Python 3.10 or newer.

**Easiest (Windows):** download the repo (Code → Download ZIP), unzip it, and double-click **`start.bat`**. It installs everything the first time and opens http://127.0.0.1:8000 in your browser. On macOS/Linux, run `./start.sh`.

**Manual:**

```bash
cd partbridge
python -m venv .venv
# Windows:  .venv\Scripts\activate      macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --reload
```

Open **http://127.0.0.1:8000**. The database (`data/partbridge.db`) is created automatically from the CSV files.

- Regenerate the simulated data: `python scripts/generate_data.py`, then use **Reset demo data** on the Network map page (or delete `data/partbridge.db`).
- Run the accuracy test: `python -m backend.evaluate`

### Optional: reading register photos (set up once)
1. Get a free API key at **aistudio.google.com/apikey**.
2. In the project folder (next to `start.bat`), create a Notepad file named **`gemini_key.txt`** and paste the key on the first line. Save.
3. Start the app. Photo reading is on, permanently. It never asks again.

Alternatively, paste the key once in the box on Supplier → Add stock; it saves the same file.
`gemini_key.txt` is in `.gitignore`, so the key is never pushed to GitHub. On a deployed server (Render), set the `GEMINI_API_KEY` environment variable once in the dashboard instead.

---

## 2-minute demo script

1. **Supplier page** → choose *Nagpur Precision Castings* → **Add stock** → *Try messy factory Excel*. Show raw text → clean part, the unrecognised row kept as text, and "approximate" quantities. Save.
2. **Buyer page** → *Shree Auto Components* → click the example **"Bearing, line down"** → **Find the part**.
   Show: understood fields, CRITICAL timer, 5 exact holders (top 3 pre-selected), ZZ bearings as *possible alternatives* ("seal differs"), and *Rejected look-alikes* (6305-2RS: "outer diameter 62 mm ≠ 52 mm").
3. **Alert selected holders now** → WhatsApp buttons appear.
4. Open the **Supplier page** in a second tab → choose *Hingna Bearing House* → enter a price → **Confirm**.
5. Back on the Buyer tab: the offer appears and the other alerts close → **mark as handed over** → stock 10 → 6, total time shown.
6. Example **"Furnace sensor (no part no.)"**: K-type thermocouples suggested; PT100 (400 °C) and J-type (750 °C) rejected for an 800 °C need.
7. **Network map:** pilot area, stats, most-requested parts. Close with the rollout: 10 units in MIDC Hingna via AID Nagpur, then Butibori and MIHAN.

---

## Project layout

```
partbridge/
  backend/
    main.py         FastAPI app: API routes + serves the frontend
    normalise.py    messy text -> clean part number + specs (regex, attributes, TF-IDF)
    understand.py   request text -> part / need, quantity, urgency
    matcher.py      exact / alternative / unverified / rejected
    rules.py        engineering compatibility rules per category
    ranker.py       weighted score + reason line + combination plan
    broadcast.py    alerts, WhatsApp links, confirm/decline, handover
    intake.py       Excel/CSV parsing, typed lines, register photo (vision AI)
    catalogue.py    part catalogue + TF-IDF index
    db.py           SQLite
    evaluate.py     accuracy on the labelled test set
  frontend/
    index.html      Buyer: find a part, alert holders, track to handover
    supplier.html   Supplier: incoming requests, my stock, add stock
    map.html        Network map + stats (Leaflet, Chart.js bundled in vendor/)
    css/ js/ samples/ vendor/
  data/
    businesses.csv catalogue.csv stock.csv           simulated network
    stock_truth.csv test_requests.csv holdout_names.csv   for evaluation only
  scripts/generate_data.py
```

## API

| Method and path | Does |
| --- | --- |
| `POST /api/request` | `{buyer_id, text, qty?, urgency?}` → understood request + ranked, labelled matches |
| `GET /api/request/{id}` | Request status, alerts, timestamps |
| `POST /api/request/{id}/broadcast` | `{stock_ids?}` → alerts holders (default: top N full-quantity exact holders) |
| `POST /api/request/{id}/handover` | Marks handed over, reduces the holder's stock |
| `GET /api/alerts?business_id=` | Requests sent to a holder |
| `POST /api/alerts/{id}/respond` | `{action: confirm/decline, price_inr, eta_minutes, qty}` |
| `GET /api/stock?business_id=` | Stock lines (raw + clean) |
| `POST /api/stock/upload` · `/text` · `/photo` | Messy input → preview rows |
| `POST /api/stock/confirm` | Save previewed rows |
| `GET /api/businesses` · `/api/stats` | Map and dashboard |
| `POST /api/admin/reset` | Restore demo data |

Interactive API docs: http://127.0.0.1:8000/docs

## Where the AI is

| Piece | Type |
| --- | --- |
| Reading register photos | Multimodal vision model (Gemini API) |
| Matching descriptions with no part number | TF-IDF (character n-grams) + cosine similarity |
| Cleaning part numbers, reading quantity and urgency | Rules: regular expressions + alias table |
| Compatibility checks | Engineering rules per category (`rules.py`) |
| Ranking | Transparent weighted score; weights shift with urgency |

Score = 0.40·Fit + 0.20·Stock + 0.25·Distance + 0.15·Freshness (critical: 0.40 / 0.10 / 0.35 / 0.15). Holders who can supply the full quantity are always listed before partial ones.

**Safety rule:** PartBridge AI never certifies that a different part fits. Non-exact parts are labelled *Possible alternative: engineer must verify*.

## Results on simulated data (`python -m backend.evaluate`)

| Measure | Result |
| --- | --- |
| Messy stock names normalised correctly | 152/152 |
| Held-out messy names (written after the rules, not tuned on) | 25/25 |
| Requests understood (part or need) | 20/20 |
| Quantity read correctly | 20/20 |
| Exact precision / recall | 100% / 100% |
| Exact + alternative precision / recall | 100% / 100% |
| **Unsafe suggestions** (wrong part shown as fitting) | **0** |
| Top-ranked holder is a true exact match | 19/19 |
| Time to shortlist | ~3 ms |

Be honest about these numbers: the data and the rules were written by the same team, and the test set is small. Real accuracy needs a pilot with real registers.

## Deploy (free) on Render

1. Push this folder to a GitHub repo.
2. On render.com → New → **Web Service** → connect the repo (or use `render.yaml`).
3. Build command: `pip install -r requirements.txt` · Start command: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
4. Optional: add the `GEMINI_API_KEY` environment variable.

The free tier sleeps when idle and its disk resets on restart. That's fine for a demo: the database rebuilds from the CSVs.

## Limitations

- Simulated data only; the catalogue has 46 parts in 8 categories. Unknown parts fall back to "unverified, call to check".
- Stock can be stale: freshness ranking and the confirm step reduce the risk but don't remove it.
- No login, payments or delivery tracking in the prototype. "You are" selectors stand in for accounts.
- WhatsApp links open a pre-filled message without a phone number (demo). With real members, add their numbers.
