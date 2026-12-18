// PartBridge AI — shared helpers: API calls, formatting, header
const API = {
  async get(path) {
    const r = await fetch(path);
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    return r.json();
  },
  async post(path, body) {
    const r = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    return r.json();
  },
  async upload(path, file) {
    const fd = new FormData();
    fd.append("file", file);
    const r = await fetch(path, { method: "POST", body: fd });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    return r.json();
  },
};

const TYPE_LABEL = { factory: "Factory", dealer: "Dealer", repair_shop: "Repair shop" };
const LABEL = {
  exact: ["Exact match", "pill-exact"],
  alternative: ["Possible alternative · verify", "pill-alt"],
  unverified: ["Unverified text match", "pill-unv"],
  rejected: ["Rejected", "pill-rej"],
};

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function el(html) {
  const t = document.createElement("template");
  t.innerHTML = html.trim();
  return t.content.firstElementChild;
}

function toast(msg, ms = 2600) {
  const t = el(`<div class="toast">${esc(msg)}</div>`);
  document.body.appendChild(t);
  setTimeout(() => t.remove(), ms);
}

function fmtDuration(sec) {
  sec = Math.max(0, Math.floor(sec));
  const h = String(Math.floor(sec / 3600)).padStart(2, "0");
  const m = String(Math.floor((sec % 3600) / 60)).padStart(2, "0");
  const s = String(sec % 60).padStart(2, "0");
  return `${h}:${m}:${s}`;
}

function fmtTime(iso) {
  if (!iso) return "";
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function rupees(v) {
  return v == null ? "—" : "₹" + Number(v).toLocaleString("en-IN");
}

function renderHeader(active) {
  const links = [
    ["index.html", "buyer", "Buyer: find a part"],
    ["supplier.html", "supplier", "Supplier: stock & alerts"],
    ["map.html", "map", "Network map"],
  ];
  const nav = links
    .map(([href, key, label]) => `<a href="${href}" class="${key === active ? "active" : ""}">${label}</a>`)
    .join("");
  document.body.prepend(
    el(`<header class="topbar">
      <a class="logo" href="index.html"><span class="logo-mark">PB</span>PartBridge AI
        <span class="tagline">Find the Part. Find the Supplier. Reduce the Downtime.</span></a>
      <nav class="nav">${nav}</nav>
      <span class="demo-badge" title="All businesses and stock are simulated for the demo">Demo data</span>
    </header>`)
  );
}

let _biz = null;
async function businesses() {
  if (!_biz) _biz = await API.get("/api/businesses");
  return _biz;
}

async function fillBusinessSelect(select, filterFn, preferred) {
  const list = (await businesses()).filter(filterFn || (() => true));
  select.innerHTML = list
    .map((b) => `<option value="${b.business_id}">${esc(b.name)} — ${TYPE_LABEL[b.type]}, ${esc(b.area)}</option>`)
    .join("");
  const saved = localStorageGet(select.id);
  const pick = list.find((b) => b.business_id === saved) ? saved : preferred;
  if (pick) select.value = pick;
  select.addEventListener("change", () => localStorageSet(select.id, select.value));
}

function localStorageGet(k) {
  try { return localStorage.getItem("pb_" + k); } catch { return null; }
}
function localStorageSet(k, v) {
  try { localStorage.setItem("pb_" + k, v); } catch { /* ignore */ }
}
