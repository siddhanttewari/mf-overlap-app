/* Compact US cost calculator widget. Place <div id="oiq-us-cost"></div> plus this script and us-cost-engine.js on any page. */
(function () {
  'use strict';
  var box = document.getElementById('oiq-us-cost');
  if (!box || !window.OIQCost) return;
  var nf = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 });
  function inr(v) { return '₹' + nf.format(Math.round(v)); }
  function parse(s) { var n = parseInt(String(s).replace(/[^0-9]/g, ''), 10); return isNaN(n) ? 0 : n; }
  function track(n, p) { try { window.oiqTrack && window.oiqTrack(n, p); } catch (e) {} }
  var css = '#oiq-us-cost{border:1px solid #c7d2fe;background:#fff;border-radius:16px;padding:18px;margin:22px 0;font-family:Inter,sans-serif}' +
    '#oiq-us-cost h3{margin:0 0 4px;font-size:18px;font-weight:800;color:#0f172a}#oiq-us-cost .s{font-size:13px;color:#64748b;margin:0 0 12px}' +
    '#oiq-us-cost .g{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}@media(max-width:560px){#oiq-us-cost .g{grid-template-columns:1fr}}' +
    '#oiq-us-cost label{display:block;font-size:12px;font-weight:600;color:#334155;margin-bottom:4px}#oiq-us-cost input,#oiq-us-cost select{width:100%;border:1px solid #cbd5e1;border-radius:10px;padding:9px 10px;font-size:14px;background:#fff}' +
    '#oiq-us-cost ol{margin:14px 0 0;padding:0;list-style:none}#oiq-us-cost li{display:flex;justify-content:space-between;gap:10px;padding:8px 0;border-bottom:1px solid #f1f5f9;font-size:14px}' +
    '#oiq-us-cost li b{color:#0f172a}#oiq-us-cost li span{color:#64748b;font-size:12px}#oiq-us-cost .cta{display:inline-block;margin-top:12px;background:linear-gradient(90deg,#4f46e5,#7c3aed);color:#fff;font-weight:600;font-size:14px;border-radius:10px;padding:9px 14px;text-decoration:none}';
  var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
  box.innerHTML = '<h3>What would it cost you? Quick check</h3><p class="s">Full cost over 5 years including bank transfer fees and currency markup, across 11 platforms.</p>' +
    '<div class="g"><div><label for="oe-a">Invest a year (₹)</label><input id="oe-a" inputmode="numeric" value="3,00,000"></div>' +
    '<div><label for="oe-f">Send money</label><select id="oe-f"><option value="12">Every month</option><option value="4">Every quarter</option><option value="1">Once a year</option></select></div>' +
    '<div><label for="oe-b">Your bank</label><select id="oe-b"></select></div></div><ol id="oe-r"></ol><a class="cta" id="oe-go" href="/us-investing-cost-calculator">See all 11 and the full breakdown →</a>';
  var D;
  function run() {
    var b = D.banks.filter(function (x) { return x.id === document.getElementById('oe-b').value; })[0];
    var sm = b.smallUsd != null ? b.smallUsd * D.usdInr.rate : b.smallInr, lg = b.largeUsd != null ? b.largeUsd * D.usdInr.rate : b.largeInr;
    var s = { yearlyInr: Math.max(1000, parse(document.getElementById('oe-a').value)), transfersPerYear: +document.getElementById('oe-f').value, years: 5,
      growthPct: 10, sharePriceUsd: 100, ordersPerTransfer: 1, markupPct: D.bank.markupPct, outwardFeeSmallInr: sm, outwardFeeLargeInr: lg,
      inwardFeeInr: D.bank.inwardFeeInr, sellAtEnd: true };
    var r = OIQCost.compare(s, D);
    document.getElementById('oe-r').innerHTML = r.slice(0, 3).map(function (x, i) {
      return '<li><b>' + (i + 1) + '. ' + x.name + '</b><span>' + inr(x.total) + ' · ' + x.pctOfInvested.toFixed(1) + '% of invested</span></li>';
    }).join('') + '<li><b>' + r.length + '. ' + r[r.length - 1].name + ' (most expensive)</b><span>' + inr(r[r.length - 1].total) + '</span></li>';
    document.getElementById('oe-go').href = '/us-investing-cost-calculator?a=' + s.yearlyInr + '&f=' + s.transfersPerYear + '&y=5&b=' + b.id;
  }
  fetch('/data/us-platform-fees.json?v=2').then(function (r) { return r.json(); }).then(function (j) {
    D = j; var sel = document.getElementById('oe-b');
    D.banks.filter(function (b) { return b.id !== 'custom'; }).forEach(function (b) { var o = document.createElement('option'); o.value = b.id; o.textContent = b.name; sel.appendChild(o); });
    ['oe-a', 'oe-f', 'oe-b'].forEach(function (id) { var e = document.getElementById(id); e.addEventListener('input', run); e.addEventListener('change', run); });
    document.getElementById('oe-go').addEventListener('click', function () { track('us_calc_embed_click', {}); });
    run();
  }).catch(function () { box.style.display = 'none'; });
})();
