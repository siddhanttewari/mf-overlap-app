/* OverlapIQ lump sum vs SIP back-tester engine. Pure functions. Facts from history, never a recommendation.
 * A series is {name, type:'TRI'|'price', points:[['YYYY-MM', value], ...]} with one value per month (first trading day).
 * Plans compared for the same money: LUMP = all invested in the start month. SPREAD = invested in equal parts over n months,
 * with the not-yet-invested part waiting in a liquid fund earning cashRate % a year. */
(function (root) {
  'use strict';
  function ymIdx(ym) { var p = ym.split('-'); return (+p[0]) * 12 + (+p[1] - 1); }
  function idxYm(i) { var y = Math.floor(i / 12), m = i % 12 + 1; return y + '-' + (m < 10 ? '0' : '') + m; }
  function prep(series, addDivPct) {
    var pts = series.points.slice().sort(function (a, b) { return ymIdx(a[0]) - ymIdx(b[0]); });
    var f = (series.type === 'price' && addDivPct > 0) ? Math.pow(1 + addDivPct / 100, 1 / 12) : 1, v = [], first = ymIdx(pts[0][0]), acc = 1;
    for (var i = 0; i < pts.length; i++) { if (i > 0) acc *= f; v.push(pts[i][1] * acc); if (i > 0 && ymIdx(pts[i][0]) !== ymIdx(pts[i - 1][0]) + 1) throw new Error('Missing month before ' + pts[i][0]); }
    return { v: v, first: first, last: first + pts.length - 1 };
  }
  function run(P, s, e, total, n, cashRate) {
    var v = P.v, off = P.first, mr = Math.pow(1 + (cashRate || 0) / 100, 1 / 12), cash = total, units = 0, part = total / n, path = [];
    for (var m = s; m <= e; m++) {
      if (m > s) cash *= mr;
      if (m - s < n) { var put = Math.min(part, cash); cash -= put; units += put / v[m - off]; }
      path.push(cash + units * v[m - off]);
    }
    return path; // value at each month s..e (the value in month e is the final value)
  }
  function cagr(final, total, months) { return months > 0 && final > 0 ? Math.pow(final / total, 12 / months) - 1 : 0; }

  function backtest(series, o) {
    var P = prep(series, o.addDivPct || 0), s = ymIdx(o.start), e = ymIdx(o.end), total = +o.total, errs = [];
    if (!(total > 0)) errs.push('Enter an amount.');
    if (isNaN(s) || s < P.first) errs.push('Start month is before the data begins (' + idxYm(P.first) + ').');
    if (isNaN(e) || e > P.last) errs.push('End month is after the latest data (' + idxYm(P.last) + ').');
    if (!isNaN(s) && !isNaN(e) && e - s < 6) errs.push('Pick an end month at least 6 months after the start.');
    if (errs.length) return { ok: false, errors: errs };
    var months = e - s, n = Math.max(1, Math.min(+o.spreadMonths || 12, months)), lump = run(P, s, e, total, 1, o.cashRate), spr = run(P, s, e, total, n, o.cashRate);
    var invested = []; for (var m = 0; m <= months; m++) invested.push(m < n ? total * (m + 1) / n : total);
    var idx = []; for (var k = s; k <= e; k++) idx.push(P.v[k - P.first] / P.v[s - P.first] * total);
    return { ok: true, months: months, spreadMonths: n, total: total, lumpPath: lump, spreadPath: spr, investedPath: invested, indexPath: idx,
      lumpFinal: lump[months], spreadFinal: spr[months], lumpCagr: cagr(lump[months], total, months), spreadCagr: cagr(spr[months], total, months),
      worstDrop: maxDrawdown(lump), start: o.start, end: o.end };
  }
  function maxDrawdown(path) { var pk = path[0], dd = 0; for (var i = 1; i < path.length; i++) { if (path[i] > pk) pk = path[i]; var d = path[i] / pk - 1; if (d < dd) dd = d; } return dd; }
  function median(a) { if (!a.length) return null; var b = a.slice().sort(function (x, y) { return x - y; }), m = b.length >> 1; return b.length % 2 ? b[m] : (b[m - 1] + b[m]) / 2; }

  /* Every possible start month: lump vs spread over the same horizon. Buckets by the market's situation at the start and what came next. */
  function rolling(series, o) {
    var P = prep(series, o.addDivPct || 0), H = +o.horizonMonths, n = Math.max(1, Math.min(+o.spreadMonths || 12, H)), rows = [], runMax = 0, v = P.v;
    for (var i = 0; i < v.length; i++) {
      if (v[i] > runMax) runMax = v[i];
      var s = P.first + i, e = s + H; if (e > P.last) { continue; }
      var l = run(P, s, e, 1, 1, o.cashRate)[H], sp = run(P, s, e, 1, n, o.cashRate)[H];
      var nxt = v[i + Math.min(12, H)] / v[i] - 1;           // what the market did in the 12 months after the start
      rows.push({ ym: idxYm(s), lump: l, spread: sp, atHigh: v[i] >= 0.98 * runMax && i >= 12, afterFall: v[i] <= 0.85 * runMax, next12: nxt, drawdown: v[i] / runMax - 1,
                  minAfter: Math.min.apply(null, v.slice(i, i + H + 1)) / v[i] - 1 });
    }
    function stat(sub) {
      if (!sub.length) return null;
      var lw = sub.filter(function (r) { return r.lump > r.spread; }).length, L = sub.map(function (r) { return r.lump - 1; }), S = sub.map(function (r) { return r.spread - 1; });
      return { n: sub.length, lumpAheadPct: lw / sub.length * 100, medLump: median(L), medSpread: median(S), worstLump: Math.min.apply(null, L), worstSpread: Math.min.apply(null, S),
               bestLump: Math.max.apply(null, L), bestSpread: Math.max.apply(null, S), medGap: median(sub.map(function (r) { return r.lump - r.spread; })),
               lossLumpPct: L.filter(function (x) { return x < 0; }).length / sub.length * 100, lossSpreadPct: S.filter(function (x) { return x < 0; }).length / sub.length * 100 };
    }
    var pick = function (f) { return rows.filter(f); };
    return { rows: rows, horizon: H, spreadMonths: n, all: stat(rows), atHigh: stat(pick(function (r) { return r.atHigh; })), afterFall: stat(pick(function (r) { return r.afterFall; })),
             marketRose: stat(pick(function (r) { return r.next12 > 0; })), marketFell: stat(pick(function (r) { return r.next12 <= 0; })),
             dipBeforeRise: stat(pick(function (r) { return r.minAfter < -0.10; })), noDip: stat(pick(function (r) { return r.minAfter >= -0.10; })), P: P };
  }

  /* The cost of bad timing and the reward of perfect timing: invest the whole amount in each month of the first `win` months, all held to the same end. */
  function timing(series, o) {
    var P = prep(series, o.addDivPct || 0), s = ymIdx(o.start), e = ymIdx(o.end), win = Math.min(+o.windowMonths || 12, e - s), v = P.v, res = [];
    if (isNaN(s) || isNaN(e) || s < P.first || e > P.last || e - s < 6) return null;
    for (var m = s; m <= s + win; m++) res.push({ ym: idxYm(m), mult: v[e - P.first] / v[m - P.first] });
    var best = res.reduce(function (a, b) { return b.mult > a.mult ? b : a; }), worst = res.reduce(function (a, b) { return b.mult < a.mult ? b : a; });
    return { first: res[0], best: best, worst: worst, windowMonths: win, rows: res };
  }
  var api = { ymIdx: ymIdx, idxYm: idxYm, prep: prep, backtest: backtest, rolling: rolling, timing: timing, maxDrawdown: maxDrawdown, median: median };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.LumpSip = api;
})(typeof window !== 'undefined' ? window : this);
