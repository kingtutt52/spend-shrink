/* spend-shrink frontend — vanilla JS, no framework */

let currentMonth = null;

// ──────────────────────────────────────────
// Init
// ──────────────────────────────────────────

document.addEventListener("DOMContentLoaded", async () => {
  setupDragDrop();
  setupFileInput();
  await loadMonths();
});

// ──────────────────────────────────────────
// Upload
// ──────────────────────────────────────────

function setupDragDrop() {
  const area = document.getElementById("upload-area");

  area.addEventListener("dragover", (e) => {
    e.preventDefault();
    area.classList.add("drag-over");
  });
  area.addEventListener("dragleave", () => area.classList.remove("drag-over"));
  area.addEventListener("drop", (e) => {
    e.preventDefault();
    area.classList.remove("drag-over");
    const file = e.dataTransfer.files[0];
    if (file) uploadFile(file);
  });
}

function setupFileInput() {
  document.getElementById("file-input").addEventListener("change", (e) => {
    if (e.target.files[0]) uploadFile(e.target.files[0]);
  });
}

async function uploadFile(file) {
  if (!file.name.endsWith(".csv")) {
    showToast("Only CSV files are supported", "error");
    return;
  }

  showUploadProgress("Uploading...", 20);

  const formData = new FormData();
  formData.append("file", file);

  let uploadId;
  try {
    const res = await fetch("/api/upload", { method: "POST", body: formData });
    if (!res.ok) {
      const err = await res.json();
      throw new Error(err.detail || "Upload failed");
    }
    const data = await res.json();
    uploadId = data.upload_id;
    showUploadProgress(`Imported ${data.new_transactions} transactions (${data.bank_format}). Categorizing...`, 60);
  } catch (e) {
    showToast(e.message, "error");
    hideUploadProgress();
    return;
  }

  // categorize
  try {
    const res = await fetch(`/api/categorize/${uploadId}`, { method: "POST" });
    const data = await res.json();
    showUploadProgress(`Done — ${data.categorized} transactions categorized`, 100);
  } catch (e) {
    showUploadProgress("Categorization failed — data still imported", 100);
  }

  setTimeout(hideUploadProgress, 2000);

  // refresh
  await loadMonths();
  showToast("Import complete!");
}

function showUploadProgress(msg, pct) {
  const wrap = document.getElementById("upload-status");
  wrap.style.display = "block";
  document.getElementById("progress-bar").style.width = pct + "%";
  document.getElementById("upload-msg").textContent = msg;
}

function hideUploadProgress() {
  document.getElementById("upload-status").style.display = "none";
}

// ──────────────────────────────────────────
// Month list
// ──────────────────────────────────────────

async function loadMonths() {
  const res = await fetch("/api/months");
  const months = await res.json();

  const list = document.getElementById("month-list");
  if (!months.length) {
    list.innerHTML = '<div class="loading">No data yet</div>';
    return;
  }

  list.innerHTML = months.map(m =>
    `<button class="month-btn" onclick="selectMonth('${m}')">${formatMonth(m)}</button>`
  ).join("");

  // auto-select most recent
  if (!currentMonth) {
    await selectMonth(months[0]);
  }
}

async function selectMonth(month) {
  currentMonth = month;

  // update active state
  document.querySelectorAll(".month-btn").forEach(btn => {
    btn.classList.toggle("active", btn.textContent === formatMonth(month));
  });

  document.getElementById("empty-state").style.display = "none";
  document.getElementById("dashboard").style.display = "flex";

  await Promise.all([
    loadSummary(month),
    loadSubscriptions(),
    loadTransactions(month),
    loadTrend(),
  ]);

  // clear insights when switching months
  document.getElementById("insights-text").innerHTML =
    '<span style="color: var(--text-dim); font-style:italic;">Click Generate to get a plain-English breakdown of this month.</span>';
}

// ──────────────────────────────────────────
// Summary cards + pie chart
// ──────────────────────────────────────────

async function loadSummary(month) {
  const res = await fetch(`/api/summary/${month}`);
  const summary = await res.json();

  let totalSpent = 0, totalIncome = 0;
  const cats = {};

  for (const [cat, data] of Object.entries(summary)) {
    totalSpent += data.spent || 0;
    totalIncome += data.income || 0;
    if ((data.spent || 0) > 0) {
      cats[cat || "Uncategorized"] = data.spent;
    }
  }

  const net = totalIncome - totalSpent;

  document.getElementById("cards").innerHTML = `
    <div class="card">
      <div class="label">Total Spent</div>
      <div class="value red">$${fmt(totalSpent)}</div>
    </div>
    <div class="card">
      <div class="label">Total Income</div>
      <div class="value green">$${fmt(totalIncome)}</div>
    </div>
    <div class="card">
      <div class="label">Net</div>
      <div class="value ${net >= 0 ? 'green' : 'red'}">${net >= 0 ? '+' : ''}$${fmt(Math.abs(net))}</div>
    </div>
    <div class="card">
      <div class="label">Categories</div>
      <div class="value">${Object.keys(cats).length}</div>
    </div>
  `;

  // pie chart
  const sorted = Object.entries(cats).sort((a, b) => b[1] - a[1]);
  const labels = sorted.map(([k]) => k);
  const values = sorted.map(([, v]) => v);

  const colors = [
    "#6c8aff","#4ecdc4","#ffd166","#ff6b6b","#a78bfa",
    "#34d399","#fb923c","#f472b6","#38bdf8","#a3e635"
  ];

  Plotly.react("chart-pie", [{
    type: "pie",
    labels,
    values,
    hole: 0.4,
    marker: { colors: colors.slice(0, labels.length) },
    textinfo: "label+percent",
    textposition: "outside",
    automargin: true,
    hovertemplate: "<b>%{label}</b><br>$%{value:,.2f}<br>%{percent}<extra></extra>",
  }], {
    paper_bgcolor: "transparent",
    plot_bgcolor: "transparent",
    font: { color: "#8b8fa8", size: 11 },
    showlegend: false,
    margin: { t: 10, b: 10, l: 10, r: 10 },
  }, { displayModeBar: false, responsive: true });
}

// ──────────────────────────────────────────
// Trend chart (monthly spending over time)
// ──────────────────────────────────────────

async function loadTrend() {
  const monthsRes = await fetch("/api/months");
  const months = await monthsRes.json();

  if (months.length < 2) {
    document.getElementById("chart-trend").innerHTML =
      '<div style="padding:60px 20px; text-align:center; color:var(--text-dim); font-size:12px;">Import more months to see trends</div>';
    return;
  }

  const summaries = await Promise.all(
    months.slice(0, 12).reverse().map(async (m) => {
      const res = await fetch(`/api/summary/${m}`);
      const data = await res.json();
      let spent = 0;
      for (const v of Object.values(data)) spent += v.spent || 0;
      return { month: m, spent };
    })
  );

  Plotly.react("chart-trend", [{
    type: "bar",
    x: summaries.map(s => formatMonth(s.month)),
    y: summaries.map(s => s.spent),
    marker: {
      color: summaries.map((s) =>
        s.month === currentMonth ? "#6c8aff" : "#2d3147"
      ),
    },
    hovertemplate: "<b>%{x}</b><br>$%{y:,.2f}<extra></extra>",
  }], {
    paper_bgcolor: "transparent",
    plot_bgcolor: "transparent",
    font: { color: "#8b8fa8", size: 11 },
    xaxis: { gridcolor: "#2d3147", tickcolor: "transparent" },
    yaxis: { gridcolor: "#2d3147", tickprefix: "$", tickcolor: "transparent" },
    margin: { t: 10, b: 40, l: 60, r: 10 },
  }, { displayModeBar: false, responsive: true });
}

// ──────────────────────────────────────────
// Subscriptions
// ──────────────────────────────────────────

async function loadSubscriptions() {
  const res = await fetch("/api/subscriptions");
  const subs = await res.json();

  const container = document.getElementById("subs-body");

  if (!subs.length) {
    container.innerHTML = '<div style="padding:16px 20px; color:var(--text-dim); font-size:13px;">No recurring charges detected yet — import more history for better results.</div>';
    return;
  }

  const total = subs.filter(s => s.interval === "monthly").reduce((a, s) => a + s.amount, 0);

  container.innerHTML = subs.map(s => `
    <div class="sub-row">
      <div class="sub-name">${s.merchant}</div>
      <div class="sub-amount">$${s.amount.toFixed(2)}</div>
      <div class="sub-interval">${s.interval}</div>
      <div class="sub-annual">$${s.annual_cost.toFixed(0)}/yr</div>
    </div>
  `).join("") + `
    <div class="sub-row" style="background: var(--surface2);">
      <div style="font-weight:600;">Total (monthly)</div>
      <div class="sub-amount">$${total.toFixed(2)}/mo</div>
      <div></div>
      <div class="sub-annual">$${(total * 12).toFixed(0)}/yr</div>
    </div>
  `;
}

// ──────────────────────────────────────────
// Transactions table
// ──────────────────────────────────────────

async function loadTransactions(month) {
  const res = await fetch(`/api/transactions?month=${month}&limit=100`);
  const txns = await res.json();

  const container = document.getElementById("txn-body");
  if (!txns.length) {
    container.innerHTML = '<div style="padding:20px; color:var(--text-dim);">No transactions</div>';
    return;
  }

  container.innerHTML = `
    <table>
      <thead>
        <tr>
          <th>Date</th>
          <th>Description</th>
          <th>Category</th>
          <th style="text-align:right;">Amount</th>
        </tr>
      </thead>
      <tbody>
        ${txns.map(t => `
          <tr>
            <td style="color:var(--text-dim);">${t.date}</td>
            <td>${escHtml(t.description)}</td>
            <td><span class="cat-badge">${t.category || "—"}</span></td>
            <td style="text-align:right;" class="${t.amount < 0 ? 'amt-neg' : 'amt-pos'}">
              ${t.amount < 0 ? '-' : '+'}$${Math.abs(t.amount).toFixed(2)}
            </td>
          </tr>
        `).join("")}
      </tbody>
    </table>
  `;
}

// ──────────────────────────────────────────
// AI Insights (streaming)
// ──────────────────────────────────────────

async function loadInsights() {
  if (!currentMonth) return;

  const btn = document.getElementById("insights-btn");
  const container = document.getElementById("insights-text");

  btn.disabled = true;
  btn.textContent = "Generating...";
  container.innerHTML = '<span class="cursor"></span>';

  let text = "";

  const source = new EventSource(`/api/insights/${currentMonth}`);

  source.onmessage = (e) => {
    if (e.data === "[DONE]") {
      source.close();
      btn.disabled = false;
      btn.textContent = "Regenerate";
      // remove cursor
      container.innerHTML = escHtml(text).replace(/\n/g, "<br>");
      return;
    }
    // unescape \n back to newlines
    const chunk = e.data.replace(/\\n/g, "\n");
    text += chunk;
    container.innerHTML = escHtml(text).replace(/\n/g, "<br>") + '<span class="cursor"></span>';
    container.scrollIntoView({ behavior: "smooth", block: "end" });
  };

  source.onerror = () => {
    source.close();
    btn.disabled = false;
    btn.textContent = "Retry";
    showToast("Failed to generate insights — check your API key", "error");
  };
}

// ──────────────────────────────────────────
// Utils
// ──────────────────────────────────────────

function formatMonth(m) {
  const [year, month] = m.split("-");
  const names = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  return `${names[parseInt(month) - 1]} ${year}`;
}

function fmt(n) {
  return n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function escHtml(s) {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

let toastTimer;
function showToast(msg, type = "") {
  const toast = document.getElementById("toast");
  toast.textContent = msg;
  toast.className = "toast show" + (type ? " " + type : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 3500);
}
