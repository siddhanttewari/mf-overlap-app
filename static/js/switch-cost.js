/* OverlapIQ switch-cost calculator: UI wiring. All maths is in switch-cost-engine.js. Nothing is sent anywhere or stored. */
(function () {
  'use strict';
  var E = window.SwitchCost; if (!E) return;
  var $ = function (id) { return document.getElementById(id); };
  function track(n, p) { try { if (window.oiqTrack) window.oiqTrack(n, p || {}); } catch (e) { } }
  function inr(n) { n = Math.round(n); var s = Math.abs(n).toLocaleString('en-IN'); return (n < 0 ? '-' : '') + '₹' + s; }
  function pct(n) { return (Math.round(n * 100) / 100) + '%'; }
  function dstr(iso) { var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso); if (!m) return iso; var mn = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']; return +m[3] + ' ' + mn[+m[2] - 1] + ' ' + m[1]; }
  function ym(m) { if (m === null || m === undefined) return 'more than 60 years'; var y = Math.floor(m / 12), r = m % 12; if (m === 0) return 'straight away'; var a = []; if (y) a.push(y + (y === 1 ? ' year' : ' years')); if (r) a.push(r + (r === 1 ? ' month' : ' months')); return a.join(' ') ; }
  var IN = 'w-full border border-slate-200 rounded-lg px-3 py-2 text-sm bg-white';

  /* ---------- Section 1: lots ---------- */
  var rowsEl = $('scRows'), rowN = 0;
  function addRow(d, inv, val) {
    rowN++;
    var div = document.createElement('div');
    div.className = 'sc-row'; div.style.cssText = 'display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;align-items:end';
    div.innerHTML =
      '<div><label class="block text-xs text-slate-500 mb-1">Purchase date</label><input type="date" class="' + IN + ' sc-d" value="' + (d || '') + '"></div>' +
      '<div><label class="block text-xs text-slate-500 mb-1">Amount invested (₹)</label><input type="number" inputmode="decimal" min="0" class="' + IN + ' sc-i" value="' + (inv || '') + '" placeholder="100000"></div>' +
      '<div><label class="block text-xs text-slate-500 mb-1">Value today (₹)</label><input type="number" inputmode="decimal" min="0" class="' + IN + ' sc-v" value="' + (val || '') + '" placeholder="120000"></div>' +
      '<div><button type="button" class="sc-del w-full text-xs text-slate-500 hover:text-red-600 border border-slate-200 rounded-lg px-3 py-2 bg-white">Remove</button></div>';
    div.querySelector('.sc-del').onclick = function () { if (rowsEl.children.length > 1) div.remove(); else { div.querySelectorAll('input').forEach(function (i) { i.value = ''; }); } };
    rowsEl.appendChild(div);
  }
  function readLots() {
    return Array.prototype.map.call(rowsEl.querySelectorAll('.sc-row'), function (r) {
      return { date: r.querySelector('.sc-d').value, invested: r.querySelector('.sc-i').value, value: r.querySelector('.sc-v').value };
    });
  }
  function today() { var d = new Date(); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }

  var lastCost = null;
  function runSell() {
    var out = $('scSellOut'), lots = readLots();
    var opts = { saleDate: $('scSaleDate').value, sellAmount: parseFloat($('scSellAmt').value) || 0, exitLoadPct: parseFloat($('scLoadPct').value) || 0,
                 exitLoadDays: parseFloat($('scLoadDays').value) || 0, exemptionUsed: parseFloat($('scExUsed').value) || 0, surchargePct: parseFloat($('scSur').value) || 0 };
    var r = E.sellCost(lots, opts);
    out.classList.remove('hidden');
    if (!r.ok) { out.innerHTML = '<div class="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">' + r.errors.map(function (e) { return '<div>' + e + '</div>'; }).join('') + '</div>'; return; }
    lastCost = r.totalCost;
    var w = E.waitScenario(lots, opts);
    var h = '';
    h += '<div class="grid sm:grid-cols-3 gap-3">' +
      card('Tax if you sell on ' + dstr(opts.saleDate), inr(r.tax), 'includes ' + (opts.surchargePct ? opts.surchargePct + '% surcharge and ' : '') + '4% cess') +
      card('Exit load', inr(r.exitLoad), r.exitLoad ? 'taken off what you receive' : 'none entered') +
      card('You would receive about', inr(r.netProceeds), 'after tax and exit load, before any other charges') + '</div>';
    h += '<p class="mt-3 text-sm text-slate-600">Total cost of selling: <strong>' + inr(r.totalCost) + '</strong>' + (r.sold > 0 ? ' (' + pct(r.totalCost / r.sold * 100) + ' of ' + inr(r.sold) + ' sold)' : '') + '. ' + (r.partial ? 'Because you are selling part of the holding, the oldest units are treated as sold first (FIFO), which is how funds report it.' : '') + '</p>';
    h += '<div class="mt-4 overflow-x-auto"><table class="w-full text-sm border border-slate-200 rounded-xl overflow-hidden"><thead class="bg-slate-100 text-slate-700"><tr>' +
      ['Bought', 'Held', 'Counts as', 'Gain / loss', 'Turns long-term on'].map(function (t) { return '<th class="text-left px-3 py-2 font-semibold whitespace-nowrap">' + t + '</th>'; }).join('') + '</tr></thead><tbody>' +
      r.rows.map(function (x) {
        return '<tr class="border-t border-slate-200 bg-white"><td class="px-3 py-2 whitespace-nowrap">' + dstr(x.date) + (x.partial ? ' <span class="text-xs text-slate-500">(part)</span>' : '') + '</td><td class="px-3 py-2 whitespace-nowrap">' + x.daysHeld + ' days</td><td class="px-3 py-2">' +
          (x.term === 'long' ? 'Long-term' : 'Short-term') + '</td><td class="px-3 py-2 whitespace-nowrap">' + inr(x.gain) + '</td><td class="px-3 py-2 whitespace-nowrap">' + (x.turnsLong ? dstr(x.turnsLong) + ' <span class="text-xs text-slate-500">(in ' + x.daysToLong + ' days)</span>' : 'already') + '</td></tr>';
      }).join('') + '</tbody></table></div>';
    h += '<div class="mt-4 rounded-xl bg-slate-50 border border-slate-200 p-4 text-sm text-slate-700 space-y-1">' +
      '<div class="font-semibold text-slate-900">How the tax was worked out</div>' +
      '<div>Short-term gain taxed at 20%: ' + inr(r.stTaxable) + ' &rarr; ' + inr(r.stTaxable * 0.2) + '</div>' +
      '<div>Long-term gain above the free ₹1.25 lakh: ' + inr(r.ltTaxable) + ' at 12.5% &rarr; ' + inr(r.ltTaxable * 0.125) + '</div>' +
      '<div>Free long-term gain left this year before this sale: ' + inr(r.exemptionLeft) + '. ' + (r.exemptionStillUnused > 0 ? 'About ' + inr(r.exemptionStillUnused) + ' of it would still be unused after this sale.' : 'This sale uses all of it.') + '</div>' +
      (r.surcharge ? '<div>Surcharge: ' + inr(r.surcharge) + '</div>' : '') + '<div>Cess (4%): ' + inr(r.cess) + '</div></div>';
    if (w) {
      h += '<div class="mt-4 rounded-xl border border-indigo-200 bg-indigo-50 p-4 text-sm text-indigo-900"><div class="font-semibold">Same sale, later date</div>' +
        '<p class="mt-1">' + r.shortLots + (r.shortLots === 1 ? ' purchase is' : ' purchases are') + ' still short-term. If every purchase had crossed 12 months by <strong>' + dstr(w.date) + '</strong> (' + w.daysFromSale + ' days from the sale date you entered) and values were unchanged, the same sale would cost <strong>' + inr(w.cost) + '</strong> instead of ' + inr(r.totalCost) + ', a difference of <strong>' + inr(w.saving) + '</strong>.</p>' +
        '<p class="mt-1 text-xs text-indigo-700">This only compares tax rules at today\'s values. Fund values will move in that time, in either direction, and that can be bigger than the tax difference. It is not a suggestion to wait or to sell.</p></div>';
    }
    out.innerHTML = h;
    $('scUseCost').disabled = false;
    track('switch_cost_calculated', { lots: r.rows.length, short_lots: r.shortLots, has_exit_load: r.exitLoad > 0, partial: !!r.partial, has_loss: r.totalGain < 0, wait_shown: !!w });
  }
  function card(t, big, small) { return '<div class="rounded-xl bg-white border border-slate-200 p-4"><div class="text-xs text-slate-500">' + t + '</div><div class="text-2xl font-extrabold text-slate-900 mt-1">' + big + '</div><div class="text-xs text-slate-500 mt-1">' + small + '</div></div>'; }

  /* ---------- Section 2: regular to direct ---------- */
  function runBE() {
    var out = $('scBeOut'); out.classList.remove('hidden');
    var r = E.breakeven({ value: $('beVal').value, cost: $('beCost').value, regTER: $('beReg').value, dirTER: $('beDir').value, grossReturn: $('beRet').value });
    if (!r.ok) { out.innerHTML = '<div class="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">' + r.error + '</div>'; return; }
    var h = '<div class="grid sm:grid-cols-3 gap-3">' +
      card('Lower yearly expenses', inr(r.yearlySaving), 'in the first year, on today\'s value') +
      card('Cost of switching', inr(r.cost), r.cost ? 'tax and exit load you entered' : 'none entered') +
      card('Costs and savings even out in', ym(r.breakevenMonths), 'at ' + pct(r.grossReturn) + ' a year before expenses (your assumption)') + '</div>';
    h += '<p class="mt-3 text-sm text-slate-600">A simple division (cost &divide; first-year saving) gives ' + (Math.round(r.simplePaybackYears * 10) / 10) + ' years. The growth-based figure above is a little longer because the money spent on switching would also have kept growing.</p>';
    h += '<div class="mt-4 overflow-x-auto"><table class="w-full text-sm border border-slate-200 rounded-xl overflow-hidden"><thead class="bg-slate-100 text-slate-700"><tr>' +
      ['After', 'Stay in regular', 'Switch to direct', 'Difference'].map(function (t) { return '<th class="text-left px-3 py-2 font-semibold whitespace-nowrap">' + t + '</th>'; }).join('') + '</tr></thead><tbody>' +
      r.table.map(function (x) { return '<tr class="border-t border-slate-200 bg-white"><td class="px-3 py-2">' + x.years + ' yr</td><td class="px-3 py-2 whitespace-nowrap">' + inr(x.stay) + '</td><td class="px-3 py-2 whitespace-nowrap">' + inr(x.sw) + '</td><td class="px-3 py-2 whitespace-nowrap">' + inr(x.gap) + '</td></tr>'; }).join('') + '</tbody></table></div>';
    h += '<div class="mt-4 rounded-xl bg-slate-50 border border-slate-200 p-4 text-sm text-slate-700 space-y-1"><div class="font-semibold text-slate-900">What this assumes</div>' +
      '<div>Both plans hold exactly the same companies, so the only difference is the yearly expense ratio. Real funds also differ in what they buy, so this does not predict which plan will do better.</div>' +
      '<div>The return is a made-up number you chose, not a forecast. Change it to see how little the break-even moves: the cost side is fixed, and the saving scales with the amount invested.</div>' +
      '<div>Tax on a future sale is not counted on either side. Switching has already taxed the gain so far and restarts your purchase date and cost at today\'s value, so the 12-month clock starts again.</div>' +
      '<div>Some regular plans pay a distributor for advice or service. Whether that is worth the cost to you is your call; this page only counts the money.</div></div>';
    out.innerHTML = h;
    var b = r.breakevenMonths; var bucket = b === null ? 'never' : b === 0 ? '0' : b <= 12 ? '1y' : b <= 36 ? '1-3y' : b <= 60 ? '3-5y' : '5y+';
    track('switch_breakeven_calculated', { breakeven_bucket: bucket, has_cost: r.cost > 0 });
  }

  /* ---------- Section 3: rebalancing ---------- */
  function runRB() {
    var out = $('rbOut'); out.classList.remove('hidden');
    var base = { equity: $('rbEq').value, other: $('rbOt').value, targetPct: $('rbTarget').value, equityReturn: $('rbRe').value, otherReturn: $('rbRo').value,
                 gainSharePct: $('rbGain').value, term: $('rbTerm').value, exemptionUsed: $('scExUsed').value, surchargePct: $('scSur').value };
    var one = {}; for (var k in base) one[k] = base[k]; one.bandPts = $('rbBand').value;
    var r = E.rebalance(one);
    if (!r.ok) { out.innerHTML = '<div class="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">' + r.error + '</div>'; return; }
    var h = '<div class="grid sm:grid-cols-3 gap-3">' +
      card('Equity share now', pct(r.currentPct), 'target ' + pct(r.targetPct)) +
      card(r.side === 'on' ? 'Already at target' : (r.side === 'over' ? 'Equity above target by' : 'Equity below target by'), r.side === 'on' ? '—' : inr(Math.abs(r.move)), r.side === 'on' ? 'nothing needs to move' : 'amount that would have to move to be exactly on target') +
      card(r.sell ? 'Tax if you sell that equity' : 'Tax on adding money', r.sell ? inr(r.sell.tax) : '₹0', r.sell ? 'on ' + inr(r.sell.gain) + ' of gain (' + (r.sell.term === 'long' ? 'long-term' : 'short-term') + ')' : 'no sale involved') + '</div>';
    if (r.newMoney) {
      h += '<div class="mt-4 rounded-xl border border-indigo-200 bg-indigo-50 p-4 text-sm text-indigo-900"><div class="font-semibold">Without selling anything</div><p class="mt-1">Adding about <strong>' + inr(r.newMoney.amount) + '</strong> to ' + (r.newMoney.bucket === 'equity' ? 'the equity side' : 'everything else') + ' (and nothing to the other side) would bring the mix back to ' + pct(r.targetPct) + ' equity. No sale means no tax.</p>' +
        (r.side === 'under' ? '<p class="mt-1 text-xs text-indigo-700">The other way to restore the mix is to sell from the other bucket. That is taxed at your income-tax slab rate for debt funds and differently for other assets, which this page does not work out.</p>' : '') + '</div>';
    }
    // frequency table across drift limits
    var rows = [2, 5, 10].map(function (b) { var q = {}; for (var k in base) q[k] = base[k]; q.bandPts = b; return { b: b, r: E.rebalance(q) }; });
    h += '<div class="mt-4 text-sm font-semibold text-slate-900">How often a drift limit would be crossed</div><p class="text-xs text-slate-500">Starting exactly on target, at the returns you assumed, with no new money.</p>' +
      '<div class="mt-2 overflow-x-auto"><table class="w-full text-sm border border-slate-200 rounded-xl overflow-hidden"><thead class="bg-slate-100 text-slate-700"><tr>' +
      ['Drift limit', 'First reached after', 'Resets in 10 years', 'Sold each reset', 'Tax each reset', 'Tax a year'].map(function (t) { return '<th class="text-left px-3 py-2 font-semibold whitespace-nowrap">' + t + '</th>'; }).join('') + '</tr></thead><tbody>' +
      rows.map(function (x) {
        var d = x.r.ok ? x.r.drift : null;
        if (!d || d.monthsToBand === null) return '<tr class="border-t border-slate-200 bg-white"><td class="px-3 py-2">' + x.b + ' points</td><td class="px-3 py-2" colspan="5">Not reached at these returns</td></tr>';
        return '<tr class="border-t border-slate-200 bg-white"><td class="px-3 py-2 whitespace-nowrap">' + x.b + ' points</td><td class="px-3 py-2 whitespace-nowrap">' + ym(d.monthsToBand) + '</td><td class="px-3 py-2">' + (Math.round(d.resetsIn10Years * 10) / 10) + '</td><td class="px-3 py-2 whitespace-nowrap">' + (d.perResetSold ? inr(d.perResetSold) : '—') + '</td><td class="px-3 py-2 whitespace-nowrap">' + (d.perResetTax !== undefined ? inr(d.perResetTax) : '—') + '</td><td class="px-3 py-2 whitespace-nowrap">' + (d.taxPerYear !== undefined ? inr(d.taxPerYear) : '—') + '</td></tr>';
      }).join('') + '</tbody></table></div>';
    h += '<div class="mt-4 rounded-xl bg-slate-50 border border-slate-200 p-4 text-sm text-slate-700 space-y-1"><div class="font-semibold text-slate-900">What this assumes</div>' +
      '<div>Both returns are numbers you chose, not forecasts, and real markets do not move in a straight line, so real drift is lumpier. Change the returns and the table moves a lot: that is the point of showing it.</div>' +
      '<div>Tax figures treat the sold amount as one lot with the gain share you entered, at the term you picked, on the portfolio as it stands today. Each reset is assumed to have the free amount from section 1 available, which holds when resets are more than a year apart. They ignore tax on the other bucket and exit load.</div>' +
      '<div>Resetting more often costs more tax if each reset is a sale. Resetting less often lets the mix wander further from your target. Which trade-off suits you is your call; this page does not recommend a frequency.</div></div>';
    out.innerHTML = h;
    var first = rows[1].r.ok && rows[1].r.drift ? rows[1].r.drift.monthsToBand : null;
    track('rebalance_calculated', { side: r.side, drift_bucket: first === null ? 'none' : first <= 12 ? '1y' : first <= 36 ? '1-3y' : first <= 60 ? '3-5y' : '5y+', term: base.term });
  }

  /* ---------- wiring ---------- */
  $('scSaleDate').value = today();
  addRow();
  $('scAdd').onclick = function () { addRow(); };

  /* ---------- SIP helper: one row per monthly instalment, value split by one steady growth rate ---------- */
  function iso(d) { return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  function sipDates(from, to) {
    var f = new Date(from + 'T00:00:00'), t = new Date(to + 'T00:00:00'), out = [], k = 0, day = f.getDate();
    while (k < 600) {
      var y = f.getFullYear(), m = f.getMonth() + k, last = new Date(y, m + 1, 0).getDate(), d = new Date(y, m, Math.min(day, last));
      if (d > t) break; out.push(d); k++;
    }
    return out;
  }
  function sipSplit(dates, amt, val, asOf) {
    var yrs = dates.map(function (d) { return Math.max(0, (asOf - d) / 31557600000); });
    function tot(g) { var s = 0; for (var i = 0; i < yrs.length; i++) s += amt * Math.exp(g * yrs[i]); return s; }
    var lo = -3, hi = 3, i; if (val <= tot(lo)) return null;
    for (i = 0; i < 80; i++) { var mid = (lo + hi) / 2; if (tot(mid) < val) lo = mid; else hi = mid; }
    var g = (lo + hi) / 2; return { g: g, values: yrs.map(function (y) { return amt * Math.exp(g * y); }) };
  }
  $('sipAdd').onclick = function () {
    var msg = $('sipMsg'), amt = parseFloat($('sipAmt').value), val = parseFloat($('sipVal').value), from = $('sipFrom').value, now = new Date(), to = $('sipTo').value || iso(now);
    function bad(t) { msg.style.color = '#b45309'; msg.textContent = t; }
    if (!(amt > 0)) return bad('Enter the amount you invest each month.');
    if (!from) return bad('Enter the date of the first instalment.');
    if (!(val > 0)) return bad('Enter what this SIP is worth today.');
    if (to > iso(now)) to = iso(now);
    if (to < from) return bad('The last instalment date cannot be before the first.');
    var ds = sipDates(from, to);
    if (!ds.length) return bad('No instalments fall between those dates.');
    if (ds.length > 360) return bad('That is more than 360 instalments. Please enter a shorter period.');
    var sp = sipSplit(ds, amt, val, now);
    if (!sp) return bad('The value you entered is too low for these instalments. Please check the amount and dates.');
    var first = rowsEl.querySelectorAll('.sc-row'); if (first.length === 1 && !first[0].querySelector('.sc-d').value && !first[0].querySelector('.sc-i').value && !first[0].querySelector('.sc-v').value) rowsEl.innerHTML = '';
    ds.forEach(function (d, i) { addRow(iso(d), String(amt), String(Math.round(sp.values[i]))); });
    var rate = (Math.exp(sp.g) - 1) * 100;
    msg.style.color = '#334155'; msg.textContent = ds.length + ' instalments added below (about ' + rate.toFixed(1) + '% a year steady growth assumed to split the value). Now fill in the sale details and press the button.';
    track('switch_sip_added', { instalments: ds.length });
  };
  $('scRun').onclick = runSell;
  $('beRun').onclick = runBE;
  $('rbRun').onclick = runRB;
  $('scUseCost').disabled = true;
  $('scUseCost').onclick = function () { if (lastCost !== null) { $('beCost').value = Math.round(lastCost); } };
  $('scUseVal').onclick = function () { var v = 0; readLots().forEach(function (l) { v += +l.value || 0; }); if (v) $('beVal').value = Math.round(v); };
  $('scClear').onclick = function () { rowsEl.innerHTML = ''; addRow(); ['scSellAmt', 'scLoadPct', 'scLoadDays', 'scExUsed'].forEach(function (i) { $(i).value = ''; }); $('scSellOut').classList.add('hidden'); $('scBeClear') && 0; };
})();
