/* triage-graph explorer UI.
 *
 * Data access goes through `window.triageAdapter` when present (the static
 * demo supplies one); otherwise the live /api endpoints are used. The pure
 * client-side query functions at the top mirror triage_graph.query so the
 * GitHub Pages demo can answer the same questions from a JSON snapshot.
 */
(function () {
  "use strict";

  // ------------------------------------------------------------------ constants
  var STOPWORDS = new Set(
    "a an and are at be by for from has have in is it of on or our the to was we " +
    "with customer reports issue problem please help".split(" ")
  );
  var LAYERS = ["Ticket", "Symptom", "Cause", "Fix", "Doc", "Team"];
  var SHOWN_EDGES = new Set([
    "REPORTS", "DIAGNOSED_AS", "RESOLVED_BY", "INDICATES",
    "FIXES", "DOCUMENTED_IN", "HANDLED_BY", "SUPERSEDES",
  ]);
  var NODE_W = 176, NODE_H = 34, ROW_H = 42, COL_W = 226, TOP = 54;
  var indexCache = new WeakMap();

  // ------------------------------------------------------------------ pure query logic
  function tokenize(text) {
    var words = String(text == null ? "" : text).toLowerCase().match(/[a-z0-9]+/g) || [];
    var result = new Set();
    words.forEach(function (word) {
      if (word.length > 2 && !STOPWORDS.has(word)) result.add(word);
    });
    return result;
  }

  function overlap(a, b) {
    var result = new Set();
    a.forEach(function (value) { if (b.has(value)) result.add(value); });
    return result;
  }

  function nameOf(node) { return node.name || node.title || node.key; }

  function matchEntities(nodes, text) {
    var query = tokenize(text);
    var matches = [];
    nodes.forEach(function (node) {
      var strong = overlap(query, tokenize(node.name || "")).size;
      var soft = overlap(query, tokenize(node.description || "")).size;
      if (strong || soft >= 2) {
        matches.push({node: node, score: strong * 2 + soft});
      }
    });
    matches.sort(function (a, b) { return b.score - a.score || nameOf(a.node).localeCompare(nameOf(b.node)); });
    return matches;
  }

  function ensureIndex(data) {
    if (!data) return null;
    var cached = indexCache.get(data);
    if (cached) return cached;
    var index = {nodes: new Map(), out: {}, inc: {}, edges: data.edges || []};
    (data.nodes || []).forEach(function (node) { index.nodes.set(node.key, node); });
    index.edges.forEach(function (edge) {
      (index.out[edge.source] = index.out[edge.source] || []).push(edge);
      (index.inc[edge.target] = index.inc[edge.target] || []).push(edge);
    });
    indexCache.set(data, index);
    return index;
  }

  function supersededMap(data) {
    var map = new Map();
    (data.edges || []).forEach(function (edge) {
      if (edge.type === "SUPERSEDES") map.set(edge.target, edge.source);
    });
    return map;
  }

  function relatedEdges(key, index) {
    return (index.out[key] || []).concat(index.inc[key] || []);
  }

  function localTriage(text, data) {
    var index = ensureIndex(data);
    var allSymptoms = (data.nodes || []).filter(function (n) { return n.label === "Symptom"; });
    var allCauses = (data.nodes || []).filter(function (n) { return n.label === "Cause"; });
    var matchedSymptoms = matchEntities(allSymptoms, text);
    var matchedCauses = matchEntities(allCauses, text);
    var symptomKeys = matchedSymptoms.map(function (m) { return m.node.key; });
    var causeKeys = matchedCauses.map(function (m) { return m.node.key; });
    var result = {
      query: text,
      matched_symptoms: matchedSymptoms.map(function (m) { return {key: m.node.key, name: nameOf(m.node)}; }),
      matched_causes: matchedCauses.map(function (m) { return {key: m.node.key, name: nameOf(m.node)}; }),
      causes: [], tickets: [], recommendation: null,
    };
    if (!symptomKeys.length && !causeKeys.length) {
      result.message = "No known symptom or cause matched the text. Try one of: " +
        allSymptoms.map(nameOf).join(", ");
      result.counts = {tickets: 0, causes: 0, symptoms: 0};
      return result;
    }
    var seeds = new Set(symptomKeys.length ? symptomKeys : causeKeys);
    var seedType = symptomKeys.length ? "REPORTS" : "DIAGNOSED_AS";
    var ticketKeys = new Set();
    index.edges.forEach(function (edge) {
      if (edge.type === seedType && seeds.has(edge.target)) {
        var node = index.nodes.get(edge.source);
        if (node && node.label === "Ticket") ticketKeys.add(edge.source);
      }
    });

    var rows = [];
    Array.from(ticketKeys).sort().forEach(function (key) {
      var ticket = index.nodes.get(key);
      var outgoing = index.out[key] || [];
      var causes = outgoing.filter(function (e) { return e.type === "DIAGNOSED_AS"; })
        .map(function (e) { return index.nodes.get(e.target); }).filter(Boolean);
      var fixes = outgoing.filter(function (e) { return e.type === "RESOLVED_BY"; })
        .map(function (e) { return index.nodes.get(e.target); }).filter(Boolean);
      var report = outgoing.find(function (e) { return e.type === "REPORTS"; });
      var symptomName = report && index.nodes.has(report.target) ? nameOf(index.nodes.get(report.target)) : null;
      var causeList = causes.length ? causes : [null];
      var fixList = fixes.length ? fixes : [null];
      causeList.forEach(function (cause) {
        fixList.forEach(function (fix) {
          var team = null;
          if (cause) {
            var handled = (index.out[cause.key] || []).find(function (e) { return e.type === "HANDLED_BY"; });
            if (handled) {
              var teamNode = index.nodes.get(handled.target);
              team = teamNode ? nameOf(teamNode) : handled.target;
            }
          }
          rows.push({
            key: key, title: ticket.title || ticket.name || key, status: ticket.status || null,
            severity: ticket.severity || null, symptom: symptomName,
            cause_key: cause ? cause.key : null, cause: cause ? nameOf(cause) : null,
            fix_key: fix ? fix.key : null, fix: fix ? nameOf(fix) : null,
            verified: fix ? !!fix.verified : false,
            success_count: fix ? Number(fix.success_count || 0) : 0,
            team: team,
          });
        });
      });
    });

    var seen = new Set();
    var causesById = new Map();
    var ticketRows = [];
    rows.forEach(function (row) {
      ticketRows.push({
        key: row.key, title: row.title, status: row.status, severity: row.severity,
        symptom: row.symptom, cause: row.cause, fix: row.fix,
      });
      if (seen.has(row.key)) return;
      seen.add(row.key);
      if (!row.cause_key) return;
      var item = causesById.get(row.cause_key) || {
        key: row.cause_key, name: row.cause, tickets: 0, severities: {},
        fixes: new Map(), team: row.team, symptoms: new Set(),
      };
      item.tickets += 1;
      var severity = row.severity || "unknown";
      item.severities[severity] = (item.severities[severity] || 0) + 1;
      if (row.symptom) item.symptoms.add(row.symptom);
      if (row.fix_key && row.status === "resolved") {
        item.fixes.set(row.fix_key, (item.fixes.get(row.fix_key) || 0) + 1);
      }
      causesById.set(row.cause_key, item);
    });

    var outdated = supersededMap(data);
    var ranked = Array.from(causesById.values()).map(function (item) {
      var bestFix = null, bestRank = null;
      item.fixes.forEach(function (count, fixKey) {
        var fixNode = index.nodes.get(fixKey) || {};
        var rank = [fixNode.verified ? 1 : 0, outdated.has(fixKey) ? 0 : Number(fixNode.success_count || 0)];
        if (!bestRank || rank[0] > bestRank[0] || (rank[0] === bestRank[0] && rank[1] > bestRank[1])) {
          bestFix = fixKey; bestRank = rank;
        }
      });
      var fixNode = bestFix ? index.nodes.get(bestFix) : null;
      var recFix = bestFix ? {
        key: bestFix, title: fixNode ? nameOf(fixNode) : bestFix,
        verified: !!(fixNode && fixNode.verified), effective: fixNode ? fixNode.effective || null : null,
        success_count: fixNode && fixNode.success_count != null ? fixNode.success_count : null,
        superseded_by: outdated.get(bestFix) || null,
      } : null;
      return {
        key: item.key, name: item.name, ticket_count: item.tickets,
        confidence: Math.round(item.tickets / Math.max(seen.size, 1) * 100) / 100,
        severities: item.severities, symptoms: Array.from(item.symptoms).sort(),
        team: item.team, recommended_fix: recFix,
        alternative_fixes: Array.from(item.fixes.keys()).filter(function (key) { return key !== bestFix; }),
      };
    }).sort(function (a, b) { return b.ticket_count - a.ticket_count || a.name.localeCompare(b.name); });

    if (ranked.length) {
      var fix = ranked[0].recommended_fix;
      var doc = null;
      if (fix && fix.key) {
        var docEdge = (index.out[fix.key] || []).find(function (e) { return e.type === "DOCUMENTED_IN"; });
        if (docEdge) {
          var docNode = index.nodes.get(docEdge.target);
          if (docNode) doc = {fix: fix.key, key: docNode.key, title: nameOf(docNode), section: docNode.section || null};
        }
      }
      result.recommendation = {
        cause: ranked[0].name, team: ranked[0].team, confidence: ranked[0].confidence,
        fix: fix, doc: doc,
      };
    }
    result.causes = ranked.slice(0, 8);
    result.tickets = ticketRows.slice(0, 30);
    result.counts = {tickets: seen.size, causes: ranked.length, symptoms: symptomKeys.length};
    return result;
  }

  function localSimilar(key, data) {
    var index = ensureIndex(data);
    var rel = new Set(["REPORTS", "DIAGNOSED_AS", "ABOUT", "IN_COMPONENT"]);
    var shared = new Set();
    (index.out[key] || []).forEach(function (edge) {
      if (rel.has(edge.type)) shared.add(edge.target);
    });
    var results = [];
    (data.nodes || []).forEach(function (node) {
      if (node.label !== "Ticket" || node.key === key) return;
      var distinct = new Set();
      (index.out[node.key] || []).forEach(function (edge) {
        if (rel.has(edge.type) && shared.has(edge.target)) distinct.add(edge.target);
      });
      if (distinct.size) {
        results.push({
          key: node.key, title: node.title || nameOf(node), status: node.status || null,
          severity: node.severity || null, shared: distinct.size,
        });
      }
    });
    results.sort(function (a, b) { return b.shared - a.shared || a.key.localeCompare(b.key); });
    return {ticket: key, similar: results.slice(0, 20), counts: {similar: Math.min(results.length, 20)}};
  }

  function localGaps(data) {
    var index = ensureIndex(data);
    var unresolved = (data.nodes || []).filter(function (n) {
      return n.label === "Ticket" && n.status === "investigating";
    }).map(function (n) {
      return {key: n.key, title: n.title || nameOf(n), severity: n.severity || null, created: n.created || null};
    }).sort(function (a, b) { return a.key.localeCompare(b.key); });

    var verifiedCauses = new Set();
    index.edges.forEach(function (edge) {
      if (edge.type === "FIXES") {
        var fix = index.nodes.get(edge.source);
        if (fix && fix.verified) verifiedCauses.add(edge.target);
      }
    });
    var covered = new Set();
    index.edges.forEach(function (edge) {
      if (edge.type === "INDICATES" && verifiedCauses.has(edge.target)) covered.add(edge.source);
    });
    var uncovered = (data.nodes || []).filter(function (n) {
      return n.label === "Symptom" && !covered.has(n.key);
    }).map(function (n) { return {key: n.key, name: nameOf(n)}; })
      .sort(function (a, b) { return a.name.localeCompare(b.name); });

    var outdated = index.edges.filter(function (e) { return e.type === "SUPERSEDES"; })
      .map(function (e) {
        var newer = index.nodes.get(e.source);
        return {old: e.target, new: e.source, title: newer ? nameOf(newer) : e.source, effective: e.effective || null};
      }).sort(function (a, b) { return a.old.localeCompare(b.old); });

    return {
      unresolved_tickets: unresolved, symptoms_without_verified_fix: uncovered,
      superseded_fixes: outdated,
      counts: {
        unresolved_tickets: unresolved.length, uncovered_symptoms: uncovered.length,
        superseded_fixes: outdated.length,
      },
    };
  }

  function localTicket(key, data) {
    var index = ensureIndex(data);
    var node = index.nodes.get(key);
    if (!node) throw new Error("ticket " + key + " not found");
    var connections = relatedEdges(key, index).map(function (edge) {
      var outgoing = edge.source === key;
      var otherKey = outgoing ? edge.target : edge.source;
      var other = index.nodes.get(otherKey);
      return {
        relationship: edge.type, label: other ? other.label : null,
        name: other ? nameOf(other) : otherKey, key: otherKey,
      };
    }).sort(function (a, b) {
      return String(a.relationship).localeCompare(String(b.relationship)) ||
        String(a.name).localeCompare(String(b.name));
    });
    return {
      key: node.key, title: node.title || nameOf(node), body: node.description || null,
      status: node.status || null, severity: node.severity || null, created: node.created || null,
      tier: node.tier || null, channel: node.channel || null, connections: connections,
    };
  }

  // ------------------------------------------------------------------ adapters
  function fetchAdapter() {
    function get(path) {
      return fetch(path, {headers: {"Accept": "application/json"}}).then(function (response) {
        return response.json().catch(function () {
          throw new Error("Invalid JSON returned by " + path);
        }).then(function (data) {
          if (!response.ok) throw new Error(data.error || ("HTTP " + response.status + " from " + path));
          return data;
        });
      });
    }
    return {
      isStatic: false,
      stats: function () { return get("/api/stats"); },
      loadGraph: function () { return get("/api/graph"); },
      triage: function (q) { return get("/api/triage?q=" + encodeURIComponent(q)); },
      similar: function (key) { return get("/api/similar?ticket=" + encodeURIComponent(key)); },
      fix: function (term) { return get("/api/fix?term=" + encodeURIComponent(term)); },
      gaps: function () { return get("/api/gaps"); },
      ticket: function (key) { return get("/api/ticket?key=" + encodeURIComponent(key)); },
    };
  }

  var api = window.triageAdapter || fetchAdapter();
  var snapshot = null;

  // ------------------------------------------------------------------ state & DOM helpers
  var state = {
    graph: null, index: null, mode: "triage", query: "", triage: null,
    selection: null, gapDetail: null, similar: null, similarFor: null,
    gaps: null, path: null, busy: false, error: null,
    view: {x: 0, y: 0, w: 1200, h: 800}, bounds: {w: 1200, h: 800},
    request: 0, ticketRequest: 0, edgeTypes: null,
  };

  function $(id) { return document.getElementById(id); }
  function make(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = String(text);
    return node;
  }
  function appendText(parent, tag, className, text) {
    var node = make(tag, className, text);
    parent.appendChild(node);
    return node;
  }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }
  function svgEl(tag, attrs) {
    var node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.keys(attrs || {}).forEach(function (key) { node.setAttribute(key, attrs[key]); });
    return node;
  }
  function truncate(value, max) {
    var text = String(value == null ? "" : value);
    return text.length > max ? text.slice(0, max - 1) + "…" : text;
  }
  function labelClass(label) { return String(label || "other").toLowerCase(); }
  function edgeKey(edge) { return edge.source + "|" + edge.type + "|" + edge.target; }
  function status(text) { $("api-status").textContent = text || ""; }

  // ------------------------------------------------------------------ rendering: stats and lists
  function renderStats(stats) {
    var nodes = (stats && stats.nodes) || {};
    var edges = (stats && stats.edges) || {};
    var linkTotal = Object.keys(edges).reduce(function (sum, key) { return sum + Number(edges[key] || 0); }, 0);
    $("stat-tickets").textContent = nodes.Ticket != null ? nodes.Ticket : "–";
    $("stat-symptoms").textContent = nodes.Symptom != null ? nodes.Symptom : "–";
    $("stat-causes").textContent = nodes.Cause != null ? nodes.Cause : "–";
    $("stat-fixes").textContent = nodes.Fix != null ? nodes.Fix : "–";
    $("stat-links").textContent = linkTotal || "–";
  }

  function ticketList(items, onSelect, limit) {
    var list = make("ul", "ticket-list");
    (items || []).slice(0, limit || 6).forEach(function (item) {
      var li = make("li");
      var button = make("button");
      button.type = "button";
      appendText(button, "span", "ticket-key", item.key);
      if (item.shared != null) appendText(button, "span", "ticket-shared", item.shared + " shared");
      appendText(button, "span", "ticket-title", item.title || nameOf(item));
      button.addEventListener("click", function () { onSelect(item.key); });
      li.appendChild(button);
      list.appendChild(li);
    });
    return list;
  }

  function kvList(pairs) {
    var list = make("dl", "kv");
    pairs.forEach(function (pair) {
      appendText(list, "dt", null, pair[0]);
      var dd = make("dd");
      if (pair[1] instanceof Node) dd.appendChild(pair[1]);
      else appendText(dd, null, pair[1] == null || pair[1] === "" ? "—" : pair[1]);
      list.appendChild(dd);
    });
    return list;
  }

  function badge(text, kind) {
    return make("span", "badge " + (kind || "neutral"), text);
  }

  function card(kind, message) {
    var node = make("div", kind + "-state", message);
    return node;
  }

  // ------------------------------------------------------------------ rendering: right panel
  function renderRecommendation(result) {
    if (!result) return card("empty", "Search for a symptom or select a node to inspect it.");
    if (!result.recommendation) {
      var box = make("div", "rec");
      appendText(box, "div", "rec-label", "No match");
      appendText(box, "p", "detail-body", result.message || "No recommendation was found for that text.");
      return box;
    }
    var rec = result.recommendation;
    var fix = rec.fix;
    var box = make("div", "rec");
    appendText(box, "div", "rec-label", "Recommended cause");
    appendText(box, "h2", "rec-title", rec.cause || "Unknown");
    var confLine = make("div", "conf-line");
    appendText(confLine, "span", null, "Confidence from " + (result.counts ? result.counts.tickets : 0) + " tickets");
    appendText(confLine, "span", null, Math.round((rec.confidence || 0) * 100) + "%");
    box.appendChild(confLine);
    var bar = make("div", "bar");
    var fill = make("i");
    fill.style.width = Math.max(0, Math.min(100, (rec.confidence || 0) * 100)) + "%";
    bar.appendChild(fill);
    box.appendChild(bar);

    var verified = fix ? badge(fix.verified ? "VERIFIED" : "UNVERIFIED", fix.verified ? "verified" : "unverified")
                       : badge("NO FIX", "neutral");
    var runbook = rec.doc ? (rec.doc.title || rec.doc.key) + (rec.doc.section ? " · " + rec.doc.section : "") : null;
    var pairs = [
      ["Fix", fix ? (fix.title || fix.key) : "No fix recorded"],
      ["Status", verified],
      ["Runbook", runbook],
      ["Team", rec.team || "Unassigned"],
    ];
    if (fix && fix.success_count != null) pairs.push(["Successes", fix.success_count]);
    if (fix && fix.effective) pairs.push(["Effective", fix.effective]);
    box.appendChild(kvList(pairs));

    if (fix && fix.superseded_by) {
      appendText(box, "p", "hint", "Warning: this fix is superseded by " + fix.superseded_by + ".");
    }
    if (state.graph && fix) {
      var fixNode = state.index.nodes.get(fix.key);
      if (fixNode && fixNode.steps) {
        var steps = make("div", "detail-body");
        appendText(steps, "p", null, fixNode.steps);
        box.appendChild(steps);
      }
    }

    var container = make("div");
    container.appendChild(box);
    if (result.tickets && result.tickets.length) {
      var evidenceHead = make("div", "subhead");
      appendText(evidenceHead, "span", null, "Evidence tickets (" + result.tickets.length + ")");
      container.appendChild(evidenceHead);
      container.appendChild(ticketList(result.tickets, selectNode, 6));
    }
    var similarHead = make("div", "subhead");
    appendText(similarHead, "span", null, "Similar tickets");
    container.appendChild(similarHead);
    if (state.similarFor && state.similarFor === (result.tickets && result.tickets[0] && result.tickets[0].key)) {
      var similar = state.similar ? state.similar.similar : [];
      if (similar.length) container.appendChild(ticketList(similar, selectNode, 6));
      else appendText(container, "p", "hint", "No tickets share a symptom, cause, product or component.");
    } else {
      appendText(container, "p", "hint", "Loading similar tickets…");
    }
    return container;
  }

  function renderNodeDetail(node) {
    var box = make("div", "rec");
    appendText(box, "div", "rec-label", node.label || "Node");
    appendText(box, "h2", "detail-title", nameOf(node));
    appendText(box, "div", "detail-meta", node.key);
    var pairs = [];
    if (node.description) pairs.push(["Description", node.description]);
    if (node.status) pairs.push(["Status", badge(String(node.status).replace(/^./, function (c) { return c.toUpperCase(); }), "neutral")]);
    if (node.severity) pairs.push(["Severity", node.severity]);
    if (node.effective) pairs.push(["Effective", node.effective]);
    if (node.verified != null) pairs.push(["Verified", badge(node.verified ? "YES" : "NO", node.verified ? "verified" : "unverified")]);
    if (node.success_count != null) pairs.push(["Successes", node.success_count]);
    if (node.section) pairs.push(["Section", node.section]);
    if (node.steps) pairs.push(["Steps", node.steps]);
    if (pairs.length) box.appendChild(kvList(pairs));
    else appendText(box, "p", "hint", "No additional properties recorded for this node.");

    var incident = relatedEdges(node.key, state.index);
    var types = new Map();
    incident.forEach(function (edge) { types.set(edge.type, (types.get(edge.type) || 0) + 1); });
    appendText(box, "div", "subhead", "Connections");
    appendText(box, "p", "hint", types.size ?
      Array.from(types.entries()).sort().map(function (entry) { return entry[0] + " " + entry[1]; }).join(" · ") :
      "None in this store.");

    var container = make("div");
    container.appendChild(box);
    if (node.label === "Symptom" || node.label === "Cause") {
      var button = make("button", "preset", "Triage “" + nameOf(node) + "”");
      button.type = "button";
      button.addEventListener("click", function () { runSearch(nameOf(node)); });
      container.appendChild(button);
    }
    return container;
  }

  function renderTicketDetail(ticket) {
    var box = make("div", "rec");
    appendText(box, "div", "rec-label", "Ticket " + ticket.key);
    appendText(box, "h2", "detail-title", ticket.title);
    var meta = [];
    if (ticket.status) meta.push(ticket.status);
    if (ticket.severity) meta.push(ticket.severity);
    if (ticket.created) meta.push(String(ticket.created).slice(0, 10));
    if (ticket.tier) meta.push(ticket.tier);
    if (ticket.channel) meta.push(ticket.channel);
    appendText(box, "div", "detail-meta", meta.join(" · "));
    if (ticket.body) appendText(box, "p", "detail-body", ticket.body);
    var connections = ticket.connections || [];
    appendText(box, "div", "subhead", "Connected entities (" + connections.length + ")");
    var list = make("ul", "ticket-list");
    connections.slice(0, 12).forEach(function (connection) {
      var li = make("li");
      appendText(li, "span", "ticket-key", connection.relationship);
      appendText(li, "span", "ticket-title", (connection.label ? connection.label + " · " : "") + connection.name);
      list.appendChild(li);
    });
    box.appendChild(list);

    var container = make("div");
    container.appendChild(box);
    container.appendChild(appendText(make("div"), "subhead", "Similar tickets"));
    if (state.similarFor === ticket.key) {
      var similar = state.similar ? state.similar.similar : [];
      if (similar.length) container.appendChild(ticketList(similar, selectNode, 8));
      else appendText(container, "p", "hint", "No similar tickets found.");
    } else {
      appendText(container, "p", "hint", "Loading similar tickets…");
    }
    return container;
  }

  function renderGapDetail(detail) {
    var box = make("div", "rec");
    appendText(box, "div", "rec-label", "Open gap");
    appendText(box, "h2", "detail-title", detail.title || detail.name || detail.key);
    appendText(box, "div", "detail-meta", detail.type + " · " + detail.key);
    var pairs = [];
    if (detail.severity) pairs.push(["Severity", detail.severity]);
    if (detail.created) pairs.push(["Created", String(detail.created).slice(0, 10)]);
    if (detail.new) pairs.push(["Superseded by", detail.new + (detail.title ? " — " + detail.title : "")]);
    if (detail.effective) pairs.push(["Effective", detail.effective]);
    box.appendChild(kvList(pairs.length ? pairs : [["Status", "Needs review"]]));
    var container = make("div");
    container.appendChild(box);
    appendText(container, "p", "hint", "This item is highlighted in the graph when its node is present.");
    return container;
  }

  function renderGapsOverview() {
    var counts = state.gaps ? state.gaps.counts : {unresolved_tickets: 0, uncovered_symptoms: 0, superseded_fixes: 0};
    var box = make("div", "rec");
    appendText(box, "div", "rec-label", "Knowledge gaps");
    appendText(box, "h2", "detail-title", counts.unresolved_tickets + " unresolved tickets");
    appendText(box, "p", "detail-body", "Pick an item from the left list to inspect it. " +
      counts.uncovered_symptoms + " symptom(s) have no verified fix and " +
      counts.superseded_fixes + " fix(es) have been superseded.");
    return box;
  }

  function renderDetail() {
    var target = $("detail");
    clear(target);
    if (state.busy && !state.selection) {
      var loading = make("div", "loading-state");
      appendText(loading, "span", "spinner", "");
      loading.appendChild(document.createTextNode(" Working…"));
      target.appendChild(loading);
      return;
    }
    if (state.error) {
      var error = card("error", state.error);
      var retry = make("button", "preset", "Try again");
      retry.type = "button";
      retry.addEventListener("click", function () {
        state.error = null;
        renderDetail();
        if (state.query) runSearch(state.query);
        else if (state.mode === "gaps") loadGaps();
      });
      error.appendChild(retry);
      target.appendChild(error);
      return;
    }
    if (state.gapDetail) { target.appendChild(renderGapDetail(state.gapDetail)); return; }
    if (state.selection && state.index && state.index.nodes.has(state.selection)) {
      var node = state.index.nodes.get(state.selection);
      if (node.label === "Ticket") {
        target.appendChild(renderTicketDetail(state.index.ticketDetail || node));
      } else {
        target.appendChild(renderNodeDetail(node));
      }
      return;
    }
    if (state.mode === "gaps") { target.appendChild(renderGapsOverview()); return; }
    target.appendChild(renderRecommendation(state.triage));
  }

  // ------------------------------------------------------------------ rendering: gaps list
  function renderGapList() {
    var target = $("gaps-list");
    clear(target);
    if (!state.gaps) {
      appendText(target, "p", "hint", state.mode === "gaps" ? "Loading gaps…" : "");
      return;
    }
    var groups = [
      ["Unresolved tickets", state.gaps.unresolved_tickets, "ticket", "key", "title"],
      ["Symptoms without a verified fix", state.gaps.symptoms_without_verified_fix, "symptom", "key", "name"],
      ["Superseded fixes", state.gaps.superseded_fixes, "fix", "old", "title"],
    ];
    groups.forEach(function (group) {
      var title = appendText(target, "div", "section-title", group[0] + " (" + group[1].length + ")");
      title.style.marginTop = "12px";
      if (!group[1].length) {
        appendText(target, "p", "hint", "None.");
        return;
      }
      group[1].forEach(function (item) {
        var button = make("button", "gap-item");
        button.type = "button";
        var key = item[group[3]];
        appendText(button, "span", "ticket-key", key);
        appendText(button, "span", "ticket-title", (group[2] === "fix" ? "→ " + item.new + " " : "") + item[group[4]]);
        button.addEventListener("click", function () {
          state.selection = state.index && state.index.nodes.has(key) ? key : null;
          state.gapDetail = {
            type: group[0], key: key, title: item[group[4]], name: item.name,
            severity: item.severity, created: item.created, new: item.new, effective: item.effective,
          };
          applyHighlights();
          renderDetail();
        });
        target.appendChild(button);
      });
    });
  }

  function gapNodeKeys() {
    if (!state.gaps) return new Set();
    var keys = new Set();
    state.gaps.unresolved_tickets.forEach(function (item) { keys.add(item.key); });
    state.gaps.symptoms_without_verified_fix.forEach(function (item) { keys.add(item.key); });
    state.gaps.superseded_fixes.forEach(function (item) { keys.add(item.old); keys.add(item.new); });
    return keys;
  }

  // ------------------------------------------------------------------ rendering: graph
  function pathFromTriage(result) {
    var nodes = new Set(), edges = new Set();
    if (!result || !result.recommendation) return {nodes: nodes, edges: edges};
    var rec = result.recommendation;
    var causeKey = (result.causes && result.causes[0] && result.causes[0].key) || null;
    var fixKey = rec.fix && rec.fix.key;
    var docKey = rec.doc && rec.doc.key;
    (result.matched_symptoms || []).forEach(function (s) { nodes.add(s.key); });
    if (causeKey) nodes.add(causeKey);
    if (fixKey) nodes.add(fixKey);
    if (docKey) nodes.add(docKey);
    if (rec.team && state.index) {
      state.index.nodes.forEach(function (node, key) {
        if (node.label === "Team" && nameOf(node) === rec.team) nodes.add(key);
      });
    }
    var symptomKeys = new Set((result.matched_symptoms || []).map(function (s) { return s.key; }));
    state.index.edges.forEach(function (edge) {
      var key = edgeKey(edge);
      if (edge.type === "INDICATES" && symptomKeys.has(edge.source) && edge.target === causeKey) edges.add(key);
      else if (edge.type === "FIXES" && edge.source === fixKey && edge.target === causeKey) edges.add(key);
      else if (edge.type === "DOCUMENTED_IN" && edge.source === fixKey && edge.target === docKey) edges.add(key);
      else if (edge.type === "HANDLED_BY" && edge.source === causeKey && nodes.has(edge.target)) edges.add(key);
    });
    (result.tickets || []).slice(0, 8).forEach(function (ticket) {
      nodes.add(ticket.key);
      state.index.edges.forEach(function (edge) {
        if (edge.source === ticket.key && ["REPORTS", "DIAGNOSED_AS", "RESOLVED_BY"].indexOf(edge.type) >= 0) {
          edges.add(edgeKey(edge));
          nodes.add(edge.target);
        }
      });
    });
    return {nodes: nodes, edges: edges};
  }

  function visibleKeys() {
    var data = state.graph, index = state.index;
    var visible = new Set();
    data.nodes.forEach(function (node) { if (node.label !== "Ticket") visible.add(node.key); });
    var bySymptom = {};
    data.edges.forEach(function (edge) {
      if (edge.type === "REPORTS") (bySymptom[edge.target] = bySymptom[edge.target] || []).push(edge.source);
    });
    Object.keys(bySymptom).sort().forEach(function (symptom) {
      bySymptom[symptom].sort().slice(0, 2).forEach(function (key) { visible.add(key); });
    });
    data.nodes.forEach(function (node) {
      if (node.label === "Ticket" && node.status === "investigating") visible.add(node.key);
    });
    if (state.triage) (state.triage.tickets || []).slice(0, 8).forEach(function (t) { visible.add(t.key); });
    if (state.mode === "gaps") gapNodeKeys().forEach(function (key) { if (index.nodes.has(key)) visible.add(key); });
    if (state.selection && index.nodes.has(state.selection)) {
      visible.add(state.selection);
      relatedEdges(state.selection, index).slice(0, 12).forEach(function (edge) {
        visible.add(edge.source); visible.add(edge.target);
      });
    }
    return visible;
  }

  function edgePath(edge, positions) {
    var a = positions[edge.source], b = positions[edge.target];
    var x1 = a.x + NODE_W, y1 = a.y + NODE_H / 2;
    var x2 = b.x, y2 = b.y + NODE_H / 2;
    if (edge.type === "SUPERSEDES") {
      x2 = b.x + NODE_W;
      var mid = Math.max(x1, x2) + 26;
      return "M" + x1 + "," + y1 + " C" + mid + "," + y1 + " " + mid + "," + y2 + " " + x2 + "," + y2;
    }
    if (x2 < x1) {
      x1 = a.x; x2 = b.x + NODE_W;
      var back = Math.max(24, (x1 - x2) * 0.42);
      return "M" + x1 + "," + y1 + " C" + (x1 - back) + "," + y1 + " " + (x2 + back) + "," + y2 + " " + x2 + "," + y2;
    }
    var delta = Math.max(24, (x2 - x1) * 0.42);
    return "M" + x1 + "," + y1 + " C" + (x1 + delta) + "," + y1 + " " + (x2 - delta) + "," + y2 + " " + x2 + "," + y2;
  }

  function renderGraph() {
    if (!state.graph) return;
    var visible = visibleKeys();
    var groups = {};
    LAYERS.forEach(function (label) { groups[label] = []; });
    state.graph.nodes.forEach(function (node) {
      if (!visible.has(node.key)) return;
      var layer = LAYERS.indexOf(node.label) >= 0 ? node.label : "Team";
      (groups[layer] = groups[layer] || []).push(node);
    });
    LAYERS.forEach(function (label) {
      groups[label].sort(function (a, b) { return nameOf(a).localeCompare(nameOf(b)) || a.key.localeCompare(b.key); });
    });

    var maxRows = 1;
    LAYERS.forEach(function (label) { maxRows = Math.max(maxRows, groups[label].length); });
    var positions = {};
    LAYERS.forEach(function (label, column) {
      groups[label].forEach(function (node, row) {
        positions[node.key] = {x: 24 + column * COL_W, y: TOP + row * ROW_H};
      });
    });
    var width = 24 + (LAYERS.length - 1) * COL_W + NODE_W + 24;
    var height = TOP + maxRows * ROW_H + 24;
    state.bounds = {w: width, h: height};

    var svg = $("graph");
    clear(svg);
    var defs = svgEl("defs");
    [["arrow", "#b7c1bc"], ["arrow-active", "#436b80"], ["arrow-path", "#2f6b60"]].forEach(function (spec) {
      var marker = svgEl("marker", {
        id: spec[0], viewBox: "0 0 10 10", refX: "9", refY: "5",
        markerWidth: "6", markerHeight: "6", orient: "auto-start-reverse",
      });
      marker.appendChild(svgEl("path", {d: "M0,1 L10,5 L0,9 z", fill: spec[1]}));
      defs.appendChild(marker);
    });
    svg.appendChild(defs);
    var viewport = svgEl("g", {id: "graph-viewport"});
    var edgesGroup = svgEl("g", {id: "graph-edges"});
    var nodesGroup = svgEl("g", {id: "graph-nodes"});
    viewport.appendChild(edgesGroup);
    viewport.appendChild(nodesGroup);
    svg.appendChild(viewport);

    LAYERS.forEach(function (label, column) {
      var text = svgEl("text", {x: 24 + column * COL_W, y: 30, class: "layer-label"});
      text.textContent = label + "s";
      viewport.appendChild(text);
    });

    var drawn = 0;
    state.edgeTypes = new Map();
    state.graph.edges.forEach(function (edge) {
      state.edgeTypes.set(edgeKey(edge), edge.type);
      if (!SHOWN_EDGES.has(edge.type)) return;
      if (!positions[edge.source] || !positions[edge.target]) return;
      var path = svgEl("path", {
        d: edgePath(edge, positions), class: "edge" + (edge.type === "INDICATES" || edge.type === "SUPERSEDES" ? " dashed" : ""),
        "marker-end": "url(#arrow)",
      });
      path.setAttribute("data-key", edgeKey(edge));
      var title = svgEl("title");
      var source = state.index.nodes.get(edge.source), target = state.index.nodes.get(edge.target);
      title.textContent = edge.type + ": " + (source ? nameOf(source) : edge.source) + " → " +
        (target ? nameOf(target) : edge.target) + (edge.tickets ? " (" + edge.tickets + " tickets)" : "");
      path.appendChild(title);
      edgesGroup.appendChild(path);
      drawn += 1;
    });

    state.graph.nodes.forEach(function (node) {
      if (!positions[node.key]) return;
      var position = positions[node.key];
      var group = svgEl("g", {
        class: "node " + labelClass(node.label), "data-key": node.key,
        transform: "translate(" + position.x + "," + position.y + ")",
        tabindex: "0", role: "button",
        "aria-label": node.label + ": " + nameOf(node),
      });
      group.appendChild(svgEl("rect", {x: 0, y: 0, width: NODE_W, height: NODE_H, rx: 4}));
      var title = svgEl("title");
      title.textContent = nameOf(node) + " · " + node.key;
      group.appendChild(title);
      appendSvgText(group, 11, 15, "node-label", truncate(nameOf(node), 24));
      var sub = node.status || (node.key.indexOf(":") >= 0 ? node.key.split(":")[0] : "") || node.label;
      if (node.success_count != null) sub = node.key + " · " + node.success_count + " uses";
      appendSvgText(group, 11, 28, "node-sub", truncate(sub, 26));
      nodesGroup.appendChild(group);
    });

    $("graph-count").textContent = "Showing " + visible.size + " nodes · " + drawn + " links";
    fitView();
    applyHighlights();
  }

  function appendSvgText(parent, x, y, className, text) {
    var node = svgEl("text", {x: x, y: y, class: className});
    node.textContent = text;
    parent.appendChild(node);
    return node;
  }

  function setView() {
    $("graph").setAttribute("viewBox", state.view.x + " " + state.view.y + " " + state.view.w + " " + state.view.h);
  }

  function fitView() {
    state.view = {x: 0, y: 0, w: state.bounds.w, h: state.bounds.h};
    setView();
  }

  function zoom(factor) {
    var view = state.view;
    var cx = view.x + view.w / 2, cy = view.y + view.h / 2;
    var w = Math.max(200, Math.min(state.bounds.w * 2, view.w * factor));
    var h = w * (view.h / view.w);
    state.view = {x: cx - w / 2, y: cy - h / 2, w: w, h: h};
    setView();
  }

  function computeHighlights() {
    var nodes = new Set(), active = new Set(), path = new Set(), any = false;
    if (state.selection && state.index) {
      any = true;
      nodes.add(state.selection);
      relatedEdges(state.selection, state.index).forEach(function (edge) {
        active.add(edgeKey(edge)); nodes.add(edge.source); nodes.add(edge.target);
      });
    }
    if (state.path && state.path.nodes.size) {
      any = true;
      state.path.nodes.forEach(function (key) { nodes.add(key); });
      state.path.edges.forEach(function (key) { path.add(key); });
    }
    if (state.mode === "gaps" && state.gaps) {
      any = true;
      gapNodeKeys().forEach(function (key) { nodes.add(key); });
    }
    return {nodes: nodes, active: active, path: path, any: any};
  }

  function applyHighlights() {
    var highlight = computeHighlights();
    var svg = $("graph");
    Array.prototype.forEach.call(svg.querySelectorAll(".node"), function (group) {
      var key = group.getAttribute("data-key");
      var classes = group.getAttribute("class").replace(/\s+(is-selected|is-neighbor|is-path|is-dim)/g, "");
      var incident = state.selection && state.index && relatedEdges(key, state.index).some(function (edge) {
        return edge.source === state.selection || edge.target === state.selection;
      });
      if (key === state.selection) classes += " is-selected";
      else if (incident) classes += " is-neighbor";
      if (state.path && state.path.nodes.has(key)) classes += " is-path";
      if (highlight.any && !highlight.nodes.has(key)) classes += " is-dim";
      group.setAttribute("class", classes.trim());
      if (key === state.selection) group.setAttribute("aria-pressed", "true");
      else group.removeAttribute("aria-pressed");
    });
    Array.prototype.forEach.call(svg.querySelectorAll(".edge"), function (path) {
      var key = path.getAttribute("data-key");
      var classes = "edge";
      var type = state.edgeTypes && state.edgeTypes.get(key);
      if (type === "INDICATES" || type === "SUPERSEDES") classes += " dashed";
      var marker = "url(#arrow)";
      if (highlight.path.has(key)) { classes += " is-path"; marker = "url(#arrow-path)"; }
      else if (highlight.active.has(key)) { classes += " is-active"; marker = "url(#arrow-active)"; }
      else if (highlight.any) classes += " is-dim";
      path.setAttribute("class", classes);
      path.setAttribute("marker-end", marker);
    });
  }

  // ------------------------------------------------------------------ actions
  function selectNode(key) {
    if (!key || !state.index || !state.index.nodes.has(key)) return;
    state.selection = key;
    state.gapDetail = null;
    state.error = null;
    var node = state.index.nodes.get(key);
    state.index.ticketDetail = null;
    applyHighlights();
    renderDetail();
    if (node.label === "Ticket") loadSimilar(key);
  }

  function loadSimilar(key) {
    var request = ++state.request;
    state.similarFor = null;
    state.similar = null;
    api.similar(key).then(function (data) {
      if (request !== state.request) return;
      state.similarFor = key;
      state.similar = data;
      renderDetail();
    }).catch(function (error) {
      if (request !== state.request) return;
      state.similarFor = key;
      state.similar = {similar: []};
      status("Similar tickets unavailable: " + error.message);
      renderDetail();
    });
  }

  function runSearch(text) {
    var query = String(text || "").trim();
    if (!query) return;
    var request = ++state.request;
    state.query = query;
    state.busy = true;
    state.error = null;
    state.selection = null;
    state.gapDetail = null;
    state.similar = null;
    state.similarFor = null;
    $("search-input").value = query;
    status("Searching for “" + query + "”…");
    renderDetail();
    api.triage(query).then(function (result) {
      if (request !== state.request) return;
      state.triage = result;
      state.path = pathFromTriage(result);
      state.busy = false;
      status(result.counts ? result.counts.tickets + " tickets considered · " + (result.causes || []).length + " cause(s)" : "Done");
      renderGraph();
      renderDetail();
      var first = result.tickets && result.tickets[0] && result.tickets[0].key;
      if (first) loadSimilar(first);
    }).catch(function (error) {
      if (request !== state.request) return;
      state.busy = false;
      state.error = "Search failed: " + error.message;
      status(state.error);
      renderDetail();
    });
  }

  function loadGaps() {
    var request = ++state.request;
    state.busy = true;
    state.error = null;
    renderGapList();
    api.gaps().then(function (data) {
      if (request !== state.request) return;
      state.gaps = data;
      state.busy = false;
      renderGapList();
      renderGraph();
      renderDetail();
      status(data.counts.unresolved_tickets + " unresolved · " + data.counts.uncovered_symptoms +
        " uncovered symptoms · " + data.counts.superseded_fixes + " superseded fixes");
    }).catch(function (error) {
      if (request !== state.request) return;
      state.busy = false;
      state.error = "Could not load gaps: " + error.message;
      status(state.error);
      renderGapList();
      renderDetail();
    });
  }

  function setMode(mode) {
    state.mode = mode;
    Array.prototype.forEach.call(document.querySelectorAll(".tab"), function (tab) {
      tab.setAttribute("aria-selected", tab.getAttribute("data-mode") === mode ? "true" : "false");
    });
    var notes = {
      triage: "Recommendations from ticket history.",
      graph: "Explore the full knowledge graph. Select a node for details.",
      gaps: "Unresolved tickets, uncovered symptoms and outdated fixes.",
    };
    $("mode-note").textContent = notes[mode];
    $("gaps-panel").hidden = mode !== "gaps";
    $("canvas-title").textContent = mode === "gaps" ? "Knowledge gaps on the graph" :
      "Ticket → Symptom → Cause → Fix → Doc";
    if (mode === "gaps" && !state.gaps) loadGaps();
    else { renderGapList(); renderGraph(); renderDetail(); }
  }

  function showOverlay(message, isError) {
    var overlay = $("canvas-status");
    clear(overlay);
    if (!message) { overlay.hidden = true; return; }
    overlay.hidden = false;
    var cardNode = make("div", isError ? "error-state" : "overlay-card", message);
    overlay.appendChild(cardNode);
  }

  // ------------------------------------------------------------------ events & boot
  function bindEvents() {
    $("search-form").addEventListener("submit", function (event) {
      event.preventDefault();
      runSearch($("search-input").value);
    });
    Array.prototype.forEach.call(document.querySelectorAll(".preset[data-query]"), function (button) {
      button.addEventListener("click", function () { runSearch(button.getAttribute("data-query")); });
    });
    Array.prototype.forEach.call(document.querySelectorAll(".tab"), function (tab) {
      tab.addEventListener("click", function () { setMode(tab.getAttribute("data-mode")); });
    });
    $("zoom-in").addEventListener("click", function () { zoom(0.8); });
    $("zoom-out").addEventListener("click", function () { zoom(1.25); });
    $("zoom-fit").addEventListener("click", fitView);
    $("clear-selection").addEventListener("click", function () {
      state.selection = null;
      state.gapDetail = null;
      applyHighlights();
      renderDetail();
    });

    var svg = $("graph");
    svg.addEventListener("click", function (event) {
      var group = event.target.closest ? event.target.closest(".node") : null;
      if (group) selectNode(group.getAttribute("data-key"));
    });
    svg.addEventListener("keydown", function (event) {
      var group = event.target.closest ? event.target.closest(".node") : null;
      if (group && (event.key === "Enter" || event.key === " ")) {
        event.preventDefault();
        selectNode(group.getAttribute("data-key"));
      }
    });
    var drag = null;
    svg.addEventListener("pointerdown", function (event) {
      if (event.target.closest && event.target.closest(".node")) return;
      drag = {x: event.clientX, y: event.clientY, vx: state.view.x, vy: state.view.y};
      svg.setPointerCapture(event.pointerId);
    });
    svg.addEventListener("pointermove", function (event) {
      if (!drag) return;
      var rect = svg.getBoundingClientRect();
      state.view.x = drag.vx - (event.clientX - drag.x) * state.view.w / Math.max(rect.width, 1);
      state.view.y = drag.vy - (event.clientY - drag.y) * state.view.h / Math.max(rect.height, 1);
      setView();
    });
    svg.addEventListener("pointerup", function () { drag = null; });
    svg.addEventListener("pointercancel", function () { drag = null; });
    svg.addEventListener("wheel", function (event) {
      event.preventDefault();
      var rect = svg.getBoundingClientRect();
      var sx = state.view.x + (event.clientX - rect.left) / Math.max(rect.width, 1) * state.view.w;
      var sy = state.view.y + (event.clientY - rect.top) / Math.max(rect.height, 1) * state.view.h;
      var factor = event.deltaY > 0 ? 1.12 : 0.89;
      var w = Math.max(200, Math.min(state.bounds.w * 2, state.view.w * factor));
      var h = w * (state.view.h / state.view.w);
      state.view = {
        x: sx - (sx - state.view.x) * (w / state.view.w),
        y: sy - (sy - state.view.y) * (h / state.view.h),
        w: w, h: h,
      };
      setView();
    }, {passive: false});
  }

  function boot() {
    bindEvents();
    showOverlay("Loading graph…", false);
    api.stats().then(function (stats) { renderStats(stats || {}); })
      .catch(function (error) { status("Stats unavailable: " + error.message); });
    api.loadGraph().then(function (data) {
      snapshot = data;
      state.graph = data;
      state.index = ensureIndex(data);
      renderGraph();
      showOverlay(null);
      status("Graph ready. Search a symptom or select a node.");
    }).catch(function (error) {
      showOverlay("Could not load the graph: " + error.message, true);
      status("Graph load failed: " + error.message);
    });
  }

  // Exposed for the static demo adapter (defined before this script runs).
  window.triageGraphCore = {
    tokenize: tokenize,
    matchEntities: matchEntities,
    localTriage: function (text) { return localTriage(text, snapshot || (window.triageAdapter && window.triageAdapter.graphData())); },
    localSimilar: function (key) { return localSimilar(key, snapshot || (window.triageAdapter && window.triageAdapter.graphData())); },
    localGaps: function () { return localGaps(snapshot || (window.triageAdapter && window.triageAdapter.graphData())); },
    localTicket: function (key) { return localTicket(key, snapshot || (window.triageAdapter && window.triageAdapter.graphData())); },
    localStats: function () { return (snapshot || (window.triageAdapter && window.triageAdapter.graphData()) || {}).stats || {}; },
  };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})();
