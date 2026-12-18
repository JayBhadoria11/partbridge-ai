// Buyer page: describe the part -> see matches -> alert holders -> track to handover
renderHeader("buyer");

const $ = (id) => document.getElementById(id);
let current = null; // current request view from the API
let pollTimer = null;
let tickTimer = null;

fillBusinessSelect($("buyer"), (b) => b.type === "factory", "F1");

document.querySelectorAll(".example").forEach((e) =>
  e.addEventListener("click", () => {
    $("text").value = e.dataset.t;
    $("text").focus();
  })
);
$("text").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submit();
});
$("go").addEventListener("click", submit);

async function submit() {
  const text = $("text").value.trim();
  if (!text) return toast("Describe the part you need first");
  $("go").disabled = true;
  $("go").textContent = "Searching nearby stock…";
  stopPolling();
  try {
    current = await API.post("/api/request", {
      buyer_id: $("buyer").value,
      text,
      qty: $("qty").value ? Number($("qty").value) : null,
      urgency: $("urgency").value,
    });
    renderResults();
    $("tracking").classList.add("hidden");
  } catch (err) {
    $("results").innerHTML = `<div class="notice notice-err">${esc(err.message)}</div>`;
  } finally {
    $("go").disabled = false;
    $("go").textContent = "Find the part";
  }
}

function renderResults() {
  const p = current.parsed;
  const r = current.results;
  const urg = p.urgency;
  const chips = p.chips.map((c) => `<span class="chip"><b>${esc(c.label)}</b>${esc(c.value)}</span>`).join("");
  const notes = p.notes.map((n) => `<div class="notice notice-warn">${esc(n)}</div>`).join("");
  const total = r.exact.length + r.alternative.length + r.unverified.length;

  let plan = "";
  if (r.combination_plan) {
    const parts = r.combination_plan.parts.map((x) => `${x.take} from ${esc(x.business_name)} (${x.km} km)`).join(" + ");
    plan = `<div class="notice ${r.combination_plan.enough ? "notice-info" : "notice-warn"}">
      No single holder has all ${p.qty}. ${r.combination_plan.enough ? "Combine" : "Best combination covers only " + r.combination_plan.total + ":"} ${parts}.</div>`;
  }

  const html = `
    <div style="display:flex;justify-content:space-between;align-items:center;gap:1rem">
      <h2 style="margin:0">Understood as</h2>
      <span class="pill pill-${urg}">${urg.toUpperCase()}</span>
    </div>
    <div class="chips" style="margin-top:.6rem">${chips}</div>
    ${notes}
    <div class="muted" style="font-size:.8rem;margin-top:.6rem">Searched ${total + r.rejected.length} matching records in ${r.elapsed_ms} ms ·
      method: ${esc(p.method)} · confidence ${Math.round(p.confidence * 100)}%</div>
    ${urg === "critical" ? `<div class="timer" id="timer"><div><div style="font-size:.8rem;color:#cbd5e1">Line down since request</div><div class="t" id="tval">00:00:00</div></div><div style="font-size:.85rem;color:#e5e7eb;max-width:320px">Critical: the top ${r.suggested_broadcast.length} full-quantity holders are pre-selected. Alert them all at once.</div></div>` : ""}
    ${plan}
    ${section("exact", "Exact matches", r.exact, "Same part number after cleaning messy names.")}
    ${section("alternative", "Possible alternatives — engineer must verify", r.alternative, "Different part number, but every hard size/rating rule passes.")}
    ${section("unverified", "Unverified records — call to check", r.unverified, "Stock lines we could not read as a known part, but the text looks related.")}
    ${r.rejected.length ? `<details><summary>Rejected look-alikes (${r.rejected.length}) — similar text, wrong specs</summary>${r.rejected.map((x) => card(x, false)).join("")}</details>` : ""}
    ${total === 0 ? `<div class="empty"><div class="big">🔍</div>No holder nearby has this part in stock right now. Try a part number or sizes, or widen to other clusters.</div>` : ""}
    ${total ? `<div class="sticky-bar"><span id="selcount" class="muted"></span>
      <button class="btn btn-primary" id="alertBtn">Alert selected holders now</button></div>` : ""}
  `;
  $("results").innerHTML = html;

  const pre = new Set(r.suggested_broadcast);
  document.querySelectorAll(".pick").forEach((cb) => {
    cb.checked = pre.has(Number(cb.value));
    cb.addEventListener("change", updateSel);
  });
  updateSel();
  if ($("alertBtn")) $("alertBtn").addEventListener("click", doBroadcast);
  startTick();
}

function section(kind, title, items, help) {
  if (!items.length) return "";
  return `<div class="section-title"><h3>${title}</h3><span class="count">${items.length}</span></div>
    <div class="muted" style="font-size:.82rem;margin:-.3rem 0 .5rem">${help}</div>
    ${items.map((x) => card(x, true)).join("")}`;
}

function card(x, selectable) {
  const [lt, lc] = LABEL[x.label];
  const f = x.factors || {};
  const notes = (x.fit_notes || []).map((n) => `<li>${esc(n)}</li>`).join("");
  const reasons = (x.reject_reasons || []).map((n) => `<li>${esc(n)}</li>`).join("");
  return `<div class="result ${x.label}">
    <div>${selectable ? `<input type="checkbox" class="pick" value="${x.stock_id}" aria-label="Select ${esc(x.business_name)}">` : ""}</div>
    <div>
      <div class="who">${esc(x.business_name)} <span class="pill ${lc}">${lt}</span>${x.partial ? ` <span class="pill pill-high">partial quantity</span>` : ""}</div>
      <div class="meta"><span class="pill pill-type">${TYPE_LABEL[x.business_type] || ""}</span><span>${esc(x.area)}</span>
        <span>📍 ${x.km} km</span><span>📦 ${x.qty == null ? "qty not recorded" : x.qty + " in stock"}</span>
        <span>${x.price_inr ? rupees(x.price_inr) + "/unit" : ""}</span><span>${esc(x.condition || "")}</span></div>
      <div class="asis">As written: <span class="raw">${esc(x.raw_name)}</span><span class="arrow">→</span><b>${esc(x.part_no || "not recognised")}</b></div>
      ${x.label === "rejected" ? `<ul class="notes" style="color:var(--rej)">${reasons}</ul>` : `<div class="reason">${esc(x.reason)}</div>`}
      ${notes && x.label !== "rejected" ? `<ul class="notes">${notes}</ul>` : ""}
    </div>
    <div class="score">${x.label === "rejected" ? "" : `<div class="score-num">${Math.round(x.score * 100)}</div><div class="bar"><span style="width:${Math.round(x.score * 100)}%"></span></div>
      <div class="factors" title="Each factor is 0–100; weights change with urgency">fit ${pct(f.fit)} · stock ${pct(f.stock)}<br>distance ${pct(f.distance)} · fresh ${pct(f.freshness)}</div>`}</div>
  </div>`;
}

const pct = (v) => (v == null ? "–" : Math.round(v * 100));

function updateSel() {
  const n = document.querySelectorAll(".pick:checked").length;
  if ($("selcount")) $("selcount").textContent = n ? `${n} holder${n > 1 ? "s" : ""} selected` : "Select holders to alert";
  if ($("alertBtn")) $("alertBtn").disabled = n === 0;
}

async function doBroadcast() {
  const ids = [...document.querySelectorAll(".pick:checked")].map((c) => Number(c.value));
  $("alertBtn").disabled = true;
  try {
    current = await API.post(`/api/request/${current.request_id}/broadcast`, { stock_ids: ids });
    const bar = document.querySelector("#results .sticky-bar");
    if (bar) bar.innerHTML = `<span class="muted">Alerts sent. Track the reply below.</span>`;
    renderTracking();
    $("tracking").scrollIntoView({ behavior: "smooth", block: "start" });
    startPolling();
  } catch (err) {
    toast(err.message);
    $("alertBtn").disabled = false;
  }
}

function startTick() {
  clearInterval(tickTimer);
  tickTimer = setInterval(() => {
    if (!current) return;
    const start = new Date(current.created_at).getTime();
    const end = current.completed_at ? new Date(current.completed_at).getTime() : Date.now();
    const s = (end - start) / 1000;
    if ($("tval")) $("tval").textContent = fmtDuration(s);
    if ($("tval2")) $("tval2").textContent = fmtDuration(s);
  }, 500);
}

function startPolling() {
  stopPolling();
  pollTimer = setInterval(async () => {
    try {
      const fresh = await API.get(`/api/request/${current.request_id}`);
      const keepWa = Object.fromEntries((current.alerts || []).map((a) => [a.alert_id, a.whatsapp]));
      fresh.alerts.forEach((a) => (a.whatsapp = keepWa[a.alert_id]));
      const changed = fresh.status !== current.status || JSON.stringify(fresh.alerts) !== JSON.stringify(current.alerts);
      current = fresh;
      if (changed) renderTracking();
      if (["completed"].includes(fresh.status)) stopPolling();
    } catch { /* keep polling */ }
  }, 2500);
}
function stopPolling() {
  clearInterval(pollTimer);
}

function renderTracking() {
  const c = current;
  const st = c.status;
  const order = ["open", "broadcast", "confirmed", "completed"];
  const idx = st === "no_response" ? 1 : order.indexOf(st);
  const step = (i, label, time) =>
    `<div class="step ${idx >= i ? "on" : ""}"><div class="dot">${i + 1}</div>${label}<br><small>${time ? fmtTime(time) : ""}</small></div>`;
  const conf = c.alerts.find((a) => a.status === "confirmed" || a.status === "handed_over");

  const alerts = c.alerts
    .map((a) => {
      const pillCls = { alerted: "pill-normal", confirmed: "pill-exact", declined: "pill-rej", closed: "pill-type", handed_over: "pill-exact" }[a.status];
      return `<div class="alert-row"><div><b>${esc(a.business_name)}</b><br><small>${a.status === "alerted" ? "waiting for reply…" : a.note ? esc(a.note) : ""}</small></div>
        <div style="display:flex;gap:.5rem;align-items:center"><span class="pill ${pillCls}">${a.status.replace("_", " ")}</span>
        ${a.whatsapp && a.status === "alerted" ? `<a class="btn btn-wa btn-sm" target="_blank" rel="noopener" href="${a.whatsapp}">WhatsApp</a>` : ""}</div></div>`;
    })
    .join("");

  let body = "";
  if (st === "broadcast") {
    body = `<div class="notice notice-info">Alerts sent to ${c.alerts.length} holder${c.alerts.length > 1 ? "s" : ""} at the same time. The first to confirm gets the order.
      <br><b>Demo:</b> open the <a href="supplier.html" target="_blank">Supplier page</a> in a new tab as one of these holders and press Confirm.</div>`;
  } else if (st === "no_response") {
    body = `<div class="notice notice-warn">All alerted holders declined. Go back to the list and alert the next holders.</div>`;
  } else if (st === "confirmed" && conf) {
    body = `<div class="notice notice-ok"><b>${esc(conf.business_name)} confirmed</b>: ${conf.qty_offered ?? c.qty} units at ${rupees(conf.price_inr)}/unit,
      ready in ${conf.eta_minutes ?? "?"} min. Other alerts were closed automatically.</div>
      <button class="btn btn-dark btn-block" id="handBtn">Part received — mark as handed over</button>`;
  } else if (st === "completed") {
    const ch = c.stock_change;
    const mins = ((new Date(c.completed_at) - new Date(c.created_at)) / 60000).toFixed(1);
    body = `<div class="notice notice-ok"><b>Handed over.</b> Request to part in hand: <b>${mins} min</b> on the platform.
      ${ch ? `<br>Holder's stock updated automatically: ${ch.before ?? "?"} → ${ch.after ?? "?"}.` : ""}</div>`;
  }

  $("tracking").innerHTML = `
    <h2>Request #${c.request_id} · ${esc(c.parsed.part_no || c.parsed.text)}</h2>
    <div class="steps">${step(0, "Request", c.created_at)}${step(1, "Alerts sent", c.broadcast_at)}${step(2, "Confirmed", c.confirmed_at)}${step(3, "Handed over", c.completed_at)}</div>
    <div class="timer ${st === "completed" ? "done" : ""}"><div><div style="font-size:.8rem;color:#cbd5e1">${st === "completed" ? "Total time to part in hand" : "Time since request"}</div><div class="t" id="tval2">00:00:00</div></div></div>
    ${body}
    <h3 style="margin-top:1rem">Alerts</h3>${alerts}`;
  $("tracking").classList.remove("hidden");
  if ($("handBtn"))
    $("handBtn").addEventListener("click", async () => {
      try {
        current = await API.post(`/api/request/${c.request_id}/handover`);
        renderTracking();
        stopPolling();
      } catch (err) {
        toast(err.message);
      }
    });
  startTick();
}
