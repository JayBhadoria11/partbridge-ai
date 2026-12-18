// Supplier page: incoming alerts, my stock, add stock from messy sources
renderHeader("supplier");

const $ = (id) => document.getElementById(id);
let previewRows = [];
let previewSource = "";
let previewPhoto = null; // object URL of the register photo, shown beside the rows read from it
let lastAlertsJson = "";

(async function init() {
  await fillBusinessSelect($("me"), null, "D1");
  $("me").addEventListener("change", () => { lastAlertsJson = ""; refreshAll(); });
  refreshAll();
  setInterval(loadAlerts, 3000);
  API.get("/api/health").then(renderKeyBox);
})();

function showTab(name) {
  document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x.dataset.tab === name));
  ["alerts", "stock", "add"].forEach((k) => $("tab-" + k).classList.toggle("hidden", k !== name));
  localStorageSet("supplier_tab", name);
}
document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => showTab(t.dataset.tab)));
showTab(localStorageGet("supplier_tab") || "alerts");

function refreshAll() {
  loadAlerts();
  loadStock();
}

// ------------------------------------------------------------------ alerts
async function loadAlerts() {
  const me = $("me").value;
  if (!me) return;
  let alerts;
  try { alerts = await API.get(`/api/alerts?business_id=${me}`); } catch { return; }
  const json = JSON.stringify(alerts);
  if (json === lastAlertsJson) return;
  lastAlertsJson = json;
  const open = alerts.filter((a) => a.status === "alerted");
  $("alertCount").textContent = open.length;
  $("alertCount").classList.toggle("hot", open.length > 0);
  if (!alerts.length) {
    $("tab-alerts").innerHTML = `<div class="empty"><div class="big">📭</div>No requests yet. When a nearby factory needs a part you hold, it appears here instantly.
      <br><small>Demo: make a request on the <a href="index.html" target="_blank">Buyer page</a>, alert this business, then come back.</small></div>`;
    return;
  }
  $("tab-alerts").innerHTML = alerts.map(alertCard).join("");
  document.querySelectorAll("[data-respond]").forEach((b) =>
    b.addEventListener("click", () => respond(Number(b.dataset.id), b.dataset.respond))
  );
}

function alertCard(a) {
  const open = a.status === "alerted";
  const pill = { alerted: "pill-critical", confirmed: "pill-exact", declined: "pill-rej", closed: "pill-type", handed_over: "pill-exact" }[a.status];
  const statusText = {
    alerted: "Waiting for your reply",
    confirmed: "You confirmed",
    declined: "You declined",
    closed: "Closed — another holder confirmed first",
    handed_over: "Handed over",
  }[a.status];
  return `<div class="alert-card ${open && a.urgency === "critical" ? "urgent" : ""}">
    <div class="head"><div><span class="pill pill-${a.urgency}">${a.urgency.toUpperCase()}</span>
      <b style="margin-left:.4rem">${esc(a.buyer_name)}</b> <span class="muted">· ${esc(a.buyer_area)}</span></div>
      <span class="pill ${pill}">${statusText}</span></div>
    <div style="margin:.6rem 0">Needs <b>${a.need_qty} × ${esc(a.requested_part)}</b> — “${esc(a.text)}”</div>
    <div class="muted" style="font-size:.86rem">Matched your record <span class="mono">${esc(a.raw_name)}</span> → <b>${esc(a.part_no || "unrecognised")}</b>,
      your stock: ${a.have_qty ?? "not recorded"} · received ${fmtTime(a.created_at)}</div>
    ${open ? `<div class="row" style="margin-top:.6rem;align-items:end">
        <div><label>Qty you can give</label><input type="number" id="q${a.alert_id}" min="1" value="${Math.min(a.need_qty, a.have_qty ?? a.need_qty)}"></div>
        <div><label>Price per unit (₹)</label><input type="number" id="p${a.alert_id}" min="0" placeholder="e.g. 450"></div>
        <div><label>Ready in (minutes)</label><input type="number" id="e${a.alert_id}" min="0" value="30"></div>
        <div style="display:flex;gap:.4rem"><button class="btn btn-primary" data-respond="confirm" data-id="${a.alert_id}">Confirm</button>
          <button class="btn btn-danger" data-respond="decline" data-id="${a.alert_id}">Decline</button></div>
      </div>` : a.status === "confirmed" || a.status === "handed_over"
      ? `<div class="notice notice-ok">Offered ${a.qty_offered ?? a.need_qty} at ${rupees(a.price_inr)}/unit, ready in ${a.eta_minutes ?? "?"} min.</div>` : ""}
  </div>`;
}

async function respond(id, action) {
  const body = { action };
  if (action === "confirm") {
    body.qty = Number($("q" + id).value) || null;
    body.price_inr = $("p" + id).value ? Number($("p" + id).value) : null;
    body.eta_minutes = $("e" + id).value ? Number($("e" + id).value) : null;
  } else {
    body.note = "Not available";
  }
  try {
    await API.post(`/api/alerts/${id}/respond`, body);
    toast(action === "confirm" ? "Confirmed. The buyer can see your offer now." : "Declined.");
  } catch (err) {
    toast(err.message, 4000);
  }
  lastAlertsJson = "";
  loadAlerts();
}

// ------------------------------------------------------------------ stock
async function loadStock() {
  const rows = await API.get(`/api/stock?business_id=${$("me").value}`);
  $("stockCount").textContent = rows.length;
  if (!rows.length) {
    $("tab-stock").innerHTML = `<div class="empty">No stock shared yet. Use “Add stock”.</div>`;
    return;
  }
  $("tab-stock").innerHTML = `<table>
    <thead><tr><th>As written</th><th>Clean part</th><th>Category</th><th>Qty</th><th>Price</th><th>Updated</th><th>Source</th></tr></thead>
    <tbody>${rows.map((r) => `<tr>
      <td class="mono">${esc(r.raw_name)}</td>
      <td>${r.part_no ? `<b>${esc(r.part_no)}</b>` : `<span class="pill pill-unv">not recognised</span>`}
        ${r.part_no && r.confidence < 0.8 ? ` <span class="pill pill-alt" title="best guess">check</span>` : ""}</td>
      <td>${esc(r.category_label || "—")}</td>
      <td><input type="number" min="0" value="${r.qty ?? ""}" placeholder="?" data-qty="${r.stock_id}"></td>
      <td>${rupees(r.price_inr)}</td>
      <td>${esc(r.updated_at?.slice(0, 10))}</td>
      <td><small>${esc(r.source)}</small></td></tr>`).join("")}</tbody></table>`;
  document.querySelectorAll("[data-qty]").forEach((i) =>
    i.addEventListener("change", async () => {
      await API.post(`/api/stock/${i.dataset.qty}/qty`, { qty: i.value === "" ? null : Number(i.value) });
      toast("Quantity updated");
    })
  );
}

// ------------------------------------------------------------------ Gemini key (photo reading)
function renderKeyBox(h, note) {
  const box = $("photoStatus");
  $("photoIn").disabled = !h.photo_reading;
  if (h.photo_reading) {
    box.innerHTML = `<span class="pill pill-exact">Photo reading is on</span>
      <span class="muted">key ${esc(h.key_hint || "")}</span>
      <a href="#" id="changeKey" style="margin-left:.3rem">change key</a>
      ${note ? `<div class="notice notice-warn" style="margin-top:.4rem">${esc(note)}</div>` : ""}`;
    $("changeKey").addEventListener("click", (e) => {
      e.preventDefault();
      renderKeyBox({ photo_reading: false });
    });
    return;
  }
  box.innerHTML = `<div class="muted" style="margin-bottom:.35rem">Photo reading is not set up on this computer yet. Paste a Gemini API key once
      (<a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">free key</a>):</div>
    <div style="display:flex;gap:.4rem">
      <input type="password" id="keyIn" placeholder="Paste API key" autocomplete="off" style="padding:.4rem .55rem">
      <button class="btn btn-primary btn-sm" id="keyBtn">Save</button></div>
    <div id="keyMsg" class="muted" style="margin-top:.3rem"></div>`;
  const save = async () => {
    const key = $("keyIn").value.trim();
    if (!key) return;
    $("keyBtn").disabled = true;
    $("keyMsg").textContent = "Checking the key with Google…";
    try {
      const res = await API.post("/api/settings/gemini-key", { api_key: key });
      renderKeyBox(res, res.warning);
      toast("Photo reading is on. Upload a register photo.");
    } catch (err) {
      $("keyMsg").innerHTML = `<span style="color:var(--rej)">${esc(err.message)}</span>`;
      $("keyBtn").disabled = false;
    }
  };
  $("keyBtn").addEventListener("click", save);
  $("keyIn").addEventListener("keydown", (e) => e.key === "Enter" && save());
}

// ------------------------------------------------------------------ add stock
$("fileIn").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  if (f) await runPreview(() => API.upload("/api/stock/upload", f));
});
$("photoIn").addEventListener("change", async (e) => {
  const f = e.target.files[0];
  if (!f) return;
  if (previewPhoto) URL.revokeObjectURL(previewPhoto);
  previewPhoto = URL.createObjectURL(f);
  await runPreview(() => API.upload("/api/stock/photo", f), true);
});
$("linesBtn").addEventListener("click", () => runPreview(() => API.post("/api/stock/text", { text: $("linesIn").value })));
document.querySelectorAll("[data-sample]").forEach((s) =>
  s.addEventListener("click", async () => {
    const blob = await (await fetch(s.dataset.sample)).blob();
    const file = new File([blob], s.dataset.sample.split("/").pop());
    await runPreview(() => API.upload("/api/stock/upload", file));
  })
);

async function runPreview(fn, isPhoto = false) {
  if (!isPhoto) previewPhoto = null;
  $("preview").innerHTML = `<div class="muted">${isPhoto ? "Vision AI is reading the photo…" : "Reading…"}</div>`;
  try {
    const res = await fn();
    previewRows = res.rows.map((r) => ({ ...r, keep: r.status !== "unrecognised" || true }));
    previewSource = res.source;
    renderPreview(res.notes);
  } catch (err) {
    $("preview").innerHTML = `<div class="notice notice-err">${esc(err.message)}</div>`;
  }
}

function renderPreview(notes) {
  const counts = { recognised: 0, check: 0, unrecognised: 0 };
  previewRows.forEach((r) => counts[r.status]++);
  const pill = { recognised: "pill-exact", check: "pill-alt", unrecognised: "pill-unv" };
  $("preview").innerHTML = `
    <h3>Check before saving <span class="muted" style="font-weight:400">· ${esc(previewSource)}</span></h3>
    ${(notes || []).map((n) => `<div class="muted" style="font-size:.82rem">${esc(n)}</div>`).join("")}
    <div class="chips" style="margin:.6rem 0">
      <span class="chip"><b>Recognised</b>${counts.recognised}</span>
      <span class="chip"><b>Check</b>${counts.check}</span>
      <span class="chip"><b>Not recognised</b>${counts.unrecognised}</span></div>
    <div style="display:flex;gap:1rem;align-items:flex-start">
    ${previewPhoto ? `<figure style="margin:0;flex:0 0 190px"><img src="${previewPhoto}" alt="Register photo" style="width:190px;border-radius:8px;border:1px solid var(--line)"><figcaption class="muted" style="font-size:.75rem">Photo uploaded</figcaption></figure>` : ""}
    <div style="flex:1;min-width:0">
    <table><thead><tr><th>Save</th><th>As written</th><th></th><th>Clean part</th><th>Category</th><th>Qty</th><th>Status</th></tr></thead>
    <tbody>${previewRows.map((r, i) => `<tr>
      <td><input type="checkbox" data-keep="${i}" ${r.keep ? "checked" : ""}></td>
      <td class="mono">${esc(r.raw_name)}</td><td class="arrow">→</td>
      <td>${r.part_no ? `<b>${esc(r.part_no)}</b><br><small>${esc(r.part_name || "")}</small>` : "—"}</td>
      <td>${esc(r.category || "—")}</td>
      <td><input type="number" min="0" value="${r.qty ?? ""}" placeholder="?" data-pq="${i}">${r.qty_note ? `<br><small>${esc(r.qty_note)}</small>` : ""}</td>
      <td><span class="pill ${pill[r.status]}">${r.status === "check" ? "check: best guess" : r.status}</span></td></tr>`).join("")}</tbody></table>
    </div></div>
    <div class="muted" style="font-size:.8rem;margin-top:.5rem">Unrecognised lines are still saved as text so buyers can find them by phone. Untick anything you don't want to share.</div>
    <button class="btn btn-primary" id="saveBtn" style="margin-top:.8rem">Save to my shared stock</button>`;
  document.querySelectorAll("[data-keep]").forEach((c) => c.addEventListener("change", () => (previewRows[c.dataset.keep].keep = c.checked)));
  document.querySelectorAll("[data-pq]").forEach((c) =>
    c.addEventListener("change", () => (previewRows[c.dataset.pq].qty = c.value === "" ? null : Number(c.value)))
  );
  $("saveBtn").addEventListener("click", save);
}

async function save() {
  const rows = previewRows.filter((r) => r.keep).map((r) => ({ raw_name: r.raw_name, qty: r.qty, price_inr: r.price_inr }));
  if (!rows.length) return toast("Nothing selected");
  const res = await API.post("/api/stock/confirm", { business_id: $("me").value, rows, source: previewSource });
  toast(`Saved ${res.saved} rows. Buyers nearby can find them now.`);
  $("preview").innerHTML = "";
  loadStock();
}
