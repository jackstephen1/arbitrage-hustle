(function () {
  "use strict";

  var DATA = null;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var money = function (n) { return "$" + Math.round(n).toLocaleString("en-US"); };
  var money2 = function (n) { return (n < 0 ? "−" : "") + "$" + Math.abs(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); };
  var reduceMotion = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------- tabs ---------- */
  var tabs = document.querySelectorAll('[role="tab"]');
  function showTab(name) {
    tabs.forEach(function (t) {
      var on = t.id === "tab-" + name;
      t.setAttribute("aria-selected", on ? "true" : "false");
      $("#" + t.getAttribute("aria-controls")).hidden = !on;
    });
    try { history.replaceState(null, "", "#" + name); } catch (e) {}
  }
  tabs.forEach(function (t) { t.addEventListener("click", function () { showTab(t.id.replace("tab-", "")); }); });

  /* ---------- chronograph dial ---------- */
  var NS = "http://www.w3.org/2000/svg";
  function el(tag, attrs, parent) {
    var e = document.createElementNS(NS, tag);
    for (var k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function polar(cx, cy, r, deg) { var a = (deg - 90) * Math.PI / 180; return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; }

  function buildDial(stats) {
    var svg = $("#dial");
    svg.innerHTML = "";
    var defs = el("defs", {}, svg);
    var g1 = el("linearGradient", { id: "brass", x1: "0", y1: "0", x2: "1", y2: "1" }, defs);
    [["0", "#e2c98f"], ["0.45", "#a98a4a"], ["1", "#6e5a30"]].forEach(function (s) { el("stop", { offset: s[0], "stop-color": s[1] }, g1); });
    var g2 = el("radialGradient", { id: "face", cx: "50%", cy: "42%", r: "62%" }, defs);
    el("stop", { offset: "0", "stop-color": "#1d4636" }, g2);
    el("stop", { offset: "1", "stop-color": "#0b2018" }, g2);
    var g3 = el("radialGradient", { id: "sub", cx: "50%", cy: "50%", r: "55%" }, defs);
    el("stop", { offset: "0", "stop-color": "#0a1f17" }, g3);
    el("stop", { offset: "1", "stop-color": "#0e2a20" }, g3);

    // case and bezel
    el("circle", { cx: 300, cy: 300, r: 292, fill: "url(#brass)" }, svg);
    el("circle", { cx: 300, cy: 300, r: 276, fill: "#0a1d16" }, svg);
    el("circle", { cx: 300, cy: 300, r: 270, fill: "url(#brass)" }, svg);
    el("circle", { cx: 300, cy: 300, r: 262, fill: "url(#face)" }, svg);

    // sunburst
    var sun = el("g", { opacity: "0.07", stroke: "#ece4cc", "stroke-width": "1" }, svg);
    for (var i = 0; i < 120; i++) { var p = polar(300, 300, 258, i * 3); el("line", { x1: 300, y1: 300, x2: p[0], y2: p[1] }, sun); }
    el("circle", { cx: 300, cy: 300, r: 262, fill: "none", stroke: "#0a1d16", "stroke-width": "6", opacity: ".5" }, svg);

    // minute track and baton markers
    for (var m = 0; m < 60; m++) {
      var five = m % 5 === 0;
      var a = polar(300, 300, 252, m * 6), b = polar(300, 300, five ? 232 : 243, m * 6);
      el("line", { x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: five ? "#c4a461" : "#92a495", "stroke-width": five ? 3.5 : 1.2, "stroke-linecap": "butt" }, svg);
    }

    // brand
    var t1 = el("text", { x: 300, y: 148, "text-anchor": "middle", fill: "#c4a461", "font-family": "Bodoni Moda, serif", "font-style": "italic", "font-size": 30 }, svg);
    t1.textContent = "Arbitrage";
    var t2 = el("text", { x: 300, y: 176, "text-anchor": "middle", fill: "#92a495", "font-family": "Jost, sans-serif", "font-size": 13, "letter-spacing": "4" }, svg);
    t2.textContent = "AUTOMATIC SCANNER";

    // sub-registers
    var regs = [
      { cx: 190, cy: 318, label: "Live deals", value: stats.live, max: niceMax(stats.live, [10, 20, 30, 50, 100]), fmt: function (v) { return String(Math.round(v)); } },
      { cx: 410, cy: 318, label: "Avg. discount", value: stats.disc, max: 100, fmt: function (v) { return Math.round(v) + "%"; } },
      { cx: 300, cy: 430, label: "Best profit", value: stats.best, max: niceMax(stats.best, [250, 500, 1000, 2000]), fmt: function (v) { return money(v); } }
    ];
    var hands = [];
    regs.forEach(function (r) {
      var R = 66;
      el("circle", { cx: r.cx, cy: r.cy, r: R + 4, fill: "none", stroke: "url(#brass)", "stroke-width": 2 }, svg);
      el("circle", { cx: r.cx, cy: r.cy, r: R, fill: "url(#sub)" }, svg);
      for (var k = 0; k <= 10; k++) {
        var deg = -135 + k * 27, big = k % 5 === 0;
        var p1 = polar(r.cx, r.cy, R - 3, deg), p2 = polar(r.cx, r.cy, big ? R - 14 : R - 9, deg);
        el("line", { x1: p1[0], y1: p1[1], x2: p2[0], y2: p2[1], stroke: big ? "#c4a461" : "#92a495", "stroke-width": big ? 2 : 1 }, svg);
      }
      var v = el("text", { x: r.cx, y: r.cy + 30, "text-anchor": "middle", fill: "#ece4cc", "font-family": "Jost, sans-serif", "font-weight": 400, "font-size": 20 }, svg);
      v.textContent = r.fmt(r.value);
      var l = el("text", { x: r.cx, y: r.cy + 47, "text-anchor": "middle", fill: "#c4a461", "font-family": "Bodoni Moda, serif", "font-style": "italic", "font-size": 12 }, svg);
      l.textContent = r.label;
      var h = el("g", {}, svg);
      el("line", { x1: r.cx, y1: r.cy + 8, x2: r.cx, y2: r.cy - (R - 18), stroke: "#ece4cc", "stroke-width": 2.2, "stroke-linecap": "round" }, h);
      el("circle", { cx: r.cx, cy: r.cy, r: 4.5, fill: "#c4a461" }, svg);
      hands.push({ g: h, cx: r.cx, cy: r.cy, target: -135 + Math.min(1, r.value / r.max) * 270 });
    });

    // main hands, set at 10:10 as in watch advertising
    var main = el("g", {}, svg);
    var hour = el("g", {}, main), minute = el("g", {}, main);
    el("path", { d: "M300 318 L292 300 L300 188 L308 300 Z", fill: "#ece4cc", stroke: "#0a1d16", "stroke-width": 1.5 }, hour);
    el("path", { d: "M300 322 L295 300 L300 96 L305 300 Z", fill: "#ece4cc", stroke: "#0a1d16", "stroke-width": 1.5 }, minute);
    el("circle", { cx: 300, cy: 300, r: 9, fill: "url(#brass)", stroke: "#0a1d16", "stroke-width": 2 }, svg);
    el("circle", { cx: 300, cy: 300, r: 3, fill: "#0a1d16" }, svg);
    // reorder so hands sit above the registers' centre caps
    svg.appendChild(main);
    svg.appendChild(svg.querySelector("circle[r='9']"));
    svg.appendChild(svg.querySelector("circle[r='3']"));

    var HOUR = -60, MIN = 60; // 10:10
    // sub-hand: rotation of 0 points straight up, so subtract the -135 rest angle correctly
    function apply(f) {
      hour.setAttribute("transform", "rotate(" + (HOUR * f) + " 300 300)");
      minute.setAttribute("transform", "rotate(" + (MIN * f) + " 300 300)");
      hands.forEach(function (h) { h.g.setAttribute("transform", "rotate(" + (-135 + (h.target + 135) * f) + " " + h.cx + " " + h.cy + ")"); });
    }
    if (reduceMotion) { apply(1); return; }
    apply(0);
    var start = null, dur = 1600;
    function frame(ts) {
      if (start === null) start = ts;
      var t = Math.min(1, (ts - start) / dur);
      var f = 1 - Math.pow(1 - t, 4);
      apply(f);
      if (t < 1) requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }
  function txt(parent, x, y, s, anchor) {
    var t = el("text", { x: x, y: y, "text-anchor": anchor, fill: "#92a495", "font-family": "Jost, sans-serif", "font-size": 10 }, parent);
    t.textContent = s;
  }
  function niceMax(v, steps) { for (var i = 0; i < steps.length; i++) if (v <= steps[i]) return steps[i]; return Math.ceil(v / 100) * 100; }

  /* ---------- deals ---------- */
  function renderScanLine() {
    var ls = DATA.last_scan;
    if (!ls) { $("#scan-line").textContent = "No scans yet. The first one runs on the next schedule."; return; }
    var when = new Date(ls.finished_at || ls.started_at);
    var s = when.toLocaleString("en-US", { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
    $("#scan-line").textContent = "Last scan " + s + ", " + ls.listings_seen.toLocaleString("en-US") + " listings read.";
  }

  function filteredDeals() {
    var cat = $("#f-category").value, minP = parseFloat($("#f-profit").value) || 0, live = $("#f-live").checked, sort = $("#f-sort").value;
    var list = DATA.deals.filter(function (d) {
      return (!cat || d.category === cat) && d.net_profit_low >= minP && (!live || d.live);
    });
    var by = {
      profit: function (a, b) { return b.net_profit_low - a.net_profit_low; },
      discount: function (a, b) { return b.discount_pct - a.discount_pct; },
      recent: function (a, b) { return a.found_at < b.found_at ? 1 : -1; },
      price: function (a, b) { return a.landed_cost - b.landed_cost; }
    }[sort];
    return list.sort(by);
  }

  function basisLine(d) {
    var m = d.basis && d.basis.match(/^(.*) \((\d+) comparable listings\)$/);
    if (!m) return "";
    return '<p class="meta basis">Priced from ' + m[2] + " other " + esc(m[1].split(":")[1].toUpperCase()) + " listings.</p>";
  }

  function renderDeals() {
    var list = filteredDeals();
    $("#deal-count").textContent = list.length ? list.length + (list.length === 1 ? " watch" : " watches") + " match." : "";
    var box = $("#entries");
    if (!list.length) {
      var liveOn = $("#f-live").checked;
      box.innerHTML = '<li class="empty">Nothing matches right now.' + (liveOn ? " Untick “Still listed” to see deals that have since ended." : " Lower the profit minimum to see more.") + "</li>";
      return;
    }
    box.innerHTML = list.map(function (d) {
      var img = d.image_url ? '<img src="' + esc(d.image_url) + '" alt="" loading="lazy" width="122" height="122">' : "";
      return '<li class="entry' + (d.live ? "" : " ended") + '">' +
        '<div class="photo">' + img + '<span class="rank" aria-hidden="true"></span></div>' +
        '<div><h3>' + esc(d.title) + (d.live ? "" : '<span class="state">no longer listed</span>') + (d.discount_pct > 60 ? '<span class="state">unusually cheap, confirm it is a complete watch</span>' : "") + "</h3>" +
        (d.flags ? '<p class="meta flags">Check before buying: ' + esc(d.flags) + ".</p>" : "") +
        '<p class="meta">' + esc(d.condition || "Condition not stated") + (d.seller_username ? " &middot; " + esc(d.seller_username) + " (" + (d.seller_feedback || 0).toLocaleString("en-US") + ")" : "") + "</p>" +
        '<p class="cost"><b>' + money(d.last_price) + "</b> <span>+ " + money(d.last_shipping) + " shipping, " + money(d.landed_cost) + " with tax. Resells for " + money(d.estimated_low) + " to " + money(d.estimated_high) + ".</span></p>" +
        basisLine(d) + "</div>" +
        '<div class="profit"><div class="big">' + money(d.net_profit_low) + '</div><div class="sub">profit after fees, up to ' + money(d.net_profit_high) + "<br>" + Math.round(d.discount_pct) + "% under resale</div>" +
        '<div class="actions"><a class="btn solid" href="' + esc(d.url) + '" target="_blank" rel="noopener">View listing</a>' +
        '<button class="btn line" data-log="' + esc(d.item_id) + '">Log purchase</button></div></div></li>';
    }).join("");
  }

  /* ---------- appraise ---------- */
  function appraise() {
    var v = function (id) { return parseFloat($("#" + id).value) || 0; };
    var ask = v("a-ask"), ship = v("a-ship"), resale = v("a-resale"), target = v("a-target");
    var tax = v("a-tax") / 100, fee = v("a-fee") / 100, out = v("a-out");
    var landed = (ask + ship) * (1 + tax);
    var net = resale * (1 - fee) - landed - out;
    var roi = landed > 0 ? net / landed * 100 : 0;
    var walk = (resale * (1 - fee) - out - target) / (1 + tax) - ship;
    $("#appraise-result").innerHTML =
      '<p class="verdict">' + (net > 0 ? "You would make" : "You would lose") + '</p>' +
      '<p class="net ' + (net > 0 ? "win" : "loss") + '">' + money2(net) + "</p>" +
      "<dl><dt>Paid with tax and shipping</dt><dd>" + money2(landed) + "</dd>" +
      "<dt>Resale after eBay fee</dt><dd>" + money2(resale * (1 - fee)) + "</dd>" +
      "<dt>Shipping out</dt><dd>" + money2(out) + "</dd>" +
      "<dt>Return on money spent</dt><dd>" + roi.toFixed(0) + "%</dd></dl>" +
      '<div class="walk">To clear ' + money(target) + ', pay no more than <b>' + (walk > 0 ? money(walk) : "nothing") + "</b> for the watch.</div>";
  }

  /* ---------- ledger (this browser only) ---------- */
  var KEY = "af_ledger_v1";
  function loadLedger() { try { return JSON.parse(localStorage.getItem(KEY)) || []; } catch (e) { return []; } }
  function saveLedger(rows) { try { localStorage.setItem(KEY, JSON.stringify(rows)); } catch (e) { $("#ledger-note").textContent = "This browser would not save your ledger. Export a CSV before you close the page."; } }
  function sellCosts(sold) { return sold * 0.15 + 9.5; }
  function profitOf(r) { return r.sold == null ? null : r.sold - sellCosts(r.sold) - r.paid; }

  function renderLedger() {
    var rows = loadLedger();
    var done = rows.filter(function (r) { return r.sold != null; });
    var profit = done.reduce(function (s, r) { return s + profitOf(r); }, 0);
    var wins = done.filter(function (r) { return profitOf(r) > 0; }).length;
    var out = rows.filter(function (r) { return r.sold == null; }).reduce(function (s, r) { return s + r.paid; }, 0);
    $("#ledger-totals").innerHTML =
      '<div><div class="n ' + (profit >= 0 ? "win" : "loss") + '">' + money2(profit) + '</div><div class="l">Profit on sold watches</div></div>' +
      '<div><div class="n">' + done.length + '</div><div class="l">Sold</div></div>' +
      '<div><div class="n">' + (done.length ? Math.round(wins / done.length * 100) + "%" : "–") + '</div><div class="l">Sold at a profit</div></div>' +
      '<div><div class="n">' + money(out) + '</div><div class="l">Tied up in unsold watches</div></div>';
    var t = $("#ledger-table");
    if (!rows.length) { t.innerHTML = '<tr><td class="empty">No flips logged yet. Add your first above, or press “Log purchase” on a deal.</td></tr>'; return; }
    t.innerHTML = "<thead><tr><th>Watch</th><th class='num'>Paid</th><th class='num'>Sold for</th><th class='num'>Profit</th><th></th></tr></thead><tbody>" +
      rows.slice().reverse().map(function (r) {
        var p = profitOf(r);
        var soldCell = r.sold != null ? money2(r.sold) : '<input class="inline" type="number" min="0" step="0.01" placeholder="sold for" data-sell="' + r.id + '" aria-label="Sold price for ' + esc(r.item) + '">';
        return "<tr><td>" + esc(r.item) + '</td><td class="num">' + money2(r.paid) + '</td><td class="num">' + soldCell + '</td><td class="num ' + (p == null ? "" : p > 0 ? "win" : "loss") + '">' + (p == null ? "unsold" : money2(p)) + '</td><td class="num"><button class="mini" data-del="' + r.id + '">Remove</button></td></tr>';
      }).join("") + "</tbody>";
  }

  function addLedger(item, paid, sold) {
    var rows = loadLedger();
    rows.push({ id: String(Date.now()) + Math.floor(Math.random() * 1000), item: item, paid: paid, sold: sold });
    saveLedger(rows); renderLedger();
  }

  function exportCsv() {
    var rows = loadLedger();
    var csv = "watch,paid,sold,profit\n" + rows.map(function (r) {
      var p = profitOf(r);
      return '"' + r.item.replace(/"/g, '""') + '",' + r.paid + "," + (r.sold == null ? "" : r.sold) + "," + (p == null ? "" : p.toFixed(2));
    }).join("\n");
    var a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    a.download = "flips.csv"; document.body.appendChild(a); a.click(); a.remove();
  }

  /* ---------- market charts ---------- */
  function renderMarket() {
    var s = DATA.scans;
    var box = $("#chart-scans");
    if (s.length < 2) {
      box.innerHTML = '<p class="empty">The line appears after the second scan. Four scans run each day.</p>';
    } else {
      var W = 520, H = 220, pad = { l: 44, r: 12, t: 12, b: 28 };
      var max = Math.max.apply(null, s.map(function (x) { return x.listings_seen; })) * 1.1;
      var x = function (i) { return pad.l + i * (W - pad.l - pad.r) / (s.length - 1); };
      var y = function (v) { return H - pad.b - v / max * (H - pad.t - pad.b); };
      var path = s.map(function (p, i) { return (i ? "L" : "M") + x(i).toFixed(1) + " " + y(p.listings_seen).toFixed(1); }).join(" ");
      var grid = [0, .5, 1].map(function (f) { var v = max * f; return '<line x1="' + pad.l + '" x2="' + (W - pad.r) + '" y1="' + y(v) + '" y2="' + y(v) + '" stroke="rgba(196,164,97,.2)"/><text x="' + (pad.l - 8) + '" y="' + (y(v) + 4) + '" text-anchor="end">' + Math.round(v).toLocaleString("en-US") + "</text>"; }).join("");
      var d0 = new Date(s[0].started_at).toLocaleDateString("en-US", { month: "short", day: "numeric" });
      var d1 = new Date(s[s.length - 1].started_at).toLocaleDateString("en-US", { month: "short", day: "numeric" });
      box.innerHTML = '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Listings read per scan from ' + d0 + " to " + d1 + '">' + grid + '<path d="' + path + '" fill="none" stroke="#c4a461" stroke-width="2"/><text x="' + pad.l + '" y="' + (H - 6) + '">' + d0 + '</text><text x="' + (W - pad.r) + '" y="' + (H - 6) + '" text-anchor="end">' + d1 + "</text></svg>";
    }
    var c = DATA.categories, cm = $("#chart-cats");
    if (!c.length) { cm.innerHTML = '<p class="empty">Nothing recorded yet.</p>'; return; }
    var top = Math.max.apply(null, c.map(function (r) { return r.listings; }));
    cm.innerHTML = '<svg viewBox="0 0 520 ' + (c.length * 56 + 10) + '" role="img" aria-label="Listings seen by category">' + c.map(function (r, i) {
      var w = Math.max(4, r.listings / top * 330), yy = i * 56 + 6;
      return '<text x="0" y="' + (yy + 16) + '" style="font-family:Bodoni Moda,serif;font-style:italic;font-size:16px;fill:#ece4cc">' + esc(r.category.replace(/_/g, " ")) + '</text>' +
        '<rect x="0" y="' + (yy + 26) + '" width="' + w + '" height="10" fill="#c4a461"/>' +
        '<text x="' + (w + 10) + '" y="' + (yy + 35) + '">' + r.listings.toLocaleString("en-US") + " listings, average " + money(r.avg_price) + "</text>";
    }).join("") + "</svg>";
  }

  /* ---------- wiring ---------- */
  function init() {
    var live = DATA.deals.filter(function (d) { return d.live; });
    var discAvg = live.length ? live.reduce(function (s, d) { return s + d.discount_pct; }, 0) / live.length : 0;
    var best = live.reduce(function (m, d) { return Math.max(m, d.net_profit_low); }, 0);
    buildDial({ live: live.length, disc: discAvg, best: best });
    renderScanLine();

    var cats = Array.from(new Set(DATA.deals.map(function (d) { return d.category; })));
    $("#f-category").insertAdjacentHTML("beforeend", cats.map(function (c) { return '<option value="' + esc(c) + '">' + esc(c.replace(/_/g, " ").replace(/^./, function (x) { return x.toUpperCase(); })) + "</option>"; }).join(""));
    $("#filters").addEventListener("input", renderDeals);
    renderDeals();

    $("#appraise-form").addEventListener("input", appraise); appraise();
    renderMarket(); renderLedger();

    $("#entries").addEventListener("click", function (e) {
      var b = e.target.closest("[data-log]"); if (!b) return;
      var d = DATA.deals.find(function (x) { return x.item_id === b.getAttribute("data-log"); });
      if (!d) return;
      showTab("ledger");
      $("#l-item").value = d.title.slice(0, 60); $("#l-paid").value = d.landed_cost.toFixed(2); $("#l-sold").value = "";
      $("#l-item").focus();
    });
    $("#ledger-form").addEventListener("submit", function () {});
    $("#l-add").addEventListener("click", function () {
      var item = $("#l-item").value.trim(), paid = parseFloat($("#l-paid").value), sold = $("#l-sold").value === "" ? null : parseFloat($("#l-sold").value);
      if (!item || isNaN(paid)) { ($("#l-item").value ? $("#l-paid") : $("#l-item")).focus(); return; }
      addLedger(item, paid, sold);
      $("#l-item").value = ""; $("#l-paid").value = ""; $("#l-sold").value = "";
    });
    $("#ledger-table").addEventListener("click", function (e) {
      var b = e.target.closest("[data-del]"); if (!b) return;
      saveLedger(loadLedger().filter(function (r) { return r.id !== b.getAttribute("data-del"); })); renderLedger();
    });
    $("#ledger-table").addEventListener("change", function (e) {
      var id = e.target.getAttribute("data-sell"); if (!id || e.target.value === "") return;
      var rows = loadLedger(); rows.forEach(function (r) { if (r.id === id) r.sold = parseFloat(e.target.value); });
      saveLedger(rows); renderLedger();
    });
    $("#l-export").addEventListener("click", exportCsv);

    var h = (location.hash || "").slice(1);
    if (["deals", "appraise", "ledger", "market"].indexOf(h) > -1) showTab(h);
  }

  fetch("data/site.json", { cache: "no-store" })
    .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(function (d) { DATA = d; init(); })
    .catch(function () {
      $("#scan-line").textContent = "The scan data could not be loaded. Reload the page, or check that docs/data/site.json exists.";
    });
})();
