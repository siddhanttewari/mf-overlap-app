/* OverlapIQ switch-cost engine. Pure functions, no DOM, no network. Runs in the browser and in node (tests).
 * Facts only: tax and exit load arithmetic for equity-oriented mutual funds. Never says what the user should do.
 * Rules (verified 8 Dec 2026, tax year 2026-27): equity-oriented MF held 12 months or less: short-term gain taxed at 20%.
 * Held more than 12 months: long-term gain taxed at 12.5% on gains above Rs 1.25 lakh a year. Plus surcharge (user picks) and 4% cess. */
(function (root) {
  'use strict';
  var RULES = { stcgRate: 0.20, ltcgRate: 0.125, exemption: 125000, cess: 0.04, longMonths: 12, asOf: '2026-12-08' };

  function parseDate(s) { // 'YYYY-MM-DD' -> UTC ms, or NaN
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || ''); if (!m) return NaN;
    var t = Date.UTC(+m[1], +m[2] - 1, +m[3]);
    var d = new Date(t); return (d.getUTCMonth() === +m[2] - 1) ? t : NaN;
  }
  function fmtDate(t) { var d = new Date(t); return d.getUTCFullYear() + '-' + ('0' + (d.getUTCMonth() + 1)).slice(-2) + '-' + ('0' + d.getUTCDate()).slice(-2); }
  function addMonths(t, n) {
    var d = new Date(t), y = d.getUTCFullYear(), mo = d.getUTCMonth() + n, day = d.getUTCDate();
    var ty = y + Math.floor(mo / 12), tm = ((mo % 12) + 12) % 12;
    var last = new Date(Date.UTC(ty, tm + 1, 0)).getUTCDate();
    return Date.UTC(ty, tm, Math.min(day, last));
  }
  var DAY = 86400000;
  function daysBetween(a, b) { return Math.round((b - a) / DAY); }
  /* A holding is long-term only if sold MORE than 12 months after purchase: sale date must be after the 12-month anniversary. */
  function isLong(buy, sell) { return sell > addMonths(buy, RULES.longMonths); }
  function turnsLongOn(buy) { return addMonths(buy, RULES.longMonths) + DAY; }

  /* lots: [{date, invested, value}] ; opts: {saleDate, sellAmount (optional, FIFO), exitLoadPct, exitLoadDays, exemptionUsed, surchargePct} */
  function sellCost(lots, opts) {
    opts = opts || {};
    var sale = parseDate(opts.saleDate), errs = [];
    if (isNaN(sale)) errs.push('Sale date is not valid.');
    var clean = [];
    (lots || []).forEach(function (l, i) {
      var d = parseDate(l.date), inv = +l.invested, val = +l.value;
      if (isNaN(d) || !(inv > 0) || !(val >= 0)) { if (l.date || l.invested || l.value) errs.push('Row ' + (i + 1) + ' is incomplete.'); return; }
      if (!isNaN(sale) && d > sale) { errs.push('Row ' + (i + 1) + ': purchase date is after the sale date.'); return; }
      clean.push({ date: d, invested: inv, value: val });
    });
    if (!clean.length && !errs.length) errs.push('Add at least one purchase.');
    if (errs.length) return { ok: false, errors: errs };
    clean.sort(function (a, b) { return a.date - b.date; }); // FIFO: oldest units are redeemed first
    var totalValue = clean.reduce(function (s, l) { return s + l.value; }, 0);
    var want = (opts.sellAmount > 0 && opts.sellAmount < totalValue) ? +opts.sellAmount : totalValue;
    var left = want, used = [];
    clean.forEach(function (l) {
      if (left <= 0) return;
      var take = Math.min(l.value, left), frac = l.value > 0 ? take / l.value : 0;
      used.push({ date: l.date, invested: l.invested * frac, value: take, fraction: frac });
      left -= take;
    });
    var loadPct = Math.max(0, +opts.exitLoadPct || 0) / 100, loadDays = Math.max(0, +opts.exitLoadDays || 0);
    var rows = used.map(function (l) {
      var held = daysBetween(l.date, sale), long = isLong(l.date, sale);
      var load = (loadPct > 0 && held < loadDays) ? l.value * loadPct : 0;
      var gain = l.value - load - l.invested; // exit load is deducted from what you receive, so it lowers the gain
      return { date: fmtDate(l.date), daysHeld: held, term: long ? 'long' : 'short', invested: l.invested, value: l.value, exitLoad: load,
               gain: gain, turnsLong: long ? null : fmtDate(turnsLongOn(l.date)), daysToLong: long ? 0 : daysBetween(sale, turnsLongOn(l.date)), partial: l.fraction < 0.9999 };
    });
    var S = 0, L = 0, load = 0, val = 0, inv = 0;
    rows.forEach(function (r) { if (r.term === 'short') S += r.gain; else L += r.gain; load += r.exitLoad; val += r.value; inv += r.invested; });
    // Set-off: a short-term loss can reduce long-term gains, and a long-term loss can reduce short-term gains.
    var S2 = S, L2 = L;
    if (S2 < 0 && L2 > 0) { var a = Math.min(-S2, L2); L2 -= a; S2 += a; }
    else if (L2 < 0 && S2 > 0) { var b = Math.min(-L2, S2); S2 -= b; L2 += b; }
    var exemptionLeft = Math.max(0, RULES.exemption - Math.max(0, +opts.exemptionUsed || 0));
    var stTaxable = Math.max(0, S2), ltPositive = Math.max(0, L2), ltTaxable = Math.max(0, ltPositive - exemptionLeft);
    var base = stTaxable * RULES.stcgRate + ltTaxable * RULES.ltcgRate;
    var sur = base * (Math.max(0, +opts.surchargePct || 0) / 100);
    var cess = (base + sur) * RULES.cess;
    var tax = base + sur + cess;
    return { ok: true, rows: rows, partial: want < totalValue - 0.5, sold: val, invested: inv, totalGain: S + L,
      shortGain: S, longGain: L, stTaxable: stTaxable, ltTaxable: ltTaxable, exemptionLeft: exemptionLeft,
      exemptionStillUnused: Math.max(0, exemptionLeft - ltPositive), taxBase: base, surcharge: sur, cess: cess, tax: tax, exitLoad: load,
      totalCost: tax + load, netProceeds: val - load - tax, shortLots: rows.filter(function (r) { return r.term === 'short'; }).length };
  }

  /* What the same sale would cost if every lot had already turned long-term, at unchanged values (a comparison, not a forecast). */
  function waitScenario(lots, opts) {
    var base = sellCost(lots, opts); if (!base.ok || !base.shortLots) return null;
    var latest = 0; base.rows.forEach(function (r) { if (r.turnsLong) { var t = parseDate(r.turnsLong); if (t > latest) latest = t; } });
    var o2 = {}; for (var k in opts) o2[k] = opts[k]; o2.saleDate = fmtDate(latest);
    var later = sellCost(lots, o2); if (!later.ok) return null;
    return { date: o2.saleDate, daysFromSale: daysBetween(parseDate(opts.saleDate), latest), cost: later.totalCost, tax: later.tax, exitLoad: later.exitLoad, saving: base.totalCost - later.totalCost };
  }

  /* Regular -> direct: cost of switching versus the lower yearly expenses, under one stated return assumption.
   * Both plans hold the same portfolio, so the only difference is the expense ratio. value = what is switched today. */
  function breakeven(p) {
    var value = +p.value, cost = +p.cost || 0, reg = +p.regTER, dir = +p.dirTER, g = (p.grossReturn === undefined || p.grossReturn === '') ? 10 : +p.grossReturn;
    var basisStay = +p.basisStay || 0; // amount originally invested (cost basis if you stay)
    if (!(value > 0) || isNaN(reg) || isNaN(dir)) return { ok: false, error: 'Enter the current value and both expense ratios.' };
    if (!(reg > dir)) return { ok: false, error: 'The regular plan expense ratio should be higher than the direct plan one.' };
    if (cost >= value) return { ok: false, error: 'The cost of switching is as large as the holding itself.' };
    var yearlySaving = value * (reg - dir) / 100;
    var rs = (1 + (g - reg) / 100), rd = (1 + (g - dir) / 100);
    var startDirect = value - cost;
    var exitRate = RULES.ltcgRate * (1 + RULES.cess);
    function stay(t, afterTax) { var v = value * Math.pow(rs, t); return afterTax ? v - exitRate * Math.max(0, v - basisStay) : v; }
    function sw(t, afterTax) { var v = startDirect * Math.pow(rd, t); return afterTax ? v - exitRate * Math.max(0, v - startDirect) : v; }
    function solve(afterTax) { for (var m = 0; m <= 12 * 60; m++) { var t = m / 12; if (sw(t, afterTax) >= stay(t, afterTax)) return m; } return null; }
    var years = [1, 3, 5, 10, 15, 20].map(function (y) {
      return { years: y, stay: stay(y, false), sw: sw(y, false), gap: sw(y, false) - stay(y, false), stayNet: stay(y, true), swNet: sw(y, true), gapNet: sw(y, true) - stay(y, true) };
    });
    return { ok: true, cost: cost, yearlySaving: yearlySaving, simplePaybackYears: cost > 0 ? cost / yearlySaving : 0,
      breakevenMonths: cost > 0 ? solve(false) : 0, breakevenMonthsAfterExitTax: cost > 0 ? solve(true) : 0, table: years, grossReturn: g };
  }

  /* Rebalancing between two buckets (equity-oriented fund vs everything else), facts under stated assumptions.
   * p: {equity, other, targetPct, bandPts, equityReturn, otherReturn, gainSharePct, term ('short'|'long'), exemptionUsed, surchargePct}
   * Selling equity is taxed here. Selling the other bucket (debt etc.) is taxed at slab rates and is NOT computed. */
  function rebalance(p) {
    var E = +p.equity, O = +p.other, t = (+p.targetPct) / 100, band = (+p.bandPts) / 100;
    var re = ((p.equityReturn === '' || p.equityReturn === undefined) ? 12 : +p.equityReturn) / 100;
    var ro = ((p.otherReturn === '' || p.otherReturn === undefined) ? 7 : +p.otherReturn) / 100;
    if (!(E >= 0) || !(O >= 0) || !(E + O > 0)) return { ok: false, error: 'Enter what you hold in both buckets (0 is fine for one of them).' };
    if (!(t > 0 && t < 1)) return { ok: false, error: 'Target share should be between 1% and 99%.' };
    if (!(band > 0 && band < 0.5)) return { ok: false, error: 'Drift limit should be between 1 and 49 percentage points.' };
    var T = E + O, cur = E / T, want = t * T, move = E - want; // move > 0: equity is above target
    var out = { ok: true, total: T, currentPct: cur * 100, targetPct: t * 100, move: move, side: Math.abs(move) < 1 ? 'on' : (move > 0 ? 'over' : 'under') };
    // New-money route: add money to the lighter bucket only.
    if (move > 0) out.newMoney = { bucket: 'other', amount: E / t - T }; else if (move < 0) out.newMoney = { bucket: 'equity', amount: (want - E) / (1 - t) };
    if (move > 0) {
      var m = move, g = Math.max(0, Math.min(100, +p.gainSharePct || 0)) / 100, gain = m * g, ex = Math.max(0, RULES.exemption - Math.max(0, +p.exemptionUsed || 0));
      var taxable = p.term === 'long' ? Math.max(0, gain - ex) : gain, rate = p.term === 'long' ? RULES.ltcgRate : RULES.stcgRate;
      var base = taxable * rate, sur = base * (Math.max(0, +p.surchargePct || 0) / 100), tax = (base + sur) * (1 + RULES.cess);
      out.sell = { amount: m, gain: gain, tax: tax, term: p.term === 'long' ? 'long' : 'short' };
    }
    // Drift: starting exactly on target, months until the equity share is 'band' away from target (either direction).
    function monthsToBand(sign) {
      var tgt = t + sign * band; if (tgt <= 0 || tgt >= 1) return null;
      for (var mth = 1; mth <= 600; mth++) {
        var y = mth / 12, e = t * Math.pow(1 + re, y), o = (1 - t) * Math.pow(1 + ro, y), sh = e / (e + o);
        if (sign > 0 ? sh >= tgt : sh <= tgt) return mth;
      }
      return null;
    }
    var up = monthsToBand(1), down = monthsToBand(-1), first = null;
    [up, down].forEach(function (x) { if (x !== null && (first === null || x < first)) first = x; });
    out.drift = { monthsToBand: first, direction: first === null ? null : (first === up ? 'up' : 'down') };
    if (first !== null) {
      var y2 = first / 12, e2 = t * Math.pow(1 + re, y2), o2 = (1 - t) * Math.pow(1 + ro, y2), tot2 = e2 + o2, sh2 = e2 / tot2;
      out.drift.shareAtBand = sh2 * 100;
      out.drift.moveFractionOfPortfolio = Math.abs(sh2 - t); // share of the portfolio that must move to get back to target
      out.drift.resetsIn10Years = 120 / first;
      if (out.drift.direction === 'up') {
        var g2 = Math.max(0, Math.min(100, +p.gainSharePct || 0)) / 100, mv = out.drift.moveFractionOfPortfolio * T * Math.pow(1 + (t * re + (1 - t) * ro), y2);
        var gain2 = mv * g2, ex2 = Math.max(0, RULES.exemption - Math.max(0, +p.exemptionUsed || 0));
        var tx2 = p.term === 'long' ? Math.max(0, gain2 - ex2) : gain2, b2 = tx2 * (p.term === 'long' ? RULES.ltcgRate : RULES.stcgRate);
        b2 = b2 * (1 + (Math.max(0, +p.surchargePct || 0) / 100)) * (1 + RULES.cess);
        out.drift.perResetSold = mv; out.drift.perResetTax = b2; out.drift.taxPerYear = b2 * (12 / first);
      }
    }
    return out;
  }

  var api = { RULES: RULES, parseDate: parseDate, fmtDate: fmtDate, addMonths: addMonths, isLong: isLong, turnsLongOn: turnsLongOn,
              sellCost: sellCost, waitScenario: waitScenario, breakeven: breakeven, rebalance: rebalance };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.SwitchCost = api;
})(typeof window !== 'undefined' ? window : this);
