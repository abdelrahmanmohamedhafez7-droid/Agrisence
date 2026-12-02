/* AgriSense A4 engineering GUI prototype — offline renderer.
 *
 * DATA AUTHORITY: window.A4_GUI_BUNDLE (fixtures/bundle.js), generated ONLY from
 * lane-local canonical fixtures (build_gui_bundle.py). This file performs NO
 * network I/O of any kind: no fetch calls, no XHR, no socket APIs, no remote
 * imports. Every control is an explicit simulation preview; nothing here can
 * command hardware, and PHYSICAL_ACTUATION = NOT_AUTHORIZED.
 */
"use strict";

(function () {
  var B = window.A4_GUI_BUNDLE;
  if (!B) {
    document.getElementById("main").textContent =
      "Fixture bundle missing. Regenerate: python3 conformance/tools/build_gui_bundle.py <a4_dir> <backend_root>";
    return;
  }

  // ---------- tiny DOM helpers (textContent everywhere; no innerHTML with data) ----------
  function el(tag, attrs, children) {
    var n = document.createElement(tag);
    attrs = attrs || {};
    for (var k in attrs) {
      if (k === "class") n.className = attrs[k];
      else if (k === "text") n.textContent = attrs[k];
      else n.setAttribute(k, attrs[k]);
    }
    (children || []).forEach(function (c) { if (c) n.appendChild(c); });
    return n;
  }
  function badge(text, kind) {
    return el("span", { class: "badge badge-" + kind, text: text });
  }
  function statusBadge(status) {
    var map = {
      IMPLEMENTED_AT_R12: ["IMPLEMENTED_AT_R12", "impl"],
      REFERENCE_OFFLINE_ONLY: ["REFERENCE_OFFLINE_ONLY", "ref"],
      PLANNED: ["PLANNED", "planned"],
      BLOCKED: ["BLOCKED", "blocked"],
      FIXTURE_ONLY: ["FIXTURE_ONLY", "fixture"],
    };
    var m = map[status] || [status, "ref"];
    return badge(m[0], m[1]);
  }
  function jsonPre(obj) {
    return el("pre", { text: JSON.stringify(obj, null, 2) });
  }
  function logEvent(msg) {
    var log = document.getElementById("event-log");
    var item = el("li", { text: msg });
    log.insertBefore(item, log.firstChild);
    while (log.children.length > 60) log.removeChild(log.lastChild);
  }

  // ---------- scenario bar ----------
  var scenarioSelect = document.getElementById("scenario-select");
  var scenarioInfo = document.getElementById("scenario-info");
  (B.scenario_order || []).forEach(function (sid) {
    var sc = B.scenarios[sid];
    scenarioSelect.appendChild(el("option", { value: sid, text: sc.label }));
  });
  var currentScenario = "";

  function scenarioFixtureSet() {
    if (!currentScenario) return null;
    return new Set(B.scenarios[currentScenario].fixture_ids);
  }

  // ---------- fixture card ----------
  function fixtureCard(fid) {
    var f = B.fixtures[fid];
    if (!f) return el("div", { class: "fixture-card", text: "MISSING FIXTURE: " + fid });
    var card = el("div", { class: "fixture-card", "data-fixture": fid });
    card.appendChild(el("h4", {}, [document.createTextNode(fid + " ")]));
    var h4 = card.firstChild;
    h4.appendChild(badge(f.classification || "FIXTURE_ONLY", "fixture"));
    if (f.fixture_kind) h4.appendChild(document.createTextNode(" "));
    if (f.fixture_kind) h4.appendChild(badge(f.fixture_kind, "ref"));

    var ep = f.endpoint || {};
    card.appendChild(el("div", {
      class: "fixture-meta",
      text: (ep.method || "?") + " " + (ep.path || "?") + "  ·  " + (ep.application || "?"),
    }));

    var exp = f.expect || {};
    var meta = el("div", { class: "fixture-meta" });
    meta.appendChild(document.createTextNode("expected HTTP " + (exp.http_status != null ? exp.http_status : "—")));
    if (exp.rejection_level) {
      meta.appendChild(document.createTextNode(" · rejection level: "));
      meta.appendChild(badge(String(exp.rejection_level), "blocked"));
    }
    card.appendChild(meta);

    if (Array.isArray(exp.assertions) && exp.assertions.length) {
      var ul = el("ul");
      exp.assertions.forEach(function (a) { ul.appendChild(el("li", { text: a })); });
      card.appendChild(ul);
    }
    if (f.note) card.appendChild(el("div", { class: "note", text: f.note }));
    var se = f.source_evidence || {};
    if (se.file) {
      card.appendChild(el("div", {
        class: "note",
        text: "source: " + se.file + (se.lines ? ":" + se.lines : "") + " @ baseline " + String(se.baseline || "").slice(0, 8),
      }));
    }

    var details = el("details");
    details.appendChild(el("summary", { text: "Show fixture payload (simulation preview — nothing is sent)" }));
    var payload = {};
    if (f.request != null) payload.request = f.request;
    if (f.response != null) payload.response_mock = f.response;
    if (f.provenance != null) payload.provenance = f.provenance;
    details.appendChild(jsonPre(Object.keys(payload).length ? payload : f));
    card.appendChild(details);

    var simBtn = el("button", {
      type: "button",
      class: "sim-btn",
      "data-sim": "preview",
      text: "▶ Simulate preview of this fixture (no request, no actuation)",
    });
    simBtn.addEventListener("click", function () {
      logEvent("SIMULATION PREVIEW ONLY — fixture '" + fid + "' (" +
        (ep.method || "?") + " " + (ep.path || "?") + ", expected HTTP " +
        (exp.http_status != null ? exp.http_status : "—") +
        ") rendered locally from lane-local fixtures. No request sent. No physical effect. PHYSICAL_ACTUATION=NOT_AUTHORIZED.");
    });
    card.appendChild(simBtn);
    return card;
  }

  // ---------- view rendering ----------
  function endpointRows(paths) {
    if (!paths || !paths.length) {
      return el("p", { class: "view-summary", text: "No R12 endpoint for this view (see PLANNED/BLOCKED references below)." });
    }
    var table = el("table", { class: "endpoint-table" });
    var thead = el("tr");
    ["Method", "Path", "R12 status", "Journeys"].forEach(function (h) { thead.appendChild(el("th", { text: h, scope: "col" })); });
    table.appendChild(el("thead", {}, [thead]));
    var tbody = el("tbody");
    var byPath = {};
    (B.endpoint_inventory || []).forEach(function (e) {
      (byPath[e.path] = byPath[e.path] || []).push(e);
    });
    paths.forEach(function (p) {
      (byPath[p] || []).forEach(function (e) {
        var tr = el("tr");
        tr.appendChild(el("td", { text: e.method }));
        tr.appendChild(el("td", {}, [el("code", { text: e.path })]));
        tr.appendChild(el("td", {}, [statusBadge(e.status)]));
        tr.appendChild(el("td", { text: (e.journeys || []).join(", ") || "—" }));
        tbody.appendChild(tr);
      });
    });
    table.appendChild(tbody);
    return table;
  }

  function stateMappingPanel(refs) {
    if (!refs || !refs.length) return null;
    var panel = el("div", { class: "panel" });
    panel.appendChild(el("h3", { text: "State mapping (A4-02 accepted vocabulary — rendered, never recomputed)" }));
    refs.forEach(function (key) {
      var sm = B.state_mapping[key];
      if (!sm) return;
      panel.appendChild(el("h3", { text: key, }));
      var table = el("table", { class: "state-table" });
      var head = el("tr");
      head.appendChild(el("th", { text: "Required state", scope: "col" }));
      head.appendChild(el("th", { text: "Actual R12 domain term (or explicit NOT_APPLICABLE)", scope: "col" }));
      table.appendChild(el("thead", {}, [head]));
      var tb = el("tbody");
      var map = sm.mapping || {};
      Object.keys(map).forEach(function (req) {
        var tr = el("tr");
        tr.appendChild(el("td", {}, [el("code", { text: req })]));
        var v = map[req];
        tr.appendChild(el("td", { text: typeof v === "string" ? v : JSON.stringify(v) }));
        tb.appendChild(tr);
      });
      table.appendChild(tb);
      panel.appendChild(table);
      if (sm.source && sm.source.file) {
        panel.appendChild(el("div", { class: "fixture-meta", text: "source: " + sm.source.file + (sm.source.lines ? ":" + sm.source.lines : "") }));
      }
    });
    return panel;
  }

  function renderView(vid) {
    var v = B.views[vid];
    var section = document.getElementById("view-" + vid);
    if (!v || !section) return;
    var body = section.querySelector(".view-body");
    body.textContent = "";

    body.appendChild(el("p", { class: "view-summary", text: v.summary }));
    body.appendChild(el("div", { class: "handoff-ref", text: "Handoff mapping: " + v.handoff_ref }));

    // journey preset buttons (journeys view only)
    if (vid === "journeys") {
      var presets = el("div", { class: "panel" });
      presets.appendChild(el("h3", { text: "Journey presets (simulation — selects fixture scenario locally)" }));
      ["J1", "J2", "J3", "J4", "J5", "J6"].forEach(function (j) {
        var jm = (B.journeys || {})[j];
        var btn = el("button", {
          type: "button", class: "sim-btn", "data-sim": "preview",
          text: j + " — " + (jm ? jm.environment + " / " + jm.scenario : "preset"),
        });
        btn.addEventListener("click", function () {
          scenarioSelect.value = j;
          scenarioSelect.dispatchEvent(new Event("change"));
          logEvent("SIMULATION PREVIEW ONLY — journey preset " + j +
            " (" + (jm ? jm.environment + " / " + jm.scenario : "?") +
            ") selected locally. Fixtures highlighted; no request sent; no actuation.");
        });
        presets.appendChild(btn);
      });
      body.appendChild(presets);
    }

    // semantic caveats
    if (v.semantic_caveats && v.semantic_caveats.length) {
      var cp = el("div", { class: "panel" });
      cp.appendChild(el("h3", { text: "Science & authority limits (fixed; never recomputed in this GUI)" }));
      var cl = el("ul", { class: "caveat-list" });
      v.semantic_caveats.forEach(function (c) { cl.appendChild(el("li", { text: c })); });
      cp.appendChild(cl);
      if (vid === "irrigation-accounting" || vid === "windows-ab" || vid === "quality-freshness") {
        var ne = el("p", { class: "fixture-meta", text: "Non-equivalences (A4-03 accepted): " + (B.non_equivalences || []).join(" · ") });
        cp.appendChild(ne);
      }
      body.appendChild(cp);
    }

    // endpoints
    var epPanel = el("div", { class: "panel" });
    epPanel.appendChild(el("h3", { text: "R12 endpoints referenced (status from A4-01 static inventory)" }));
    epPanel.appendChild(endpointRows(v.endpoint_paths));
    body.appendChild(epPanel);

    // fixtures
    var fg = el("div", { class: "fixture-grid" });
    (v.fixture_ids || []).forEach(function (fid) { fg.appendChild(fixtureCard(fid)); });
    body.appendChild(fg);

    // state mapping
    var smPanel = stateMappingPanel(v.state_mapping_refs);
    if (smPanel) body.appendChild(smPanel);

    // resources
    if (v.resource_refs && v.resource_refs.length) {
      var rp = el("div", { class: "panel" });
      rp.appendChild(el("h3", { text: "Logical resources (A4-03 reference — simulation only)" }));
      var rt = el("table", { class: "state-table" });
      var rh = el("tr");
      ["Resource", "Kind", "Role", "F01 kinds"].forEach(function (h) { rh.appendChild(el("th", { text: h, scope: "col" })); });
      rt.appendChild(el("thead", {}, [rh]));
      var rbt = el("tbody");
      v.resource_refs.forEach(function (rid) {
        var r = (B.resources || {})[rid];
        if (!r) return;
        var tr = el("tr");
        tr.appendChild(el("td", {}, [el("code", { text: rid })]));
        tr.appendChild(el("td", { text: r.kind || "—" }));
        tr.appendChild(el("td", { text: r.binding_role || "—" }));
        tr.appendChild(el("td", { text: (r.f01_kinds || []).join(", ") }));
        rbt.appendChild(tr);
      });
      rt.appendChild(rbt);
      rp.appendChild(rt);
      body.appendChild(rp);
    }

    // F01 vector summary
    if (v.vector_kinds && v.vector_kinds.length) {
      var vp = el("div", { class: "panel" });
      vp.appendChild(el("h3", { text: "Accepted F01 v3 vector summary (read-only baseline reference)" }));
      var vt = el("table", { class: "state-table" });
      var vh = el("tr");
      ["Vector id", "Selected version", "Expected outcome", "Rejection category"].forEach(function (h) { vh.appendChild(el("th", { text: h, scope: "col" })); });
      vt.appendChild(el("thead", {}, [vh]));
      var vbt = el("tbody");
      v.vector_kinds.forEach(function (k) {
        var s = (B.f01_vector_summary || {})[k];
        if (!s) return;
        var tr = el("tr");
        tr.appendChild(el("td", {}, [el("code", { text: k })]));
        tr.appendChild(el("td", { text: s.selected_version }));
        tr.appendChild(el("td", {}, [badge(s.expected_outcome === "accept" ? "accept" : "reject", s.expected_outcome === "accept" ? "impl" : "blocked")]));
        tr.appendChild(el("td", { text: s.rejection_category || "—" }));
        vbt.appendChild(tr);
      });
      vt.appendChild(vbt);
      vp.appendChild(vt);
      vp.appendChild(el("div", { class: "fixture-meta", text: B.manifest.vector_note }));
      body.appendChild(vp);
    }

    // planned / blocked references
    var planned = (v.planned_refs || []);
    if (planned.length) {
      var pp = el("div", { class: "panel" });
      pp.appendChild(el("h3", { text: "Future surface (PLANNED — no R12 endpoint; design only)" }));
      var pu = el("ul", { class: "caveat-list" });
      (B.planned_interfaces || []).forEach(function (pi) {
        if (planned.indexOf(pi.name) === -1) return;
        var li = el("li");
        li.appendChild(statusBadge("PLANNED"));
        li.appendChild(document.createTextNode(" " + pi.name + (pi.source ? " — " + pi.source : "")));
        pu.appendChild(li);
      });
      pp.appendChild(pu);
      body.appendChild(pp);
    }

    applyScenarioHighlight(body);
  }

  function applyScenarioHighlight(scope) {
    var set = scenarioFixtureSet();
    (scope || document).querySelectorAll(".fixture-card").forEach(function (card) {
      card.classList.remove("in-scenario", "dimmed");
      if (!set) return;
      if (set.has(card.getAttribute("data-fixture"))) card.classList.add("in-scenario");
      else card.classList.add("dimmed");
    });
  }

  function updateScenarioInfo() {
    scenarioInfo.textContent = "";
    if (!currentScenario) return;
    var sc = B.scenarios[currentScenario];
    var p = el("p");
    p.appendChild(document.createTextNode(sc.label + " · fixtures: " + sc.fixture_ids.join(", ") + " · views: " + sc.views.join(", ")));
    scenarioInfo.appendChild(p);
    var note = el("p", { class: "fixture-meta", text: "Scenario rendering is a local fixture filter/highlight. No request is sent; no actuation exists in this prototype." });
    scenarioInfo.appendChild(note);
  }

  scenarioSelect.addEventListener("change", function () {
    currentScenario = scenarioSelect.value;
    updateScenarioInfo();
    applyScenarioHighlight(document);
    logEvent(currentScenario
      ? "Scenario selected locally: " + currentScenario + " (fixture highlight only — no request, no actuation)."
      : "Scenario cleared — all fixtures shown without highlight.");
    if (currentScenario) {
      var sc = B.scenarios[currentScenario];
      // navigate to the first affected view for convenience
      if (sc.views && sc.views.length) navigateTo(sc.views[0], false);
    }
  });

  // ---------- routing ----------
  function navigateTo(vid, log) {
    if (B.view_order.indexOf(vid) === -1) vid = B.view_order[0];
    B.view_order.forEach(function (id) {
      var sec = document.getElementById("view-" + id);
      if (sec) sec.hidden = id !== vid;
      var btn = document.querySelector('.nav-btn[data-view="' + id + '"]');
      if (btn) {
        if (id === vid) btn.setAttribute("aria-current", "true");
        else btn.removeAttribute("aria-current");
      }
    });
    renderView(vid);
    if (window.location.hash !== "#/" + vid) {
      window.location.hash = "#/" + vid;
    }
    if (log !== false) {
      logEvent("View opened: " + vid + " (fixture data rendered locally; offline).");
    }
  }

  document.querySelectorAll(".nav-btn").forEach(function (btn) {
    btn.addEventListener("click", function () { navigateTo(btn.getAttribute("data-view")); });
  });

  window.addEventListener("hashchange", function () {
    var vid = (window.location.hash || "").replace(/^#\//, "");
    if (vid) navigateTo(vid, false);
  });

  // ---------- boot ----------
  var initial = (window.location.hash || "").replace(/^#\//, "");
  if (B.view_order.indexOf(initial) === -1) initial = B.view_order[0];
  navigateTo(initial, false);
  logEvent("Prototype loaded. Data authority: lane-local generated fixture bundle (baseline d57dfd05). FIXTURE-ONLY — no network, no actuation.");
})();
