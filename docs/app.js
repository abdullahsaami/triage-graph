"use strict";

// Static demo: loads a prebuilt Relate graph snapshot and runs triage locally.
const STOPWORDS = new Set("a an and are at be by for from has have in is it of on or our the to was we with customer reports issue problem please help".split(" "));
const state = { graph: null, symptoms: [], causes: [], out: {}, incoming: {}, name: {}, superseded: {}, active: null };

function tokenize(text) {
  return new Set(String(text).toLowerCase().match(/[a-z0-9]+/g)?.filter(w => w.length > 2 && !STOPWORDS.has(w)) || []);
}

function matchEntities(text, entities) {
  const q = tokenize(text);
  return entities.map(e => {
    const nameTokens = tokenize(e.name || e.title || "");
    const descTokens = tokenize(e.description || "");
    let overlap = 0, soft = 0;
    nameTokens.forEach(t => { if (q.has(t)) overlap++; });
    descTokens.forEach(t => { if (q.has(t)) soft++; });
    return { entity: e, score: overlap * 2 + soft };
  }).filter(m => m.score > 0 || [...q].some(t => (m.entity.name || "").toLowerCase().includes(t))).sort((a, b) => b.score - a.score);
}

function buildIndex(g) {
  state.out = {}; state.incoming = {}; state.name = {};
  g.nodes.forEach(n => { state.name[n.key] = n; });
  g.edges.forEach(e => {
    (state.out[e.source] ||= []).push(e);
    (state.incoming[e.target] ||= []).push(e);
  });
  state.superseded = {};
  g.edges.filter(e => e.type === "SUPERSEDES").forEach(e => { state.superseded[e.target] = e.source; });
}

function triage(text) {
  const symptoms = state.symptoms.map(s => ({ key: s.key, name: s.name, description: s.description || "" }));
  const causes = state.causes.map(c => ({ key: c.key, name: c.name, description: c.description || "" }));
  const matchedSymptoms = matchEntities(text, symptoms);
  const matchedCauses = matchEntities(text, causes);
  const symptomKeys = matchedSymptoms.map(m => m.entity.key);
  const causeKeys = matchedCauses.map(m => m.entity.key);

  if (!symptomKeys.length && !causeKeys.length) {
    return { causes: [], recommendation: null, tickets: [], message: "No known symptom or cause matched the text. Try one of the symptoms on the left." };
  }

  const edges = state.graph.edges;
  const matchedTickets = new Set();
  edges.forEach(e => {
    if (e.type === "REPORTS" && symptomKeys.includes(e.target)) matchedTickets.add(e.source);
    if (e.type === "DIAGNOSED_AS" && causeKeys.includes(e.target)) matchedTickets.add(e.source);
  });

  const causeMap = {};
  const ticketList = [];
  matchedTickets.forEach(tk => {
    const t = state.name[tk]; if (!t) return;
    const diagnosed = edges.filter(e => e.type === "DIAGNOSED_AS" && e.source === tk);
    const resolved = edges.filter(e => e.type === "RESOLVED_BY" && e.source === tk);
    const cause = diagnosed[0] ? state.name[diagnosed[0].target] : null;
    const fix = resolved[0] ? state.name[resolved[0].target] : null;
    ticketList.push({ key: tk, title: t.title || t.name, status: t.status, severity: t.severity, cause: cause?.name || null, fix: fix?.title || null });
    if (!cause) return;
    const ck = cause.key;
    const m = causeMap[ck] ||= { key: ck, name: cause.name, count: 0, fixCounts: {}, };
    m.count++;
    if (t.status === "resolved" && fix) m.fixCounts[fix.key] = (m.fixCounts[fix.key] || 0) + 1;
  });

  const causeList = Object.values(causeMap).sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
  const total = Math.max(matchedTickets.size, 1);
  causeList.forEach(c => {
    let best = null;
    Object.keys(c.fixCounts).forEach(fk => {
      const f = state.name[fk];
      const verified = f && f.verified ? 1 : 0;
      const current = state.superseded[fk] ? 0 : 1;
      const score = verified * 100 + current * 10 + (f?.success_count || 0);
      if (!best || score > best.score) best = { key: fk, score, title: f?.title || fk, verified: !!f?.verified, success_count: f?.success_count ?? null };
    });
    c.fix = best;
    c.confidence = +(c.count / total).toFixed(2);
    const teamEdge = edges.find(e => e.type === "HANDLED_BY" && e.source === c.key);
    c.team = teamEdge ? state.name[teamEdge.target]?.name : null;
    c.superseded_by = best ? state.superseded[best.key] : null;
    const docEdge = best ? edges.find(e => e.type === "DOCUMENTED_IN" && e.source === best.key) : null;
    c.doc = docEdge ? state.name[docEdge.target] : null;
  });

  const top = causeList[0] || null;
  return { causes: causeList, recommendation: top, tickets: ticketList.sort((a, b) => a.key.localeCompare(b.key)), matchedSymptoms };
}

function esc(s) { return String(s ?? "").replace(/[&<>"]/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch])); }

function renderStats(g) {
  const s = g.stats || {};
  const totalNodes = (s.nodes ? Object.values(s.nodes).reduce((a, b) => a + b, 0) : g.nodes.length);
  const totalEdges = (s.edges ? Object.values(s.edges).reduce((a, b) => a + b, 0) : g.edges.length);
  document.getElementById("stats").textContent = `${totalNodes} nodes · ${totalEdges} connections · ${g.stats?.nodes?.Ticket ?? ""} tickets`;
}

function renderSymptoms() {
  document.getElementById("symptoms").innerHTML = state.symptoms
    .sort((a, b) => a.name.localeCompare(b.name))
    .map(s => `<li data-key="${esc(s.key)}" data-name="${esc(s.name)}"><span class="sym-name">${esc(s.name)}</span><span class="sym-key">${esc(s.key)}</span></li>`).join("");
  document.querySelectorAll("#symptoms li").forEach(li => li.addEventListener("click", () => {
    document.querySelectorAll("#symptoms li").forEach(x => x.classList.remove("active"));
    li.classList.add("active");
    document.getElementById("q").value = li.dataset.name;
    run(li.dataset.name);
  }));
}

function renderResult(result) {
  const host = document.getElementById("result");
  if (result.message) { host.innerHTML = `<p class="hint">${esc(result.message)}</p>`; renderChain(null); renderTickets([]); return; }
  const top = result.recommendation;
  if (!top) { host.innerHTML = `<p class="hint">No result.</p>`; renderChain(null); renderTickets([]); return; }
  const fix = top.fix;
  const badges = [];
  if (fix?.verified) badges.push(`<span class="badge ok">verified fix</span>`);
  if (top.superseded_by) badges.push(`<span class="badge warn">older fix superseded</span>`);
  host.innerHTML = `
    <h3>Likely cause: ${esc(top.name)}</h3>
    <div class="meta">${top.count} connected ticket${top.count === 1 ? "" : "s"} · confidence ${Math.round((top.confidence || 0) * 100)}% · ${esc(top.team || "team unknown")}</div>
    <div>${badges.join(" ")}</div>
    <div class="fix">
      <strong>Recommended fix:</strong> ${esc(fix?.title || "no verified fix")}<br>
      ${top.superseded_by ? `<span class="badge warn">superseded by ${esc(top.superseded_by)}</span><br>` : ""}
      ${top.doc ? `<strong>Runbook:</strong> ${esc(top.doc.title)} — ${esc(top.doc.section || "")}` : ""}
    </div>`;
  renderChain(top);
  renderTickets(result.tickets);
}

function renderChain(top) {
  const svg = document.getElementById("chain");
  if (!top) { svg.innerHTML = ""; return; }
  const nodes = [top.name, top.fix?.title || "no verified fix", top.doc?.title || "no runbook"].filter(Boolean);
  const labels = ["Cause", "Fix", "Runbook"];
  const xs = [150, 430, 710];
  let html = `<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0,0 L7,3 L0,6 z" fill="#5b6875"/></marker></defs>`;
  for (let i = 0; i < nodes.length - 1; i++) html += `<line x1="${xs[i] + 110}" y1="60" x2="${xs[i + 1] - 110}" y2="60" stroke="#5b6875" marker-end="url(#arrow)"/>`;
  nodes.forEach((label, i) => {
    html += `<g><rect x="${xs[i] - 110}" y="28" width="220" height="64" rx="8" fill="${i === 0 ? "#fbeede" : "#e6f1ed"}" stroke="#cdd5dd"/>
      <text x="${xs[i]}" y="46" text-anchor="middle" font-size="10" fill="#5b6875">${esc(labels[i] || "")}</text>
      <text x="${xs[i]}" y="66" text-anchor="middle" font-size="12" fill="#1d2733">${esc(truncate(label, 28))}</text></g>`;
  });
  svg.innerHTML = html;
}
function truncate(s, n) { s = String(s); return s.length > n ? s.slice(0, n - 1) + "…" : s; }

function renderTickets(tickets) {
  document.getElementById("tickets").innerHTML = tickets.length ? tickets.map(t => `
    <li><div class="ticket-title">${esc(t.title)}</div>
    <div class="ticket-meta">${esc(t.key)} · ${esc(t.status)} · ${esc(t.severity || "")} · ${esc(t.cause || "")}${t.fix ? " · " + esc(t.fix) : ""}</div></li>`).join("")
    : `<li class="hint">No connected tickets.</li>`;
}

function run(text) { renderResult(triage(text)); }

async function init() {
  const g = await fetch("graph.json").then(r => r.json());
  state.graph = g;
  buildIndex(g);
  state.symptoms = g.nodes.filter(n => n.label === "Symptom");
  state.causes = g.nodes.filter(n => n.label === "Cause");
  renderStats(g);
  renderSymptoms();
  const presets = ["login loop", "webhook retries", "expired session cookie", "duplicate notifications", "sync stall"];
  document.getElementById("presets").innerHTML = presets.map(p => `<span class="chip">${esc(p)}</span>`).join("");
  document.querySelectorAll("#presets .chip").forEach(c => c.addEventListener("click", () => { document.getElementById("q").value = c.textContent; run(c.textContent); }));
  document.getElementById("q").addEventListener("input", e => run(e.target.value || ""));
  // Start on a meaningful example.
  document.getElementById("q").value = "login loop";
  run("login loop");
}

init().catch(err => { document.getElementById("result").innerHTML = `<p class="hint">Failed to load graph.json: ${esc(err.message)}</p>`; });
