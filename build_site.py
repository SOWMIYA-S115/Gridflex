"""Turn the forecast CSV files into a website: site/index.html

Run:  python build_site.py      (after forecast_load_lstm.py)
"""
import json
import os

import pandas as pd

NAMES = ["TOTAL", "MG1", "MG2", "MG3"]

df = pd.read_csv("load_forecast_lstm.csv")
acc = pd.read_csv("load_accuracy_lstm.csv").set_index("microgrid")

data = {}
for name in NAMES:
    d = df[df.microgrid == name].sort_values("time")
    data[name] = {
        "times": d.time.tolist(),
        "p10": d.load_p10_kw.tolist(),
        "p50": d.load_p50_kw.tolist(),
        "p90": d.load_p90_kw.tolist(),
        "error": float(acc.loc[name, "model_error_kw"]),
        "error_pct": float(acc.loc[name, "error_pct_of_mean_load"]),
        "coverage": float(acc.loc[name, "p10_p90_coverage_pct"]),
    }

updated = pd.Timestamp.now(tz="Asia/Kolkata").strftime("%d %b %Y, %H:%M IST")

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GridFlex load forecast</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.js"></script>
<style>
  body { font-family: system-ui, Arial, sans-serif; margin: 0; background: #f7f9f9; color: #16282b; }
  main { max-width: 900px; margin: auto; padding: 16px; }
  h1 { margin-bottom: 4px; }
  .note { color: #5a6b6e; margin-top: 0; }
  button { padding: 8px 18px; margin: 0 6px 6px 0; border: 1px solid #0b5563; border-radius: 6px;
           background: white; color: #0b5563; cursor: pointer; }
  button.on { background: #0b5563; color: white; }
  .cards { display: flex; gap: 10px; flex-wrap: wrap; margin: 10px 0; }
  .card { flex: 1; min-width: 150px; background: white; border: 1px solid #dde5e6; border-radius: 8px; padding: 12px; }
  .card b { display: block; font-size: 22px; }
  .box { background: white; border: 1px solid #dde5e6; border-radius: 8px; padding: 12px; }
  .chart { height: 360px; }
  table { border-collapse: collapse; width: 100%; }
  th, td { border-bottom: 1px solid #dde5e6; padding: 6px; text-align: right; }
  th:first-child, td:first-child { text-align: left; }
</style>
</head>
<body>
<main>
  <h1>GridFlex day-ahead load forecast</h1>
  <p class="note">Next 24 hours: <b id="window"></b>. Last updated __UPDATED__. Simulated load data.</p>
  <div id="buttons"></div>
  <div class="cards">
    <div class="card">Peak load<b id="peak"></b></div>
    <div class="card">Peak time<b id="when"></b></div>
    <div class="card">Energy in 24 hours<b id="energy"></b></div>
    <div class="card">Average test error<b id="error"></b></div>
  </div>
  <div class="box"><div class="chart"><canvas id="chart"></canvas></div></div>
  <p class="note" id="explain"></p>
  <div class="box">
    <table>
      <thead><tr><th>Time (IST)</th><th>Low, P10 (kW)</th><th>Expected, P50 (kW)</th><th>High, P90 (kW)</th></tr></thead>
      <tbody id="rows"></tbody>
    </table>
  </div>
</main>
<script>
const DATA = __DATA__;
let chart;
const labels = {TOTAL: "Whole system", MG1: "MG1", MG2: "MG2", MG3: "MG3"};

function set(id, text) { document.getElementById(id).textContent = text; }

let current = "TOTAL";

function label(t) {                               // "2026-12-14 17:00" -> "Mon 17:00"
  const day = new Date(t.slice(0, 10) + "T00:00:00Z")
    .toLocaleDateString("en-GB", { weekday: "short", timeZone: "UTC" });
  return day + " " + t.slice(11);
}

function next24(all) {
  // Current time in India, whatever the viewer's own time zone is
  const now = new Date(Date.now() + 5.5 * 3600 * 1000).toISOString().slice(0, 13).replace("T", " ");
  const start = all.times.findIndex(t => t.slice(0, 13) >= now);
  if (start < 0) return null;
  const cut = a => a.slice(start, start + 25);    // this hour to the same hour tomorrow
  return { ...all, hours: cut(all.times).map(label), p10: cut(all.p10), p50: cut(all.p50), p90: cut(all.p90) };
}

function show(name) {
  current = name;
  const d = next24(DATA[name]);
  if (!d) { set("window", "forecast is out of date"); return; }
  set("window", d.hours[0] + " to " + d.hours[d.hours.length - 1]);
  const peak = Math.max(...d.p50);
  set("peak", peak.toFixed(1) + " kW");
  set("when", d.hours[d.p50.indexOf(peak)]);
  set("energy", d.p50.slice(0, 24).reduce((a, b) => a + b, 0).toFixed(0) + " kWh");
  set("error", d.error.toFixed(2) + " kW (" + d.error_pct + "%)");
  set("explain", "In testing, the real value fell between P10 and P90 " + d.coverage + "% of the time.");
  document.getElementById("rows").innerHTML = d.hours.map((h, i) =>
    `<tr><td>${h}</td><td>${d.p10[i].toFixed(1)}</td><td>${d.p50[i].toFixed(1)}</td><td>${d.p90[i].toFixed(1)}</td></tr>`).join("");
  document.querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.name === name));

  if (typeof Chart === "undefined") return;      // the table still works without the chart library
  if (chart) chart.destroy();
  chart = new Chart(document.getElementById("chart"), {
    type: "line",
    data: { labels: d.hours, datasets: [
      { label: "P10", data: d.p10, borderWidth: 0, pointRadius: 0 },
      { label: "P90", data: d.p90, borderWidth: 0, pointRadius: 0, fill: "-1", backgroundColor: "rgba(11,85,99,0.18)" },
      { label: "Expected (P50)", data: d.p50, borderColor: "#0b5563", backgroundColor: "#0b5563", pointRadius: 2 }
    ]},
    options: { maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
               scales: { y: { beginAtZero: true, title: { display: true, text: "kW" } } } }
  });
}

for (const name of Object.keys(DATA)) {
  const b = document.createElement("button");
  b.textContent = labels[name];
  b.dataset.name = name;
  b.onclick = () => show(name);
  document.getElementById("buttons").appendChild(b);
}
show("TOTAL");

// Move the window forward when the hour changes
let hourNow = new Date().getHours();
setInterval(() => {
  if (new Date().getHours() !== hourNow) location.reload();
}, 60000);
</script>
</body>
</html>
"""

html = (PAGE.replace("__UPDATED__", updated)
            .replace("__DATA__", json.dumps(data)))
os.makedirs("site", exist_ok=True)
with open("site/index.html", "w", encoding="utf-8") as f:
    f.write(html)
print("Saved site/index.html")
