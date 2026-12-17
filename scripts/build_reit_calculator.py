"""Build the REIT income calculator: static/reits/income-calculator.html

Reads static/data/reits.json (same file as build_reit_pages.py) and reuses that script's
header, footer and styles. Run from the repo root after refreshing reits.json:

    python3 scripts/build_reit_pages.py && python3 scripts/build_reit_calculator.py

The page embeds the REIT data, so prices, payouts and the tax split update when this is re-run.
"""
import json, os, re, html, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = open(os.path.join(ROOT, 'scripts/build_reit_pages.py'), encoding='utf-8').read()
# Reuse constants (D, M, HEAD_COMMON, HEADER, FOOTER, helpers) without re-writing the other pages.
exec(SRC[:SRC.index('def peer_table')], globals())
HEAD_COMMON = HEAD_COMMON.replace('/js/track.js?v=4', '/js/track.js?v=6')

# ---------- tax split ----------
def classify(label):
    l = label.lower()
    has_div, has_int = 'dividend' in l, 'interest' in l
    has_rep = 'repayment' in l
    if has_div and not has_int and not has_rep: return 'div'          # tax-free from FY27
    if has_rep and not has_int and not has_div: return 'cap'          # reduces cost; taxed on sale
    if (has_int and not has_div and not has_rep) or l.startswith('other'): return 'int'
    return 'mix'                                                      # mixed label: can't tell the shares

def shares(r):
    tot = sum(v for _, v in r['split']['rows'])
    s = {'div': 0.0, 'cap': 0.0, 'int': 0.0, 'mix': 0.0}
    for k, v in r['split']['rows']:
        s[classify(k)] += v / tot
    return s

def trail12(r):
    dist = sorted(r['dist'], key=lambda x: x[0], reverse=True)
    w = [a for d, a in dist if dt(d) >= WSTART]
    return sum(w) if len(w) == 4 else None

DATA = []
for r in D['reits']:
    m = M[r['slug']]
    DATA.append(dict(slug=r['slug'], short=r['short'], name=r['name'], sector=r['sector'], price=r['price'],
                     latest=m['latest'], ttm=trail12(r), dist=[[d, a] for d, a in m['dist']], share=shares(r),
                     splitLabel=r['split']['label'], splitRows=r['split']['rows']))

# ---------- python mirror of the calculator (also used for the static first view and tests) ----------
DEF = dict(amount=1000000, slab=30, basis='latest', fd=7.0, rent=2.5)

def eff_tax(slab): return slab / 100 * 1.04

def calc_reit(x, amount, slab, basis):
    units = int(amount // x['price'])
    pay = x['ttm'] if (basis == 'ttm' and x['ttm']) else x['latest'] * 4
    gross = units * pay
    t = eff_tax(slab); s = x['share']
    low = gross - gross * (s['int'] + s['mix']) * t
    high = gross - gross * s['int'] * t
    return dict(units=units, gross=gross, low=low, high=high, invested=units * x['price'])

def calc_fd(amount, slab, fd):
    g = amount * fd / 100
    return g, g * (1 - eff_tax(slab))

def calc_flat(amount, slab, rent):
    g = amount * rent / 100
    return g, g - g * 0.70 * eff_tax(slab)   # 30% standard deduction on rent, rest at slab

def lakh(v):
    return f'₹{v/100000:g} lakh' if v < 1e7 else f'₹{v/1e7:g} crore'

def rs(v): return '₹' + f'{round(v):,}'  # python-side comma format only for the static view
def indian(n):
    s = str(int(round(n))); 
    if len(s) <= 3: return s
    head, tail = s[:-3], s[-3:]
    head = re.sub(r'(\d)(?=(\d\d)+$)', r'\1,', head)
    return head + ',' + tail
def inr0(v): return '₹' + indian(v)

def static_rows():
    out = []
    for x in DATA:
        c = calc_reit(x, DEF['amount'], DEF['slab'], DEF['basis'])
        out.append((x['short'], c['gross'], c['low'], c['high'], c['low'] / DEF['amount'] * 100, c['high'] / DEF['amount'] * 100, x['slug'], c['units']))
    out.sort(key=lambda t: -t[2])
    g, a = calc_fd(DEF['amount'], DEF['slab'], DEF['fd'])
    f, fa = calc_flat(DEF['amount'], DEF['slab'], DEF['rent'])
    rows = ''
    for n, gross, low, high, yl, yh, slug, units in out:
        rng = inr0(low) if abs(high - low) < 0.5 else f'{inr0(low)} to {inr0(high)}'
        ylab = f'{yl:.1f}%' if abs(yh - yl) < 0.05 else f'{yl:.1f}% to {yh:.1f}%'
        rows += f'<tr><td><a class="rl" href="/reits/{slug}">{n}</a></td><td class="hm">{inr0(gross)}</td><td>{rng}</td><td>{ylab}</td></tr>'
    rows += f'<tr class="me"><td>Bank FD at {DEF["fd"]:g}%</td><td class="hm">{inr0(g)}</td><td>{inr0(a)}</td><td>{a/DEF["amount"]*100:.1f}%</td></tr>'
    rows += f'<tr class="me"><td>Rented flat ({DEF["rent"]:g}% rent)</td><td class="hm">{inr0(f)}</td><td>{inr0(fa)}</td><td>{fa/DEF["amount"]*100:.1f}%</td></tr>'
    return rows, out, (g, a), (f, fa)

ROWS, OUT, FD, FLAT = static_rows()
gmin = min(OUT, key=lambda t: t[1]); gmax = max(OUT, key=lambda t: t[1])
amin = min(OUT, key=lambda t: t[2]); amax = max(OUT, key=lambda t: t[3])
fd_g, fd_a = FD

AS_OF = nice(D['asOf'])
URL = f'{SITE}/reits/income-calculator'
TITLE = 'REIT Income Calculator India (2026): Monthly Income After Tax'
DESC = (f'Enter an amount and your tax slab to see what India\'s 6 REITs would pay you a year after tax, '
        f'next to a bank FD and a rented flat. Prices as of {AS_OF}.')
ANSWER = (f'At NSE closing prices on {AS_OF}, ₹10 lakh in India\'s six REITs would have earned {inr0(gmin[1])} ({gmin[0]}) to {inr0(gmax[1])} ({gmax[0]}) a year before tax on their latest payouts. '
          f'In the 30% tax slab that comes to about {inr0(amin[2])} to {inr0(amax[3])} after tax, a wide range because part of every payout is tax-free or taxed later and some REITs do not publish how much is interest. '
          f'A bank FD at {DEF["fd"]:g}% pays {inr0(fd_g)} before tax and {inr0(fd_a)} after. Change the amount, slab and FD rate below.')

FAQ = [
    ('How much will ₹10 lakh in a REIT earn each year in India?',
     f'About {inr0(gmin[1])} to {inr0(gmax[1])} a year before tax at the latest payouts and {AS_OF} prices, depending on the REIT. '
     f'After tax at the 30% slab it is roughly {inr0(amin[2])} to {inr0(amax[3])}. Payouts are made every quarter, not every month.'),
    ('Is REIT income taxable in India?',
     'Only part of it. From 1 April 2026 the dividend part of a payout is tax-free for unitholders. The interest part is taxed at your slab rate. '
     'The debt-repayment part is not taxed when you receive it, but it lowers the cost of your units, so you pay more tax when you sell.'),
    ('Is a REIT better than a fixed deposit for income?',
     f'On payouts alone, most REITs pay more after tax than an FD in the 30% slab, because FD interest is fully taxed. But REIT payouts are not guaranteed and the unit price moves, '
     f'which an FD does not. Use the calculator to compare income, and check the 1-year return on the yields page for price changes.'),
    ('REITs or a rented flat: which gives more income?',
     'Rental yields on Indian homes are typically a few percent of the flat\'s value, while REITs pay about 5% to 7% of their price. '
     'The calculator lets you set your own rent yield. A flat can also rise in value, and a REIT unit can fall, so income is only half the picture.'),
]

PAGE_JS = r'''
(function(){
var DATA = __DATA__;
var WSTART = "__WSTART__";
var $ = function(id){ return document.getElementById(id); };
function track(n,p){ try{ if(window.oiqTrack) window.oiqTrack(n,p||{}); }catch(e){} }
function inr(n){ return '\u20B9' + Math.round(n).toLocaleString('en-IN'); }
function pct(n){ return n.toFixed(1) + '%'; }
function effTax(s){ return s/100*1.04; }
function reit(x, A, slab, basis){
  var units = Math.floor(A / x.price);
  var pay = (basis === 'ttm' && x.ttm) ? x.ttm : x.latest*4;
  var gross = units * pay, t = effTax(slab), s = x.share;
  return {units:units, gross:gross, low: gross - gross*(s.int+s.mix)*t, high: gross - gross*s.int*t, usedTtm: (basis==='ttm' && !!x.ttm)};
}
var sel = DATA[0].slug, sortedSlugs = [];
function readState(){
  var A = parseFloat(($('amt').value||'').replace(/[^0-9.]/g,'')) || 0;
  return {A:A, slab:parseFloat($('slab').value), basis:$('basis').value, fd:parseFloat($('fd').value)||0, rent:parseFloat($('rent').value)||0};
}
var firstUse = true;
function rangeTxt(lo,hi){ return Math.abs(hi-lo) < 0.5 ? inr(lo) : inr(lo)+' to '+inr(hi); }
function yTxt(lo,hi,A){ var a=lo/A*100,b=hi/A*100; return Math.abs(b-a)<0.05 ? pct(a) : pct(a)+' to '+pct(b); }
function render(){
  var st = readState(), A = st.A;
  var err = $('err');
  if (A < 10000) { err.textContent = 'Enter at least \u20B910,000.'; $('body').innerHTML=''; $('bars').innerHTML=''; return; }
  err.textContent = '';
  var rows = DATA.map(function(x){ var c = reit(x,A,st.slab,st.basis); c.x=x; return c; });
  rows.sort(function(a,b){ return b.low - a.low; });
  sortedSlugs = rows.map(function(c){ return c.x.slug; });
  var t = effTax(st.slab);
  var fdG = A*st.fd/100, fdA = fdG*(1-t);
  var flG = A*st.rent/100, flA = flG - flG*0.70*t;
  var html = '', maxY = 0;
  rows.forEach(function(c){
    maxY = Math.max(maxY, c.high/A*100);
    html += '<tr data-slug="'+c.x.slug+'" class="'+(c.x.slug===sel?'pick':'')+'" tabindex="0"><td><b>'+c.x.short+'</b><div class="rn">'+c.units.toLocaleString('en-IN')+' units'+(st.basis==='ttm'&&!c.usedTtm?' \u00B7 latest payout used':'')+'</div></td><td class="hm">'+inr(c.gross)+'</td><td>'+rangeTxt(c.low,c.high)+'</td><td>'+yTxt(c.low,c.high,A)+'</td></tr>';
  });
  maxY = Math.max(maxY, fdA/A*100, flA/A*100);
  html += '<tr class="me"><td><b>Bank FD at '+st.fd+'%</b></td><td class="hm">'+inr(fdG)+'</td><td>'+inr(fdA)+'</td><td>'+pct(fdA/A*100)+'</td></tr>';
  html += '<tr class="me"><td><b>Rented flat ('+st.rent+'% rent)</b></td><td class="hm">'+inr(flG)+'</td><td>'+inr(flA)+'</td><td>'+pct(flA/A*100)+'</td></tr>';
  $('body').innerHTML = html;
  // bars: after-tax yield (low end solid, range to high end lighter)
  var b = '';
  function bar(name, lo, hi, cls){ var w1=lo/maxY*100, w2=Math.max(0,(hi-lo)/maxY*100);
    return '<div class="br"><div class="bn">'+name+'</div><div class="bt"><i class="'+cls+'" style="width:'+w1.toFixed(1)+'%"></i><i class="rg" style="width:'+w2.toFixed(1)+'%"></i></div><div class="bv">'+(Math.abs(hi-lo)<0.05?pct(lo):pct(lo)+' to '+pct(hi))+'</div></div>'; }
  rows.forEach(function(c){ b += bar(c.x.short, c.low/A*100, c.high/A*100, 'rt1'); });
  b += bar('Bank FD', fdA/A*100, fdA/A*100, 'fd') + bar('Rented flat', flA/A*100, flA/A*100, 'fl');
  $('bars').innerHTML = b;
  renderDetail(st);
  $('slabnote').textContent = st.slab === 0 ? 'No tax is assumed.' : 'Tax is charged at '+st.slab+'% plus 4% cess ('+(t*100).toFixed(1)+'% in all). Surcharge is not included.';
  $('asof').textContent = $('asof').getAttribute('data-v');
}
function renderDetail(st){
  var x = DATA.filter(function(d){return d.slug===sel;})[0]; if(!x) return;
  var A = st.A, c = reit(x,A,st.slab,st.basis);
  $('dname').textContent = x.name;
  var h = '', d = x.dist.slice(0,12).slice().reverse(), mx = 0;
  d.forEach(function(p){ mx = Math.max(mx,p[1]); });
  d.forEach(function(p){ var dt = new Date(p[0]+'T00:00:00'); var lab = dt.toLocaleString('en-GB',{month:'short'})+" '"+String(dt.getFullYear()).slice(2);
    h += '<div class="pc"><div class="pv">'+(+p[1].toFixed(2))+'</div><div class="pb" style="height:'+Math.max(4,p[1]/mx*90)+'px"></div><div class="pl">'+lab+'</div></div>'; });
  $('hist').innerHTML = h;
  var s = x.share, tot = s.div+s.cap+s.int+s.mix;
  function seg(w,cls,lab){ return w>0.001 ? '<div class="sg '+cls+'" style="width:'+(w/tot*100).toFixed(1)+'%" title="'+lab+'"></div>' : ''; }
  $('split').innerHTML = seg(s.div,'s1','Dividend: tax-free')+seg(s.cap,'s2','Debt repayment: taxed later')+seg(s.mix,'s3','Interest, repayment and other: split not published')+seg(s.int,'s4','Interest or other: taxed at slab');
  var rowsTxt = x.splitRows.map(function(r){ return r[0]+' \u20B9'+(+r[1].toFixed(3)); }).join(' \u00B7 ');
  $('splitnote').textContent = x.splitLabel + ': ' + rowsTxt + '.';
  $('qinc').textContent = 'For '+inr(A)+' (' + c.units.toLocaleString('en-IN') + ' units), the latest payout of \u20B9' + (+x.latest.toFixed(3)) + ' a unit is about ' + inr(c.units*x.latest) + ' a quarter before tax.';
  var pay = c.usedTtm ? x.ttm : x.latest*4;
  if (c.usedTtm) $('qinc').textContent += ' The yearly figure uses the last four payouts.';
}
function onInput(why){
  if (firstUse) { firstUse = false; var s = readState(); track('reit_calc_used', {amount: s.A, slab: s.slab, basis: s.basis}); }
  if (why) track('reit_calc_'+why, {});
  render();
}
['amt','slab','basis','fd','rent'].forEach(function(id){
  var el = $(id);
  el.addEventListener(id==='slab'||id==='basis'?'change':'input', function(){ onInput(id==='slab'?'slab_changed':id==='basis'?'basis_changed':''); });
});
document.querySelectorAll('[data-amt]').forEach(function(b){ b.addEventListener('click', function(){ $('amt').value = Number(b.getAttribute('data-amt')).toLocaleString('en-IN'); track('reit_calc_chip',{amount:b.getAttribute('data-amt')}); onInput(''); }); });
$('amt').addEventListener('blur', function(){ var v = parseFloat(this.value.replace(/[^0-9.]/g,'')); if(v) this.value = v.toLocaleString('en-IN'); });
function pick(tr){ if(!tr) return; var s = tr.getAttribute('data-slug'); if(!s) return; sel = s; track('reit_calc_select', {reit:s}); render(); }
$('body').addEventListener('click', function(e){ var tr = e.target.closest('tr'); if(tr && !e.target.closest('a')) pick(tr); });
$('body').addEventListener('keydown', function(e){ if(e.key==='Enter') pick(e.target.closest('tr')); });
render();
})();
'''

STYLE = '''<style>
.cin{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-top:12px}
.cin label{display:block;font-size:12px;font-weight:600;color:#64748b;margin-bottom:4px}
.cin input,.cin select{width:100%;border:1px solid #cbd5e1;border-radius:10px;padding:10px 12px;font-size:16px;color:#0f172a;background:#fff}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}.chips button{border:1px solid #c7d2fe;background:#eef2ff;color:#4338ca;border-radius:999px;padding:6px 12px;font-size:13px;font-weight:600;cursor:pointer}
.rt tr.pick td{background:#eef2ff}.rt tbody tr[data-slug]{cursor:pointer}.rt tbody tr[data-slug]:hover td{background:#f5f3ff}
.br{display:grid;grid-template-columns:92px 1fr 110px;gap:8px;align-items:center;margin:6px 0;font-size:13px}.bn{color:#334155;font-weight:600}.bt{background:#f1f5f9;border-radius:6px;height:14px;display:flex;overflow:hidden}.bt i{display:block;height:14px}
.bt .rt1{background:#6366f1}.bt .fd{background:#94a3b8}.bt .fl{background:#f59e0b}.bt .rg{background:#c7d2fe}.bv{color:#475569;text-align:right}
@media(max-width:520px){.br{grid-template-columns:78px 1fr 84px;font-size:12px}}
.hist{display:flex;align-items:flex-end;gap:6px;height:130px;margin-top:10px}.pc{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;min-width:0}.pb{width:100%;background:#818cf8;border-radius:4px 4px 0 0}.pv{font-size:11px;color:#334155;font-weight:600}.pl{font-size:10px;color:#64748b;margin-top:3px;white-space:nowrap}
.sp{display:flex;height:16px;border-radius:8px;overflow:hidden;margin-top:8px;background:#f1f5f9}.sg{height:16px}.s1{background:#22c55e}.s2{background:#38bdf8}.s3{background:#cbd5e1}.s4{background:#f97316}
.lg{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12px;color:#475569;margin-top:8px}.lg i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px;vertical-align:-1px}
.cmp{min-width:420px}@media(max-width:560px){.hm{display:none}.cmp{min-width:0}.hist{gap:3px}.pc:nth-child(even) .pl{visibility:hidden}.pv{font-size:9px}}
.err{color:#b91c1c;font-size:13px;margin-top:8px;min-height:16px}
</style>'''

def build():
    ld = lambda o: '<script type="application/ld+json">' + json.dumps(o, ensure_ascii=False) + '</script>'
    faq_html = ''.join(f'<details class="rf"><summary>{html.escape(q)}</summary><div>{html.escape(a)}</div></details>' for q, a in FAQ)
    js = PAGE_JS.replace('__DATA__', json.dumps(DATA, ensure_ascii=False).replace('</', '<\\/')).replace('__WSTART__', D['windowStart'])
    body = f'''<!DOCTYPE html>
<html lang="en">
<head>
{HEAD_COMMON}
{STYLE}
<title>{html.escape(TITLE)} | OverlapIQ</title>
<meta name="description" content="{html.escape(DESC)}" />
<link rel="canonical" href="{URL}" />
<meta property="og:type" content="website" /><meta property="og:url" content="{URL}" />
<meta property="og:title" content="{html.escape(TITLE)}" /><meta property="og:description" content="{html.escape(DESC)}" />
{ld({"@context":"https://schema.org","@type":"WebApplication","name":"REIT Income Calculator India","url":URL,"applicationCategory":"FinanceApplication","operatingSystem":"Any","description":DESC,"dateModified":D['asOf'],"offers":{"@type":"Offer","price":"0","priceCurrency":"INR"},"creator":{"@type":"Organization","name":"OverlapIQ"}})}
{ld({"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":1,"name":"Home","item":SITE+"/"},{"@type":"ListItem","position":2,"name":"REIT Hub","item":SITE+"/reits"},{"@type":"ListItem","position":3,"name":"REIT income calculator","item":URL}]})}
{ld({"@context":"https://schema.org","@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in FAQ]})}
</head>
<body>
{HEADER}
<main class="rw">
  <nav class="text-sm text-slate-500 mb-4"><a href="/" class="hover:text-indigo-600">Home</a> <span class="mx-1">›</span> <a href="/reits" class="hover:text-indigo-600">REIT Hub</a> <span class="mx-1">›</span> <span class="text-slate-700">Income calculator</span></nav>
  <div class="text-xs font-semibold mb-2"><span class="bg-indigo-50 text-indigo-700 px-2 py-0.5 rounded-full" id="asof" data-v="Prices as of {AS_OF}">Prices as of {AS_OF}</span></div>
  <h1 class="text-3xl sm:text-4xl font-extrabold text-slate-900 leading-tight mb-2">REIT income calculator</h1>
  <p class="text-lg text-slate-600 mb-4">See what India's six REITs would pay you a year after tax, next to a bank FD and a rented flat.</p>
  <div class="bg-slate-50 border-l-4 border-indigo-500 p-4 my-5 text-sm rounded"><p class="font-semibold text-indigo-900 mb-1">📊 Direct answer</p><p class="text-slate-700 m-0">{html.escape(ANSWER)}</p></div>

  <div class="rc">
    <div class="cin">
      <div><label for="amt">Amount to invest (₹)</label><input id="amt" inputmode="numeric" value="10,00,000" autocomplete="off"></div>
      <div><label for="slab">Your tax slab</label><select id="slab"><option value="0">0% (no tax)</option><option value="5">5%</option><option value="10">10%</option><option value="15">15%</option><option value="20">20%</option><option value="25">25%</option><option value="30" selected>30%</option></select></div>
      <div><label for="basis">Yearly income based on</label><select id="basis"><option value="latest" selected>Latest payout × 4</option><option value="ttm">Last 4 payouts</option></select></div>
      <div><label for="fd">Bank FD rate (%)</label><input id="fd" type="number" step="0.1" min="0" max="15" value="7"></div>
      <div><label for="rent">Flat: rent as % of value</label><input id="rent" type="number" step="0.1" min="0" max="15" value="2.5"></div>
    </div>
    <div class="chips"><button type="button" data-amt="100000">₹1 lakh</button><button type="button" data-amt="500000">₹5 lakh</button><button type="button" data-amt="1000000">₹10 lakh</button><button type="button" data-amt="2500000">₹25 lakh</button><button type="button" data-amt="10000000">₹1 crore</button></div>
    <div class="err" id="err" role="alert"></div>
  </div>

  <h2 class="rh2">What each option pays you in a year</h2>
  <div class="rc rx"><table class="rt cmp"><thead><tr><th>Option</th><th class="hm">Before tax</th><th>After tax</th><th>After-tax yield</th></tr></thead><tbody id="body">{ROWS}</tbody></table>
  <p class="rn" style="margin-top:8px" id="slabnote">Tax is charged at 30% plus 4% cess (31.2% in all). Surcharge is not included.</p>
  <p class="rn">Where a range is shown, the REIT does not publish how much of that part is interest and how much is debt repayment. The low figure assumes it is all interest; the high figure assumes none of it is. Tap a REIT to see its payout history below.</p></div>

  <h2 class="rh2">After-tax yield, side by side</h2>
  <div class="rc"><div id="bars"></div><p class="rn" style="margin-top:8px">Dark bar is the low end; the lighter part is the range up to the high end.</p></div>

  <h2 class="rh2" id="dname-h"><span id="dname">Embassy Office Parks REIT</span>: payouts and what they are made of</h2>
  <div class="rc">
    <p class="rn" style="font-size:13px;margin-bottom:0">Payout per unit, last 12 payouts (₹)</p>
    <div class="hist" id="hist"></div>
    <p class="rp" style="margin:14px 0 0" id="qinc"></p>
    <p class="rn" style="font-size:13px;margin:14px 0 0">What the latest payout is made of</p>
    <div class="sp" id="split"></div>
    <div class="lg"><span><i class="s1"></i>Dividend (tax-free)</span><span><i class="s2"></i>Debt repayment (taxed on sale)</span><span><i class="s3"></i>Interest, repayment and other (split not published)</span><span><i class="s4"></i>Interest (taxed at slab)</span></div>
    <p class="rn" id="splitnote" style="margin-top:8px"></p>
  </div>

  <h2 class="rh2">How the tax is worked out here</h2>
  <ul class="rul">
    <li><strong>Dividend part:</strong> tax-free in your hands from 1 April 2026.</li>
    <li><strong>Interest part:</strong> taxed at your slab rate plus 4% cess. We do not add surcharge.</li>
    <li><strong>Debt-repayment part:</strong> not taxed when you receive it, so we count it as tax-free here. It lowers the cost of your units, so you pay more tax when you sell. See the <a class="rl" href="/blog/reit-taxation-guide">REIT tax guide</a>.</li>
    <li><strong>Bank FD:</strong> all interest is taxed at your slab rate plus cess.</li>
    <li><strong>Rented flat:</strong> we take the 30% standard deduction on rent and tax the rest at your slab. Loan interest, maintenance and vacancy are not included, so set a lower rent percentage if they apply to you.</li>
    <li>Income is not the whole return. REIT unit prices move, and so do flat prices. See <a class="rl" href="/reits/yields">REIT yields and 1-year returns</a>.</li>
  </ul>
  <h2 class="rh2">Questions people ask</h2>
  {faq_html}
  <h2 class="rh2">Keep reading</h2>
  <ul class="rul"><li><a class="rl" href="/reits/yields">REIT yields in India today</a></li><li><a class="rl" href="/blog/comparing-india-reits">India's 6 REITs compared on Q2 FY27 results</a></li><li><a class="rl" href="/blog/reit-taxation-guide">How REIT payouts are taxed</a></li><li><a class="rl" href="/lump-sum-vs-sip-calculator">Lump sum vs SIP back-tester</a></li></ul>
  <p class="text-xs text-slate-400 mt-8"><em>For education only, not investment advice or a recommendation to buy or sell any REIT. Prices are NSE closing prices on {AS_OF}; payouts from exchange records via Tickertape; the tax split is from each REIT's latest distribution notice where we could verify it. Payouts are not guaranteed and change every quarter. Tax rules can change and your situation may differ, so check with a tax adviser.</em></p>
</main>
{FOOTER}
<script>{js}</script>
</body>
</html>'''
    open(os.path.join(ROOT, 'static/reits/income-calculator.html'), 'w', encoding='utf-8').write(body)
    print('written', len(body), 'bytes')

build()
