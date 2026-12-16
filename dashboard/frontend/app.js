const state = {
  runs: [],
  selectedRunId: null,
  traces: [],
  selectedTraceId: null,
  traceDetail: null,
  selectedSpanId: null,
};

const els = {
  runsList: document.getElementById("runs-list"),
  tracesList: document.getElementById("traces-list"),
  selectedRunLabel: document.getElementById("selected-run-label"),
  traceMetaRow: document.getElementById("trace-meta-row"),
  waterfallContainer: document.getElementById("waterfall-container"),
  rulerMid: document.getElementById("ruler-mid"),
  rulerEnd: document.getElementById("ruler-end"),
  inspectorContent: document.getElementById("inspector-content"),
  statRuns: document.getElementById("stat-runs"),
  statTraces: document.getElementById("stat-traces"),
  statSpans: document.getElementById("stat-spans"),
  statCost: document.getElementById("stat-cost"),
  pipelineSelect: document.getElementById("pipeline-select"),
  runDemoBtn: document.getElementById("run-demo-btn"),
  toast: document.getElementById("toast"),
};

function showToast(msg) {
  els.toast.textContent = msg;
  els.toast.classList.remove("hidden");
  setTimeout(() => els.toast.classList.add("hidden"), 3200);
}

function esc(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

async function fetchJson(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) {
    throw new Error(`HTTP ${res.status}`);
  }
  return res.json();
}

async function loadRuns(preferredRunId = null) {
  const data = await fetchJson("/api/runs");
  state.runs = data.runs || [];

  const totalRuns = state.runs.length;
  const totalTraces = state.runs.reduce((acc, r) => acc + r.trace_count, 0);
  const totalSpans = state.runs.reduce((acc, r) => acc + r.span_count, 0);
  const totalCost = state.runs.reduce((acc, r) => acc + r.total_cost_usd, 0);

  els.statRuns.textContent = totalRuns;
  els.statTraces.textContent = totalTraces;
  els.statSpans.textContent = totalSpans;
  els.statCost.textContent = `$${totalCost.toFixed(5)}`;

  renderRuns();

  const targetRun =
    preferredRunId && state.runs.some((r) => r.run_id === preferredRunId)
      ? preferredRunId
      : state.runs[0]?.run_id;

  if (targetRun) {
    await selectRun(targetRun);
  }
}

function renderRuns() {
  if (!state.runs.length) {
    els.runsList.innerHTML = `<div class="empty-state">No runs recorded yet.</div>`;
    return;
  }

  els.runsList.innerHTML = state.runs
    .map((r) => {
      const active = r.run_id === state.selectedRunId ? "active" : "";
      const errBadge =
        r.error_spans > 0
          ? `<span class="pill-status pill-err">${r.error_spans} err</span>`
          : `<span class="pill-status pill-ok">OK</span>`;
      return `
        <div class="list-item ${active}" data-run-id="${esc(r.run_id)}">
          <div class="item-top">
            <span class="item-title">${esc(r.run_id)}</span>
            ${errBadge}
          </div>
          <div class="item-sub">
            <span>${r.trace_count} traces · ${r.span_count} spans</span>
            <span>$${r.total_cost_usd.toFixed(5)}</span>
          </div>
        </div>
      `;
    })
    .join("");

  els.runsList.querySelectorAll(".list-item").forEach((el) => {
    el.addEventListener("click", () => selectRun(el.dataset.runId));
  });
}

async function selectRun(runId) {
  state.selectedRunId = runId;
  els.selectedRunLabel.textContent = runId;
  renderRuns();

  const data = await fetchJson(`/api/runs/${encodeURIComponent(runId)}/traces`);
  state.traces = data.traces || [];
  renderTraces();

  if (state.traces.length) {
    await selectTrace(state.traces[0].trace_id);
  }
}

function renderTraces() {
  if (!state.traces.length) {
    els.tracesList.innerHTML = `<div class="empty-state">No traces in this run.</div>`;
    return;
  }

  els.tracesList.innerHTML = state.traces
    .map((t) => {
      const active = t.trace_id === state.selectedTraceId ? "active" : "";
      const statusPill =
        t.status === "ERROR"
          ? `<span class="pill-status pill-err">ERROR</span>`
          : `<span class="pill-status pill-ok">OK</span>`;
      return `
        <div class="list-item ${active}" data-trace-id="${esc(t.trace_id)}">
          <div class="item-top">
            <span class="item-title">${esc(t.root_name)}</span>
            ${statusPill}
          </div>
          <div class="item-sub">
            <span>${t.span_count} spans · ${t.duration_ms.toFixed(1)} ms</span>
            <span>${t.total_tokens} tok</span>
          </div>
        </div>
      `;
    })
    .join("");

  els.tracesList.querySelectorAll(".list-item").forEach((el) => {
    el.addEventListener("click", () => selectTrace(el.dataset.traceId));
  });
}

async function selectTrace(traceId) {
  state.selectedTraceId = traceId;
  renderTraces();

  const detail = await fetchJson(`/api/traces/${encodeURIComponent(traceId)}`);
  state.traceDetail = detail;
  state.selectedSpanId = detail.spans[0]?.span_id || null;

  els.traceMetaRow.textContent =
    `trace_id=${detail.trace_id.slice(0, 12)}… | session=${detail.session_id} | ` +
    `duration=${detail.total_duration_ms.toFixed(2)} ms | tokens=${detail.total_tokens} | cost=$${detail.total_cost_usd.toFixed(6)}`;

  els.rulerMid.textContent = `${(detail.total_duration_ms / 2).toFixed(1)} ms`;
  els.rulerEnd.textContent = `${detail.total_duration_ms.toFixed(1)} ms`;

  renderWaterfall();
  renderInspector();
}

function renderWaterfall() {
  const detail = state.traceDetail;
  if (!detail || !detail.spans.length) {
    els.waterfallContainer.innerHTML = `<div class="empty-state">No spans found.</div>`;
    return;
  }

  const total = Math.max(detail.total_duration_ms, 0.1);

  els.waterfallContainer.innerHTML = detail.spans
    .map((s) => {
      const active = s.span_id === state.selectedSpanId ? "active" : "";
      const errCls = s.status_code === "ERROR" ? "is-error" : "";
      const leftPct = Math.min(98, (s.start_offset_ms / total) * 100);
      const widthPct = Math.max(1.8, Math.min(100 - leftPct, (s.duration_ms / total) * 100));
      const indentPx = s.depth * 14;

      return `
        <div class="span-row ${active} ${errCls}" data-span-id="${esc(s.span_id)}">
          <div class="span-label" style="padding-left:${indentPx}px">
            <span class="span-kind-tag kind-${esc(s.span_kind)}">${esc(s.span_kind)}</span>
            <span class="span-name" title="${esc(s.name)}">${esc(s.name)}</span>
          </div>
          <div class="span-track">
            <div class="span-bar kind-${esc(s.span_kind)}" style="left:${leftPct.toFixed(2)}%;width:${widthPct.toFixed(2)}%"></div>
          </div>
          <div class="span-dur">${s.latency_ms.toFixed(1)} ms</div>
        </div>
      `;
    })
    .join("");

  els.waterfallContainer.querySelectorAll(".span-row").forEach((el) => {
    el.addEventListener("click", () => {
      state.selectedSpanId = el.dataset.spanId;
      renderWaterfall();
      renderInspector();
    });
  });
}

function renderInspector() {
  const detail = state.traceDetail;
  const span = detail?.spans.find((s) => s.span_id === state.selectedSpanId);
  if (!span) {
    els.inspectorContent.innerHTML = `<div class="empty-state">Select a span to inspect its attributes.</div>`;
    return;
  }

  const attrs = span.attributes || {};
  const errType = attrs["agentlens.error.type"];
  const errMsg = attrs["agentlens.error.message"];

  const errorBlock =
    errType || errMsg
      ? `<div class="error-box"><strong>${esc(errType || "Error")}:</strong> ${esc(errMsg || span.status_message)}</div>`
      : "";

  const knownCommon = new Set([
    "agentlens.span.kind",
    "agentlens.run.id",
    "agentlens.session.id",
    "agentlens.latency_ms",
    "agentlens.io.input",
    "agentlens.io.output",
    "agentlens.io.input_hash",
    "agentlens.io.output_hash",
    "agentlens.error.type",
    "agentlens.error.message",
  ]);

  const kindEntries = Object.entries(attrs).filter(([k]) => !knownCommon.has(k));

  const kindRows = kindEntries.length
    ? kindEntries
        .map(
          ([k, v]) => `
          <div class="kv-key">${esc(k.replace("agentlens.", ""))}</div>
          <div class="kv-val">${esc(typeof v === "object" ? JSON.stringify(v) : v)}</div>
        `
        )
        .join("")
    : `<div class="kv-key">details</div><div class="kv-val">Container / orchestration span</div>`;

  els.inspectorContent.innerHTML = `
    ${errorBlock}

    <div class="insp-card">
      <div class="insp-card-title">OpenTelemetry Context</div>
      <div class="kv-grid">
        <div class="kv-key">span.name</div><div class="kv-val">${esc(span.name)}</div>
        <div class="kv-key">span.kind</div><div class="kv-val">${esc(span.span_kind)}</div>
        <div class="kv-key">status</div><div class="kv-val">${esc(span.status_code)}</div>
        <div class="kv-key">latency_ms</div><div class="kv-val">${span.latency_ms.toFixed(3)} ms</div>
        <div class="kv-key">trace_id</div><div class="kv-val">${esc(span.trace_id)}</div>
        <div class="kv-key">span_id</div><div class="kv-val">${esc(span.span_id)}</div>
        <div class="kv-key">parent_span_id</div><div class="kv-val">${esc(span.parent_span_id || "root")}</div>
        <div class="kv-key">run_id</div><div class="kv-val">${esc(span.run_id)}</div>
        <div class="kv-key">session_id</div><div class="kv-val">${esc(span.session_id)}</div>
      </div>
    </div>

    <div class="insp-card">
      <div class="insp-card-title">Kind-Specific Attributes (${esc(span.span_kind)})</div>
      <div class="kv-grid">${kindRows}</div>
    </div>

    <div class="insp-card">
      <div class="insp-card-title">Redacted I/O &amp; SHA-256 Hashes</div>
      <div class="kv-key">agentlens.io.input</div>
      <div class="io-box">${esc(attrs["agentlens.io.input"] || "—")}</div>
      <div class="kv-key" style="margin-top:8px;">agentlens.io.output</div>
      <div class="io-box">${esc(attrs["agentlens.io.output"] || "—")}</div>
      <div class="kv-grid" style="margin-top:8px;">
        <div class="kv-key">input_hash</div><div class="kv-val">${esc(attrs["agentlens.io.input_hash"] || "—")}</div>
        <div class="kv-key">output_hash</div><div class="kv-val">${esc(attrs["agentlens.io.output_hash"] || "—")}</div>
      </div>
    </div>
  `;
}

els.runDemoBtn.addEventListener("click", async () => {
  const pipeline = els.pipelineSelect.value;
  els.runDemoBtn.disabled = true;
  try {
    const res = await fetchJson("/api/demo/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pipeline }),
    });
    showToast(`Recorded ${pipeline} trace in ${res.run_id} (${res.status})`);
    await loadRuns(res.run_id);
  } catch (err) {
    showToast(`Failed to run pipeline: ${err.message}`);
  } finally {
    els.runDemoBtn.disabled = false;
  }
});

loadRuns().catch((err) => {
  showToast(`Failed to load traces: ${err.message}`);
});
