// Network map: holders on a Leaflet map + simple stats
renderHeader("map");

const COLORS = { factory: "#2563eb", dealer: "#f77f00", repair_shop: "#16a34a" };

(async function init() {
  const biz = await businesses();
  if (window.L) {
    const map = L.map("map").setView([21.03, 78.99], 11);
    const tiles = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);
    let offline = false;
    tiles.on("tileerror", () => {
      if (offline) return;
      offline = true; // no internet: draw the industrial areas so the map still reads clearly
      map.removeLayer(tiles);
      document.getElementById("map").classList.add("offline-map");
      ["MIDC Hingna", "MIDC Butibori", "MIHAN"].forEach((area) => {
        const inArea = biz.filter((b) => b.area === area);
        const lat = inArea.reduce((s, b) => s + b.lat, 0) / inArea.length;
        const lon = inArea.reduce((s, b) => s + b.lon, 0) / inArea.length;
        L.circle([lat, lon], { radius: 4200, color: "#f77f00", weight: 1, fillColor: "#f77f00", fillOpacity: 0.06, dashArray: "4 4" }).addTo(map).bringToBack();
      });
      L.marker([21.1458, 79.0882], { icon: L.divIcon({ className: "", html: '<div style="font-weight:700;color:#64748b;font-size:13px;white-space:nowrap">● Nagpur city</div>' }) }).addTo(map);
    });
    const pts = [];
    biz.forEach((b) => {
      pts.push([b.lat, b.lon]);
      L.circleMarker([b.lat, b.lon], {
        radius: 7 + Math.sqrt(b.stock_rows) * 1.6,
        color: "#fff", weight: 2, fillColor: COLORS[b.type], fillOpacity: 0.9,
      })
        .addTo(map)
        .bindPopup(`<b>${esc(b.name)}</b><br>${TYPE_LABEL[b.type]} · ${esc(b.area)}<br>${b.stock_rows} stock lines shared<br><small>${esc(b.contact_person)}</small>`);
    });
    ["MIDC Hingna", "MIDC Butibori", "MIHAN"].forEach((area) => {
      const inArea = biz.filter((b) => b.area === area);
      const lat = inArea.reduce((s, b) => s + b.lat, 0) / inArea.length;
      const lon = inArea.reduce((s, b) => s + b.lon, 0) / inArea.length;
      L.marker([lat + 0.022, lon], {
        icon: L.divIcon({ className: "", html: `<div style="font-weight:700;color:#0f1b33;background:rgba(255,255,255,.85);padding:2px 6px;border-radius:5px;white-space:nowrap;font-size:12px">${area}</div>` }),
      }).addTo(map);
    });
    map.fitBounds(pts, { padding: [40, 40] });
  } else {
    document.getElementById("map").innerHTML = `<div class="empty">Map library could not load. The rest of the app still works.</div>`;
  }

  const s = await API.get("/api/stats");
  const stat = (v, k) => `<div class="stat"><div class="v">${v}</div><div class="k">${k}</div></div>`;
  document.getElementById("stats").innerHTML =
    stat(biz.length, "businesses in pilot") +
    stat(s.stock_rows, "stock lines shared") +
    stat(Math.round((100 * s.recognised_rows) / Math.max(1, s.stock_rows)) + "%", "messy lines recognised") +
    stat(s.requests_total, "part requests") +
    stat(s.avg_minutes_to_confirm ?? "—", "avg minutes to confirm") +
    stat((s.requests_by_status.find((x) => x[0] === "completed") || [0, 0])[1], "parts handed over");

  if (window.Chart) {
    Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
    new Chart(document.getElementById("catChart"), {
      type: "bar",
      data: {
        labels: s.stock_by_category.map((x) => x[0]),
        datasets: [{ data: s.stock_by_category.map((x) => x[1]), backgroundColor: "#f77f00", borderRadius: 4 }],
      },
      options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { grid: { color: "#eef2f7" } }, y: { grid: { display: false } } } },
    });
    if (s.top_requested.length) {
      new Chart(document.getElementById("reqChart"), {
        type: "bar",
        data: {
          labels: s.top_requested.map((x) => x[0]),
          datasets: [{ data: s.top_requested.map((x) => x[1]), backgroundColor: "#0f1b33", borderRadius: 4 }],
        },
        options: { indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { ticks: { precision: 0 }, grid: { color: "#eef2f7" } }, y: { grid: { display: false } } } },
      });
    } else {
      document.getElementById("reqChart").remove();
      document.getElementById("reqEmpty").textContent = "No requests yet. Make one on the Buyer page.";
    }
  }
})();

document.getElementById("reset").addEventListener("click", async () => {
  if (!confirm("Reset all demo data? Requests and uploaded stock will be cleared.")) return;
  await API.post("/api/admin/reset");
  toast("Demo data reset");
  setTimeout(() => location.reload(), 600);
});
