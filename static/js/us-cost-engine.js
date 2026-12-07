/* OverlapIQ US investing cost engine. Pure functions, no DOM. Shared by the calculator page and the embed widget.
 * All money returned in INR unless the key ends in Usd. */
(function (root) {
  'use strict';

  function gstOnConversion(inr) {
    // Statutory GST on the value of currency exchanged (Rule 32(2)(b) slab), 18% on the deemed value.
    var v;
    if (inr <= 100000) v = Math.max(250, inr * 0.01);
    else if (inr <= 1000000) v = 1000 + (inr - 100000) * 0.005;
    else v = Math.min(60000, 5500 + (inr - 1000000) * 0.001);
    return v * 0.18;
  }

  function brokerageUsd(p, usd, sharePriceUsd, rate) {
    var b = p.brokerage, fee = 0;
    if (usd <= 0) return 0;
    if (b.type === 'pct') {
      fee = usd * b.pct / 100;
      if (b.minUsd) fee = Math.max(fee, b.minUsd);
      if (b.maxUsd != null) fee = Math.min(fee, b.maxUsd);
    } else if (b.type === 'perShare') {
      var shares = usd / sharePriceUsd;
      fee = Math.max(b.minUsd, shares * b.perShareUsd);
      fee = Math.min(fee, usd * b.maxPctOfTrade / 100);
    } else if (b.type === 'appreciate') {
      var shares2 = usd / sharePriceUsd;
      var inr = Math.max(usd * rate * b.pct / 100, b.minInr) + shares2 * b.perUnitInr;
      fee = inr / rate;
    }
    var gst = p.gst ? fee * 0.18 : 0;
    var ifsca = usd * (p.ifscaPct || 0) / 100;
    return fee + gst + ifsca;
  }

  function outwardMarkupPct(p, s) { return p.fx.type === 'fixedPct' ? p.fx.pct : s.markupPct; }

  /* s = { yearlyInr, transfersPerYear, years, growthPct, sharePriceUsd, ordersPerTransfer,
   *       markupPct, outwardFeeSmallInr, outwardFeeLargeInr, inwardFeeInr, sellAtEnd } ; d = fee data */
  function costFor(p, s, d) {
    var rate = d.usdInr.rate, bank = d.bank;
    var c = { fx: 0, bank: 0, gst: 0, brokerage: 0, platform: 0 };
    var per = s.yearlyInr / s.transfersPerYear;
    var orders = Math.max(1, s.ordersPerTransfer || 1);
    var valueUsd = 0, investedInr = 0, year1 = null;
    for (var y = 1; y <= s.years; y++) {
      for (var t = 0; t < s.transfersPerYear; t++) {
        investedInr += per;
        var mk = outwardMarkupPct(p, s);
        var fxInr = per * mk / 100;
        c.fx += fxInr;
        var usd = (per - fxInr) / rate;
        if (p.remit !== 'none') {
          var fee = (per / rate) <= bank.outwardFeeThresholdUsd ? s.outwardFeeSmallInr : s.outwardFeeLargeInr;
          c.bank += fee * (1 + bank.gstOnFeesPct / 100);
        }
        c.gst += gstOnConversion(per);
        var brk = 0;
        for (var o = 0; o < orders; o++) brk += brokerageUsd(p, usd / orders, s.sharePriceUsd, rate);
        c.brokerage += brk * rate;
        valueUsd += usd - brk;
      }
      c.platform += p.subscriptionInrYear || 0;
      valueUsd *= 1 + s.growthPct / 100;
      if (y === 1) year1 = c.fx + c.bank + c.gst + c.brokerage + c.platform;
    }
    var exit = 0;
    if (s.sellAtEnd) {
      var each = valueUsd / orders, sellBrk = 0;
      for (var k = 0; k < orders; k++) sellBrk += brokerageUsd(p, each, s.sharePriceUsd, rate);
      var sec = valueUsd * d.usRegulatory.secFeePctOnSell / 100;
      var cashUsd = valueUsd - sellBrk - sec - (p.withdrawalUsd || 0);
      var cashInr = cashUsd * rate;
      var fxBack = cashInr * s.markupPct / 100;
      var gstBack = gstOnConversion(cashInr);
      c.brokerage += (sellBrk + sec) * rate;
      c.platform += (p.withdrawalUsd || 0) * rate;
      c.fx += fxBack; c.gst += gstBack; c.bank += s.inwardFeeInr || 0;
      exit = (sellBrk + sec + (p.withdrawalUsd || 0)) * rate + fxBack + gstBack + (s.inwardFeeInr || 0);
    }
    var total = c.fx + c.bank + c.gst + c.brokerage + c.platform;
    return { id: p.id, name: p.name, total: total, pctOfInvested: total / investedInr * 100, year1: year1,
             exit: exit, parts: c, investedInr: investedInr, endValueUsd: valueUsd };
  }

  function compare(s, d) {
    return d.platforms.map(function (p) { return Object.assign(costFor(p, s, d), { p: p }); })
      .sort(function (a, b) { return a.total - b.total; });
  }

  function tcsBlocked(s, d) {
    var over = Math.max(0, s.yearlyInr - d.bank.tcsThresholdInr);
    return over * d.bank.tcsPct / 100;
  }

  function crossover(s, d, amounts) {
    return amounts.map(function (a) {
      var r = compare(Object.assign({}, s, { yearlyInr: a }), d);
      return { amount: a, winner: r[0], runnerUp: r[1] };
    });
  }

  function fofCost(s, terPct) {
    // yearly expense ratio on the average balance; no FX, bank or brokerage costs
    var v = 0, cost = 0;
    for (var y = 1; y <= s.years; y++) {
      var start = v; v += s.yearlyInr; var end = v * (1 + s.growthPct / 100);
      cost += ((start + end) / 2) * terPct / 100; v = end;
    }
    return cost;
  }

  root.OIQCost = { compare: compare, costFor: costFor, tcsBlocked: tcsBlocked, crossover: crossover,
                   gstOnConversion: gstOnConversion, brokerageUsd: brokerageUsd, fofCost: fofCost };
  if (typeof module !== 'undefined') module.exports = root.OIQCost;
})(typeof window !== 'undefined' ? window : globalThis);
