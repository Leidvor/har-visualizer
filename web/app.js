// web/app.js
const $ = (id) => document.getElementById(id);

let selectedEntryId = null;
let debounceTimer = null;
let activePreset = "all";

// Pagination state (front-end)
let pageLimit = 200;
let pageOffset = 0;
let totalCount = 0;

async function api(path, opts) {
  const res = await fetch(path, opts);
  const text = await res.text();
  try {
    return JSON.parse(text);
  } catch {
    return { ok: false, error: `Invalid server response (${res.status})`, raw: text };
  }
}

function debounce(fn, ms = 250) {
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(fn, ms);
}

function fmtBytes(n) {
  if (n === null || n === undefined || n < 0) return "";
  const units = ["B","KB","MB","GB"];
  let i = 0, v = n;
  while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
  return `${v.toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
}

function clamp(n, min, max) {
  return Math.max(min, Math.min(max, n));
}

function resetPagination() {
  pageOffset = 0;
}

function computePageInfo() {
  const limit = pageLimit || 200;
  const total = totalCount || 0;
  const page = total === 0 ? 0 : Math.floor(pageOffset / limit) + 1;
  const totalPages = total === 0 ? 0 : Math.max(1, Math.ceil(total / limit));
  return { page, totalPages, total, limit, offset: pageOffset };
}

function updatePagerUI() {
  const prevBtn = $("btnPrevPage");
  const nextBtn = $("btnNextPage");
  const pageInfo = $("pageInfo");

  const { page, totalPages, total, limit, offset } = computePageInfo();

  if (pageInfo) {
    if (total === 0) pageInfo.textContent = "No results";
    else pageInfo.textContent = `Page ${page} / ${totalPages}`;
  }

  if (prevBtn) prevBtn.disabled = offset <= 0 || total === 0;
  if (nextBtn) nextBtn.disabled = total === 0 || (offset + limit) >= total;
}

function renderSummary(s) {
  if (!s) return "<div class='muted'>Load a HAR…</div>";
  const buckets = s.status_buckets || {};
  const hosts = s.top_hosts || [];
  const types = s.type_counts || {};
  return `
    <div class="kpis">
      <div class="kpi"><div class="k">Requests</div><div class="v">${s.count}</div></div>
      <div class="kpi"><div class="k">Total</div><div class="v">${s.duration_total_ms} ms</div></div>
      <div class="kpi"><div class="k">2xx</div><div class="v">${buckets["2xx"]||0}</div></div>
      <div class="kpi"><div class="k">4xx/5xx</div><div class="v">${(buckets["4xx"]||0) + (buckets["5xx"]||0)}</div></div>
    </div>
    <div class="row2">
      <div>
        <div class="sub">Top hosts</div>
        <ul>${hosts.map(h => `<li>${h.host} — ${h.count}</li>`).join("")}</ul>
      </div>
      <div>
        <div class="sub">Types</div>
        <ul>${Object.entries(types).map(([k,v]) => `<li>${k} — ${v}</li>`).join("")}</ul>
      </div>
    </div>
  `;
}

async function refreshSummary() {
  const r = await api("/api/summary");
  if (!r.ok) return;

  const info = r.filename
    ? `${r.filename} (${r.summary?.count || 0} req) • safe=${r.safe_mode}`
    : "No HAR loaded";

  $("loadedInfo").textContent = info;
  $("summary").innerHTML = renderSummary(r.summary);

  const lat = r.summary?.latency;
  $("latency").textContent = lat
    ? `Latency: avg ${lat.avg}ms • p50 ${lat.p50}ms • p95 ${lat.p95}ms • p99 ${lat.p99}ms • max ${lat.max}ms`
    : "";

  // Disable cURL button when safe mode is ON
  const btn = $("btnCurl");
  if (btn) btn.disabled = !!r.safe_mode;

  // Also clear cURL message when safe mode changes
  const msg = $("curlMsg");
  if (msg && btn?.disabled) msg.textContent = "Disable safe mode to enable cURL export.";
  if (msg && !btn?.disabled && selectedEntryId === null) msg.textContent = "Select a request to enable cURL copy.";
}

function getFilters() {
  const p = new URLSearchParams();

  const s = $("qSearch")?.value?.trim();
  const h = $("qHost")?.value?.trim();
  const m = $("qMethod")?.value?.trim();
  const t = $("qType")?.value?.trim();
  const stMin = $("qStatusMin")?.value;
  const stMax = $("qStatusMax")?.value;
  const minMs = $("qMinMs")?.value;
  const onlyErrors = $("qOnlyErrors")?.checked;

  if (s) p.set("search", s);
  if (h) p.set("host", h);
  if (m) p.set("method", m.toUpperCase());
  if (t) p.set("typ", t.toLowerCase());
  if (stMin) p.set("status_min", stMin);
  if (stMax) p.set("status_max", stMax);
  if (minMs) p.set("min_ms", minMs);
  if (onlyErrors) p.set("only_errors", "true");

  const sort = $("qSort")?.value || "started";
  const desc = $("qDesc")?.checked;
  p.set("sort", sort);
  if (desc) p.set("desc", "true");

  // Pagination
  p.set("limit", String(pageLimit));
  p.set("offset", String(pageOffset));

  return p;
}

function renderActiveFilters() {
  const wrap = $("activeFilters");
  if (!wrap) return;

  const tags = [];

  const s = $("qSearch")?.value?.trim();
  const h = $("qHost")?.value?.trim();
  const m = $("qMethod")?.value?.trim();
  const t = $("qType")?.value?.trim();
  const stMin = $("qStatusMin")?.value?.trim();
  const stMax = $("qStatusMax")?.value?.trim();
  const minMs = $("qMinMs")?.value?.trim();
  const onlyErrors = $("qOnlyErrors")?.checked;

  if (s) tags.push({ key: "qSearch", label: `search: ${s}` });
  if (h) tags.push({ key: "qHost", label: `host: ${h}` });
  if (m) tags.push({ key: "qMethod", label: `method: ${m.toUpperCase()}` });
  if (t) tags.push({ key: "qType", label: `type: ${t.toLowerCase()}` });
  if (stMin) tags.push({ key: "qStatusMin", label: `status_min: ${stMin}` });
  if (stMax) tags.push({ key: "qStatusMax", label: `status_max: ${stMax}` });
  if (minMs) tags.push({ key: "qMinMs", label: `min_ms: ${minMs}` });
  if (onlyErrors) tags.push({ key: "qOnlyErrors", label: `only_errors` });

  wrap.innerHTML = "";
  if (tags.length === 0) return;

  for (const tag of tags) {
    const el = document.createElement("span");
    el.className = "filter-tag";
    el.innerHTML = `<span>${tag.label}</span><button type="button" aria-label="Remove">×</button>`;
    el.querySelector("button").addEventListener("click", async () => {
      clearFilter(tag.key);
      await applyFilters({ resetPage: true });
    });
    wrap.appendChild(el);
  }
}

function clearFilter(key) {
  const el = $(key);
  if (!el) return;

  if (el.type === "checkbox") el.checked = false;
  else el.value = "";
}

function clearAllFilters() {
  const ids = ["qSearch","qHost","qMethod","qType","qStatusMin","qStatusMax","qMinMs"];
  ids.forEach(id => { const el = $(id); if (el) el.value = ""; });
  if ($("qOnlyErrors")) $("qOnlyErrors").checked = false;
  setActivePreset("all");
}

function setActivePreset(name) {
  activePreset = name;

  document.querySelectorAll(".pill-btn[data-preset]").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.preset === name);
  });
}

function applyPreset(name) {
  // Start from clean slate (filters only)
  clearAllFilters();

  if (name === "all") {
    // nothing
  } else if (name === "errors") {
    $("qOnlyErrors").checked = true;
  } else if (name === "5xx") {
    $("qStatusMin").value = "500";
    $("qStatusMax").value = "599";
  } else if (name === "4xx") {
    $("qStatusMin").value = "400";
    $("qStatusMax").value = "499";
  } else if (name === "slow") {
    $("qMinMs").value = "1000";
  } else if (name === "auth") {
    $("qStatusMin").value = "401";
    $("qStatusMax").value = "403";
    $("qOnlyErrors").checked = true;
  }

  setActivePreset(name);
}

async function refreshEntries() {
  const params = getFilters();
  const r = await api("/api/entries?" + params.toString());
  if (!r.ok) return;

  totalCount = Number(r.count || 0);

  // Safety: if current offset is out of range due to filter change, snap back
  if (totalCount > 0 && pageOffset >= totalCount) {
    const lastPageOffset = Math.max(0, (Math.ceil(totalCount / pageLimit) - 1) * pageLimit);
    pageOffset = lastPageOffset;
    return refreshEntries();
  }

  const tbody = $("entriesTable").querySelector("tbody");
  tbody.innerHTML = "";

  for (const row of r.rows) {
    const tr = document.createElement("tr");
    const st = row.status || 0;
    const ms = row.duration_ms || 0;

    if (st >= 500) tr.classList.add("hl-5xx");
    else if (st >= 400) tr.classList.add("hl-4xx");
    if (ms >= 1000) tr.classList.add("hl-slow");
    if (st === 401 || st === 403) tr.classList.add("hl-auth");

    tr.innerHTML = `
      <td class="mono">${(row.startedDateTime||"").split("T")[1]?.split(".")[0] || ""}</td>
      <td class="mono">${row.method||""}</td>
      <td>${row.host||""}</td>
      <td class="mono small">${row.path||""}</td>
      <td class="mono st st-${Math.floor((row.status||0)/100)}">${row.status||""}</td>
      <td class="mono">${row.type||""}</td>
      <td class="mono">${Math.round(row.duration_ms||0)}</td>
      <td class="mono">${fmtBytes(row.size)}</td>
    `;

    tr.addEventListener("click", async () => {
      selectedEntryId = row.id;
      const d = await api(`/api/entry/${row.id}`);
      if (d.ok) $("detail").textContent = JSON.stringify(d.entry, null, 2);

      // Update cURL hint
      const btn = $("btnCurl");
      const msg = $("curlMsg");
      if (btn && !btn.disabled && msg) msg.textContent = "Ready to copy cURL.";
    });

    tbody.appendChild(tr);
  }

  $("tableInfo").textContent = `${totalCount} match • showing ${r.rows.length} • offset ${pageOffset}`;
  updatePagerUI();
}

async function refreshEndpoints() {
  const params = getFilters();

  // For endpoints we usually want "global view" of results, not paginated
  params.delete("offset");

  params.set("sort", "error_rate");
  params.set("desc", "true");
  params.set("limit", "2000");

  const r = await api("/api/endpoints?" + params.toString());
  if (!r.ok) return;

  const tbody = $("endpointsTable").querySelector("tbody");
  tbody.innerHTML = "";

  for (const row of r.rows) {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td class="mono">${row.method || ""}</td>
      <td>${row.host || ""}</td>
      <td class="mono small">${row.path || ""}</td>
      <td class="mono">${row.count}</td>
      <td class="mono">${row.errors}</td>
      <td class="mono">${row.error_rate}%</td>
      <td class="mono">${row.avg_ms}</td>
      <td class="mono">${row.p95_ms}</td>
      <td class="mono">${row.max_ms}</td>
    `;

    // Click endpoint -> focus filters and refresh entries (and keep endpoints coherent)
    tr.addEventListener("click", async () => {
      $("qHost").value = row.host || "";
      $("qMethod").value = row.method || "";
      $("qSearch").value = row.path || "";

      // Preset becomes "all" because user is manual filtering now
      setActivePreset("all");

      await applyFilters({ resetPage: true });
    });

    tbody.appendChild(tr);
  }

  const info = $("endpointsInfo");
  if (info) info.textContent = `${r.count} endpoints • showing ${r.rows.length}`;
}

async function refreshAll() {
  renderActiveFilters();
  await refreshSummary();
  await refreshEndpoints();
  await refreshEntries();
}

async function applyFilters({ resetPage = false } = {}) {
  if (resetPage) resetPagination();
  renderActiveFilters();
  await refreshEndpoints();
  await refreshEntries();
}

async function loadHar() {
  const f = $("fileInput").files[0];
  if (!f) { $("loadMsg").textContent = "Pick a .har file"; return; }

  $("loadMsg").textContent = "Loading…";
  const fd = new FormData();
  fd.append("file", f);

  const safe = $("safeMode").checked;
  const r = await api(`/api/load?safe_mode=${safe ? "true" : "false"}`, { method: "POST", body: fd });

  if (!r.ok) {
    $("loadMsg").textContent = r.error ? `Load error: ${r.error}` : "Load error";
    return;
  }

  // Reset selection and UI hints
  selectedEntryId = null;
  $("detail").textContent = "Select a request…";
  $("curlMsg").textContent = "";

  // Reset pagination on new file load
  totalCount = 0;
  resetPagination();
  updatePagerUI();

  $("loadMsg").textContent = `Loaded: ${r.filename} (${r.count} requests)`;
  await refreshAll();
}

function bindAutoApply() {
  const inputs = [
    "qSearch","qHost","qMethod","qType","qStatusMin","qStatusMax","qMinMs"
  ];
  inputs.forEach(id => {
    const el = $(id);
    if (!el) return;
    el.addEventListener("input", () => debounce(() => applyFilters({ resetPage: true }), 250));
  });

  const checks = ["qOnlyErrors","qDesc"];
  checks.forEach(id => {
    const el = $(id);
    if (!el) return;
    el.addEventListener("change", () => debounce(() => applyFilters({ resetPage: true }), 10));
  });

  const selects = ["qSort"];
  selects.forEach(id => {
    const el = $(id);
    if (!el) return;
    el.addEventListener("change", () => debounce(() => applyFilters({ resetPage: true }), 10));
  });
}

function bindPager() {
  const size = $("pageSize");
  const prev = $("btnPrevPage");
  const next = $("btnNextPage");
  const goto = $("gotoPage");

  if (size) {
    size.addEventListener("change", async () => {
      const v = parseInt(size.value, 10);
      pageLimit = clamp(isNaN(v) ? 200 : v, 1, 20000);
      resetPagination();
      await refreshEntries();
    });
  }

  if (prev) {
    prev.addEventListener("click", async () => {
      pageOffset = Math.max(0, pageOffset - pageLimit);
      await refreshEntries();
    });
  }

  if (next) {
    next.addEventListener("click", async () => {
      const nextOffset = pageOffset + pageLimit;
      if (totalCount && nextOffset >= totalCount) return;
      pageOffset = nextOffset;
      await refreshEntries();
    });
  }

  if (goto) {
    goto.addEventListener("keydown", async (e) => {
      if (e.key !== "Enter") return;

      const { totalPages } = computePageInfo();
      if (!totalPages) return;

      const requested = parseInt(goto.value, 10);
      if (isNaN(requested)) return;

      const page = clamp(requested, 1, totalPages);
      pageOffset = (page - 1) * pageLimit;

      goto.value = "";
      await refreshEntries();
    });
  }

  updatePagerUI();
}

/* Events */
$("btnLoad").addEventListener("click", loadHar);
$("btnRefresh").addEventListener("click", refreshAll);

$("safeMode").addEventListener("change", async () => {
  // If a HAR is already loaded, user expects safe-mode toggle to apply.
  // We reload the HAR only when user clicks Load, so we just refresh summary UI state.
  await refreshSummary();
});

document.querySelectorAll(".pill-btn[data-preset]").forEach(btn => {
  btn.addEventListener("click", async () => {
    const name = btn.dataset.preset;
    applyPreset(name);
    await applyFilters({ resetPage: true });
  });
});

$("btnClearFilters").addEventListener("click", async () => {
  clearAllFilters();
  await applyFilters({ resetPage: true });
});

$("btnCurl")?.addEventListener("click", async () => {
  $("curlMsg").textContent = "";

  const btn = $("btnCurl");
  if (btn?.disabled) {
    $("curlMsg").textContent = "Disable safe mode to enable cURL export.";
    return;
  }

  if (selectedEntryId === null) {
    $("curlMsg").textContent = "Select a request first.";
    return;
  }

  const r = await api(`/api/curl/${selectedEntryId}`);
  if (!r.ok) {
    $("curlMsg").textContent = r.error || "Cannot generate cURL";
    return;
  }

  try {
    await navigator.clipboard.writeText(r.curl);
    $("curlMsg").textContent = "Copied!";
  } catch {
    $("detail").textContent = r.curl;
    $("curlMsg").textContent = "Clipboard blocked — cURL shown in detail.";
  }
});

/* Init */
bindAutoApply();
bindPager();
refreshSummary();
setActivePreset("all");
renderActiveFilters();