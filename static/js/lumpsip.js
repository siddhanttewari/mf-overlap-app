/* OverlapIQ lump sum vs SIP back-tester: screen wiring. Maths in lumpsip-engine.js, history in index-data.js. Nothing is sent or stored. */
(function () {
  'use strict';
  var L = window.LumpSip, D = window.OIQ_INDEX_DATA, $ = function (id) { return document.getElementById(id); };
  function track(n, p) { try { if (window.oiqTrack) window.oiqTrack(n, p || {}); } catch (e) { } }
  function inr(n) { n = Math.round(n); return (n < 0 ? '-' : '') + '₹' + Math.abs(n).toLocaleString('en-IN'); }
  function pc(x, d) { d = d === undefined ? 1 : d; return (x >= 0 ? '' : '-') + Math.abs(x * 100).toFixed(d) + '%'; }
  function pc0(x) { return Math.round(x) + '%'; }
  var MN = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  function ymTxt(ym) { var p = ym.split('-'); return MN[+p[1] - 1] + ' ' + p[0]; }
  function card(t, big, small) { return '<div class="rounded-xl bg-white border border-slate-200 p-4"><div class="text-xs text-slate-500">' + t + '</div><div class="text-2xl font-extrabold text-slate-900 mt-1">' + big + '</div><div class="text-xs text-slate-500 mt-1">' + small + '</div></div>'; }
  function warn(m) { return '<div class="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">' + m + '</div>'; }
  if (!L || !D || !D.series) { var o = $('lsOut'); if (o) { o.classList.remove('hidden'); o.innerHTML = warn('The index history file did not load. Please refresh the page.'); } return; }

  var keys = Object.keys(D.series), sel = $('lsIndex');
  keys.forEach(function (k) { var o = document.createElement('option'); o.value = k; o.textContent = D.series[k].name + (D.series[k].segment ? ' \u2013 ' + D.series[k].segment : ''); sel.appendChild(o); });
  function cur() { return D.series[sel.value]; }
  function bounds() { var P = L.prep(cur(), 0); return { first: L.idxYm(P.first), last: L.idxYm(P.last) }; }
  function syncDates() {
    var b = bounds(), s = $('lsStart'), e = $('lsEnd'); s.min = e.min = b.first; s.max = e.max = b.last;
    if (!e.value || e.value > b.last) e.value = b.last;
    if (!s.value || s.value < b.first) { var i = Math.max(L.ymIdx(b.first), L.ymIdx(b.last) - 60); s.value = L.idxYm(i); }
    $('lsDivRow').style.display = cur().type === 'price' ? '' : 'none';
    var c = cur(), note = 'Data: ' + c.name + ', ' + ymTxt(b.first) + ' to ' + ymTxt(b.last) + ', one value per month (first trading day).';
    if (c.bench) note += ' Commonly used to compare: ' + c.bench + '.';
    if (c.backfilled) note += ' NSE launched this index after 2010, so its earlier history is back-calculated by NSE, not live.';
    $('lsDataNote').textContent = note;
  }
  sel.onchange = function () { syncDates(); track('lumpsip_index_changed', { index: sel.value }); }; syncDates();

  function chart(r) {
    var W = 720, H = 260, pl = 56, pr = 12, pt = 12, pb = 28, n = r.lumpPath.length;
    var all = r.lumpPath.concat(r.spreadPath, r.investedPath), mx = Math.max.apply(null, all) * 1.05, mn = Math.min.apply(null, all) * 0.95;
    function X(i) { return pl + (W - pl - pr) * i / (n - 1); } function Y(v) { return pt + (H - pt - pb) * (1 - (v - mn) / (mx - mn)); }
    function line(a, col, dash) { return '<polyline fill="none" stroke="' + col + '" stroke-width="2"' + (dash ? ' stroke-dasharray="5 4"' : '') + ' points="' + a.map(function (v, i) { return X(i).toFixed(1) + ',' + Y(v).toFixed(1); }).join(' ') + '"/>'; }
    var g = '', t; for (t = 0; t <= 4; t++) { var v = mn + (mx - mn) * t / 4; g += '<line x1="' + pl + '" x2="' + (W - pr) + '" y1="' + Y(v).toFixed(1) + '" y2="' + Y(v).toFixed(1) + '" stroke="#e2e8f0"/><text x="' + (pl - 6) + '" y="' + (Y(v) + 4).toFixed(1) + '" text-anchor="end" font-size="11" fill="#64748b">' + (v >= 1e7 ? (v / 1e7).toFixed(1) + 'Cr' : v >= 1e5 ? (v / 1e5).toFixed(1) + 'L' : Math.round(v / 1000) + 'k') + '</text>'; }
    var step = Math.max(1, Math.round(n / 5)), xl = ''; for (t = 0; t < n; t += step) xl += '<text x="' + X(t).toFixed(1) + '" y="' + (H - 8) + '" text-anchor="middle" font-size="11" fill="#64748b">' + ymTxt(L.idxYm(L.ymIdx(r.start) + t)) + '</text>';
    return '<svg viewBox="0 0 ' + W + ' ' + H + '" class="w-full" role="img" aria-label="Value of lump sum and staggered investing over time">' + g + xl + line(r.investedPath, '#94a3b8', true) + line(r.spreadPath, '#a855f7') + line(r.lumpPath, '#4f46e5') + '</svg>' +
      '<div class="flex flex-wrap gap-4 text-xs text-slate-600 mt-1"><span><b style="color:#4f46e5">&#9632;</b> All at once</span><span><b style="color:#a855f7">&#9632;</b> Spread over ' + r.spreadMonths + ' month' + (r.spreadMonths > 1 ? 's' : '') + '</span><span><b style="color:#94a3b8">&#9632;</b> Money put in so far (spread plan)</span></div>';
  }

  function per(r, fin, cg) { return r.months < 12 ? pc(fin / r.total - 1) + ' in total (too short to annualise)' : pc(cg) + ' a year'; }
  function opts() { return { start: $('lsStart').value, end: $('lsEnd').value, total: parseFloat($('lsAmt').value), spreadMonths: parseInt($('lsSpread').value, 10), cashRate: parseFloat($('lsCash').value) || 0, addDivPct: parseFloat($('lsDiv').value) || 0 }; }

  function run() {
    var out = $('lsOut'), s = cur(), o = opts(); out.classList.remove('hidden');
    var r = L.backtest(s, o);
    if (!r.ok) { out.innerHTML = warn(r.errors.join('<br>')); return; }
    var yrs = r.months / 12, diff = r.lumpFinal - r.spreadFinal, lumpWon = diff > 0;
    var h = '<h3 class="text-base font-bold text-slate-900">Your test: ' + ymTxt(r.start) + ' to ' + ymTxt(r.end) + ' (' + (Math.round(yrs * 10) / 10) + ' years)</h3>';
    h += '<div class="grid sm:grid-cols-3 gap-3 mt-3">' + card('All at once', inr(r.lumpFinal), per(r, r.lumpFinal, r.lumpCagr)) + card('Spread over ' + r.spreadMonths + ' month' + (r.spreadMonths > 1 ? 's' : ''), inr(r.spreadFinal), per(r, r.spreadFinal, r.spreadCagr)) +
      card('Difference', inr(Math.abs(diff)), (Math.abs(diff) < 1 ? 'no difference' : (lumpWon ? 'all at once finished ahead' : 'spreading finished ahead'))) + '</div>';
    h += '<div class="mt-4">' + chart(r) + '</div>';
    h += '<p class="mt-3 text-sm text-slate-600">Worst fall on the way for the all-at-once plan: <strong>' + pc(r.worstDrop, 0) + '</strong> from its own peak. This is one start date. The sections below test every start date, which tells you far more than one run.</p>';
    out.innerHTML = h;
    var years = Math.min(10, Math.max(3, Math.round(yrs)));
    allDates(years); timingBox(o);
    track('lumpsip_backtest', { index: sel.value, spread: r.spreadMonths, years: Math.round(yrs), lump_ahead: lumpWon });
  }

  var HOR = [3, 5, 7, 10];
  function allDates(yrs) {
    var box = $('lsRoll'); box.classList.remove('hidden');
    var cb = $('lsHor'); if (!cb.options.length) { HOR.forEach(function (y) { var o = document.createElement('option'); o.value = y; o.textContent = y + ' years'; cb.appendChild(o); }); }
    var hy = HOR.indexOf(yrs) >= 0 ? yrs : 5; if (!cb.dataset.set) { cb.value = hy; cb.dataset.set = 1; }
    var o = opts(), q = L.rolling(cur(), { horizonMonths: parseInt(cb.value, 10) * 12, spreadMonths: o.spreadMonths, cashRate: o.cashRate, addDivPct: o.addDivPct }), out = $('lsRollOut');
    if (!q.all) { out.innerHTML = warn('Not enough history for a ' + cb.value + '-year test in this index. Try a shorter horizon.'); return; }
    var a = q.all, h = '<div class="grid sm:grid-cols-3 gap-3">' +
      card('All at once finished ahead', pc0(a.lumpAheadPct), 'of ' + a.n + ' start months, each held ' + cb.value + ' years') +
      card('Middle gain, all at once', pc(a.medLump, 0), 'worst ' + pc(a.worstLump, 0) + ', best ' + pc(a.bestLump, 0)) +
      card('Middle gain, spread ' + q.spreadMonths + ' months', pc(a.medSpread, 0), 'worst ' + pc(a.worstSpread, 0) + ', best ' + pc(a.bestSpread, 0)) + '</div>';
    function row(lab, st, note) {
      if (!st || st.n < 3) return '<tr class="border-t border-slate-200 bg-white"><td class="px-3 py-2">' + lab + '</td><td class="px-3 py-2 text-slate-500" colspan="6">Too few start months to say (' + (st ? st.n : 0) + ')</td></tr>';
      return '<tr class="border-t border-slate-200 bg-white"><td class="px-3 py-2"><div class="font-medium text-slate-900">' + lab + '</div><div class="text-xs text-slate-500">' + note + '</div></td><td class="px-3 py-2">' + st.n + '</td><td class="px-3 py-2 whitespace-nowrap font-semibold">' + pc0(st.lumpAheadPct) + '</td><td class="px-3 py-2 whitespace-nowrap">' + pc(st.medLump, 0) + ' / ' + pc(st.medSpread, 0) + '</td><td class="px-3 py-2 whitespace-nowrap">' + pc(st.worstLump, 0) + ' / ' + pc(st.worstSpread, 0) + '</td><td class="px-3 py-2 whitespace-nowrap">' + pc0(st.lossLumpPct) + ' / ' + pc0(st.lossSpreadPct) + '</td></tr>';
    }
    h += '<div class="mt-5 text-sm font-semibold text-slate-900">Does the starting situation change the answer?</div><p class="text-xs text-slate-500">Every month from the start of the data is tried as a start date, held for ' + cb.value + ' years. Cells show all at once / spread. Start months overlap, so treat these as patterns, not guarantees.</p>' +
      '<div class="mt-2 overflow-x-auto"><table class="w-full text-sm border border-slate-200 rounded-xl overflow-hidden"><thead class="bg-slate-100 text-slate-700"><tr>' + ['Situation at the start', 'Months', 'All at once ahead', 'Middle gain', 'Worst gain', 'Ended in a loss'].map(function (t) { return '<th class="text-left px-3 py-2 font-semibold whitespace-nowrap">' + t + '</th>'; }).join('') + '</tr></thead><tbody>' +
      row('Any month', q.all, 'every start date') + row('At or near an all-time high', q.atHigh, 'within 2% of the highest level so far') + row('After a big fall', q.afterFall, '15% or more below the previous high') +
      row('Market rose in the next 12 months', q.marketRose, 'known only afterwards') + row('Market fell in the next 12 months', q.marketFell, 'known only afterwards') +
      row('A 10%+ dip came after you started', q.dipBeforeRise, 'at some point during the holding period') + row('No 10% dip after you started', q.noDip, 'smooth ride') + '</tbody></table></div>';
    h += insights(q);
    out.innerHTML = h;
  }

  function insights(q) {
    var L1 = [], a = q.all, hi = q.atHigh, ff = q.afterFall, up = q.marketRose, dn = q.marketFell;
    L1.push('Across all start months, putting everything in at once finished ahead in <strong>' + pc0(a.lumpAheadPct) + '</strong> of cases. ' + (a.lumpAheadPct >= 50 ? 'When markets rise more often than they fall, money invested earlier has more time to grow. Spreading finished ahead when the market fell or went sideways soon after the start.' : 'In this period spreading finished ahead more often, which happens when markets fall or go sideways soon after many of the start dates.'));
    if (up && dn && up.n > 3 && dn.n > 3) L1.push('When the market <strong>rose</strong> in the 12 months after the start, all at once was ahead in ' + pc0(up.lumpAheadPct) + ' of cases. When it <strong>fell</strong>, all at once was ahead in ' + pc0(dn.lumpAheadPct) + '. You cannot know in advance which you will get. That is the whole trade-off.');
    if (hi && hi.n > 3) L1.push('Starting at or near a high: all at once was ahead ' + pc0(hi.lumpAheadPct) + ' of the time, with a worst result of ' + pc(hi.worstLump, 0) + ' against ' + pc(hi.worstSpread, 0) + ' for spreading. Being at a high does not by itself tell you a fall is coming. Look at the worst-gain figures to see the downside in this data.');
    if (ff && ff.n > 3) L1.push('Starting after a fall of 15% or more: all at once was ahead ' + pc0(ff.lumpAheadPct) + ' of the time. ');
    return '<div class="mt-4 rounded-xl border border-indigo-200 bg-indigo-50 p-4 text-sm text-indigo-900"><div class="font-semibold">What the history says</div><ul class="list-disc pl-5 mt-1 space-y-1">' + L1.map(function (x) { return '<li>' + x + '</li>'; }).join('') + '</ul></div>';
  }

  function timingBox(o) {
    var t = L.timing(cur(), { start: o.start, end: o.end, windowMonths: 12, addDivPct: o.addDivPct }), box = $('lsTime'); if (!t) { box.classList.add('hidden'); return; }
    box.classList.remove('hidden');
    var f = t.first.mult, b = t.best.mult, w = t.worst.mult, tot = o.total;
    box.innerHTML = '<h3 class="text-base font-bold text-slate-900">Can you time it? What the first year of your test shows</h3><p class="text-sm text-slate-600 mt-1">Suppose you had put the whole ' + inr(tot) + ' in on any one month during the first 12 months of your test and held to the same end date.</p>' +
      '<div class="grid sm:grid-cols-3 gap-3 mt-3">' + card('Best month to have started', inr(tot * b), ymTxt(t.best.ym)) + card('Your start month', inr(tot * f), ymTxt(t.first.ym)) + card('Worst month to have started', inr(tot * w), ymTxt(t.worst.ym)) + '</div>' +
      '<p class="text-sm text-slate-600 mt-3">' + (b - f > 1e-9 ? 'Perfect timing would have added ' + inr(tot * (b - f)) + ' against your start month' : 'Your start month happened to be the best of the twelve') + ', and the worst timing would have cost ' + inr(tot * (f - w)) + (f - w > 1e-9 ? '' : ' (your start month was also the worst)') + '. Nobody knows in advance which month is which. The best and worst months are only visible afterwards, which is why the sections above compare plans that need no forecast.</p>';
  }

  $('lsRun').onclick = run;
  $('lsHor').onchange = function () { var o = opts(); var q = parseInt($('lsHor').value, 10); allDates(q); track('lumpsip_horizon_changed', { years: q }); };
})();
