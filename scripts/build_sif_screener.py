"""Build the SIF screener: static/sif-screener.html and static/data/sif-schemes.json

Input: data/sif/screener-*.json, the saved pages of a Tickertape screener query (Direct, Growth):
  match {"subsector":["Long,Short Fund","Ex,Top 100 Long,Short Fund","Sector Rotation Long,Short Fund",
         "Active Asset Allocator Long,Short Fund"],"option":["Growth"]}
  project ["mfId","name","sector","subsector","option","amc","aum","ageInMon","ret3m","ret6m","ret1y",
           "totalExpRatio","navClose","maxDrawdown","stdDevAnn","exitLoad","minLumpInvAmt","percEquityH",
           "percDebtH","cashncasheq","percTop10H","benchmarkIndex"], sortBy "aum", count 10, offset 0,10,20...
Set AS_OF below (or env SIF_AS_OF=YYYY-MM-DD) to the date the data was read. Run from the repo root.
"""
import json, glob, os, re, html, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = open(os.path.join(ROOT, 'scripts/build_reit_pages.py'), encoding='utf-8').read()
AS_OF = os.environ.get('SIF_AS_OF', '2026-12-27')
exec(SRC[SRC.index('HEAD_COMMON = '):SRC.index('def ld(obj)')], globals())  # HEAD_COMMON, HEADER, FOOTER
HEAD_COMMON = HEAD_COMMON.replace('/js/track.js?v=4', '/js/track.js?v=7')
HEADER = HEADER.replace('<a href="/reits" class="text-violet-600 hover:text-indigo-700 font-semibold">REITs</a>',
                        '<a href="/sif" class="text-violet-600 hover:text-indigo-700 font-semibold">SIFs</a>')
FOOTER = FOOTER.replace('<a href="/reits" class="text-indigo-600 hover:underline">REIT Hub</a>', '<a href="/sif" class="text-indigo-600 hover:underline">SIF Hub</a>')
spec_src = open(os.path.join(ROOT, 'scripts/tt_pipeline.py'), encoding='utf-8').read()
ns = {}; exec(spec_src[:spec_src.index('def site_name')], ns)
brand = ns['brand']

AS_OF = os.environ.get('SIF_AS_OF', '2026-12-27')
SITE = 'https://www.overlapiq.in'
def e(s): return html.escape(str(s), quote=True)
def nice(s): return datetime.date.fromisoformat(s).strftime('%-d %b %Y')

def cat(sector, sub):
    if sub.startswith('Ex,Top 100'): return 'Equity Ex-Top 100 Long-Short'
    if sub.startswith('Sector Rotation'): return 'Sector Rotation Long-Short'
    if sub.startswith('Active Asset Allocator'): return 'Active Asset Allocator Long-Short'
    return ('Hybrid' if sector == 'Hybrid' else 'Equity') + ' Long-Short'

def tidy(n):
    n = re.sub(r'^Qsif\b', 'qSIF', n)
    n = re.sub(r'\bLong Short\b', 'Long-Short', n)
    return re.sub(r'\s+(Fund|SIF)$', '', n).strip()

rows = []
for f in sorted(glob.glob(os.path.join(ROOT, 'data/sif/screener-*.json'))):
    for r in json.load(open(f, encoding='utf-8')).get('result', []):
        m = r['metrics']
        def g(k, d=1):
            v = m.get(k)
            return None if v is None else round(v, d)
        eq, dt, cs = g('percEquityH'), g('percDebtH'), g('cashncasheq')
        has_mix = bool((eq or 0) + (dt or 0) + (cs or 0))
        rows.append({'id': r['mfId'], 'name': tidy(m.get('name') or r['name']), 'house': brand(m.get('amc', '').replace(' - SIF', '')).replace(' Mutual Fund', ''),
                     'cat': cat(m.get('sector', ''), m.get('subsector', '')), 'aum': g('aum', 0), 'age': m.get('ageInMon'),
                     'r3': g('ret3m'), 'r6': g('ret6m'), 'r1': g('ret1y'), 'dd': g('maxDrawdown'), 'vol': g('stdDevAnn'),
                     'eq': eq if has_mix else None, 'debt': dt if has_mix else None, 'cash': cs if has_mix else None,
                     'top10': g('percTop10H') if has_mix else None, 'exit': m.get('exitLoad'), 'nav': g('navClose', 4),
                     'bench': m.get('benchmarkIndex') or ''})
seen = set(); rows = [x for x in rows if not (x['id'] in seen or seen.add(x['id']))]
rows.sort(key=lambda x: -(x['aum'] or 0))
json.dump({'asOf': AS_OF, 'source': 'Tickertape (Direct plan, Growth option)', 'schemes': rows},
          open(os.path.join(ROOT, 'static/data/sif-schemes.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

N = len(rows); HOUSES = sorted({x['house'] for x in rows}); TOT = sum(x['aum'] or 0 for x in rows)
REP = sum(1 for x in rows if x['aum'])
CATS = ['Equity Long-Short', 'Hybrid Long-Short', 'Equity Ex-Top 100 Long-Short', 'Active Asset Allocator Long-Short', 'Sector Rotation Long-Short']
CC = {c: sum(1 for x in rows if x['cat'] == c) for c in CATS}
big = rows[0]
yr = [x for x in rows if x['r1'] is not None]
best1 = max(yr, key=lambda x: x['r1']) if yr else None
worst1 = min(yr, key=lambda x: x['r1']) if yr else None
young = sum(1 for x in rows if (x['age'] or 0) < 6)
DATE = nice(AS_OF); MON = datetime.date.fromisoformat(AS_OF).strftime('%b %Y')

def pc(v): return '—' if v is None else (('+' if v > 0 else ('−' if v < 0 else '')) + f'{abs(v):.1f}%')
def cr(v): return '—' if not v else f'{v:,.0f}'
def mix(x): return '—' if x['eq'] is None else f'{x["eq"]:.0f} / {x["debt"]:.0f} / {x["cash"]:.0f}'
def age(a): return '—' if a is None else (f'{a} mo')

def tr(x):
    dd = '—' if x['dd'] is None else f"{x['dd']:.1f}%"
    vol = '—' if x['vol'] is None else f"{x['vol']:.1f}%"
    ex = '—' if x['exit'] is None else f"{x['exit']:g}%"
    return (f'<tr><td class="nm">{e(x["name"])}<div class="sub">{e(x["house"])}</div></td><td>{e(x["cat"].replace(" Long-Short", ""))}</td>'
            f'<td class="n">{cr(x["aum"])}</td><td class="n">{age(x["age"])}</td><td class="n">{pc(x["r3"])}</td><td class="n">{pc(x["r6"])}</td>'
            f'<td class="n">{pc(x["r1"])}</td><td class="n">{dd}</td><td class="n">{vol}</td><td class="n">{mix(x)}</td><td class="n">{ex}</td></tr>')

TABLE_ROWS = ''.join(tr(x) for x in rows)
TITLE = f'SIF Screener India ({MON}): Compare All {N} SIF Schemes'
DESC = f'Filter and sort all {N} Specialised Investment Fund (SIF) schemes in India by category, fund house, returns, drawdown and assets. Data as of {DATE}.'
ANSWER = (f'India has {N} SIF schemes from {len(HOUSES)} fund houses, with about ₹{TOT:,.0f} crore in the {REP} that report assets (Tickertape, {DATE}). '
          f'{big["name"]} is the largest at ₹{big["aum"]:,.0f} crore. '
          + (f'Among the {len(yr)} schemes with a full year of history, 1-year returns run from {pc(worst1["r1"])} ({worst1["name"]}) to {pc(best1["r1"])} ({best1["name"]}). ' if best1 else '')
          + f'{young} schemes are under six months old, so treat their numbers with care. All need ₹10 lakh to invest.')
FAQS = [
    ('How many SIF schemes are there in India?', f'{N} as of {DATE}, from {len(HOUSES)} fund houses: {CC["Equity Long-Short"]} equity long-short, {CC["Hybrid Long-Short"]} hybrid long-short, {CC["Equity Ex-Top 100 Long-Short"]} equity ex-top 100 long-short, {CC["Active Asset Allocator Long-Short"]} active asset allocator and {CC["Sector Rotation Long-Short"]} sector rotation.'),
    ('Which SIF has given the best returns?', (f'Over the past year, {best1["name"]} returned {pc(best1["r1"])}, the most among the {len(yr)} schemes old enough to have a 1-year figure. ' if best1 else '') + 'Most SIFs are under a year old, so short-term returns say little. Compare drawdown and volatility too, and match the category to what you want the SIF to do.'),
    ('What is the minimum investment in a SIF?', '₹10 lakh per investor (per PAN) across all SIF strategies of a fund house, under SEBI\'s rules. Accredited investors are exempt. After that you can add smaller amounts.'),
    ('What is the difference between equity and hybrid long-short SIFs?', 'An equity long-short SIF keeps at least 80% in shares and can bet against up to 25% of its assets through derivatives. A hybrid long-short SIF splits money between shares and bonds, and also uses short positions, so it usually moves much less than the market.'),
]

JS = r'''<script>
(function(){
var D=__DATA__, rows=D.schemes, st={cat:'all',house:'all',minAge:0,sort:'aum',dir:-1};
function $(i){return document.getElementById(i)}
function pc(v){return v==null?'\u2014':(v>0?'+':(v<0?'\u2212':''))+Math.abs(v).toFixed(1)+'%'}
function cr(v){return v?Math.round(v).toLocaleString('en-IN'):'\u2014'}
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function render(){
  var r=rows.filter(function(x){return (st.cat=='all'||x.cat==st.cat)&&(st.house=='all'||x.house==st.house)&&((x.age||0)>=st.minAge)});
  r.sort(function(a,b){var A=a[st.sort],B=b[st.sort]; if(A==null&&B==null)return 0; if(A==null)return 1; if(B==null)return -1; return (typeof A=='string'?A.localeCompare(B):A-B)*st.dir});
  $('tb').innerHTML=r.map(function(x){return '<tr><td class="nm">'+esc(x.name)+'<div class="sub">'+esc(x.house)+'</div></td><td>'+esc(x.cat.replace(' Long-Short',''))+'</td><td class="n">'+cr(x.aum)+'</td><td class="n">'+(x.age==null?'\u2014':x.age+' mo')+'</td><td class="n">'+pc(x.r3)+'</td><td class="n">'+pc(x.r6)+'</td><td class="n">'+pc(x.r1)+'</td><td class="n">'+(x.dd==null?'\u2014':x.dd.toFixed(1)+'%')+'</td><td class="n">'+(x.vol==null?'\u2014':x.vol.toFixed(1)+'%')+'</td><td class="n">'+(x.eq==null?'\u2014':Math.round(x.eq)+' / '+Math.round(x.debt)+' / '+Math.round(x.cash))+'</td><td class="n">'+(x.exit==null?'\u2014':x.exit+'%')+'</td></tr>'}).join('')||'<tr><td colspan="11">No schemes match these filters.</td></tr>';
  var tot=r.reduce(function(s,x){return s+(x.aum||0)},0);
  $('cnt').textContent=r.length+' of '+rows.length+' schemes \u00b7 \u20b9'+cr(tot)+' crore';
  document.querySelectorAll('th[data-k]').forEach(function(th){th.classList.toggle('on',th.dataset.k==st.sort);th.setAttribute('aria-sort',th.dataset.k==st.sort?(st.dir<0?'descending':'ascending'):'none')});
}
function trk(n,p){try{window.oiqTrack&&window.oiqTrack(n,p)}catch(e){}}
document.querySelectorAll('.chip').forEach(function(b){b.addEventListener('click',function(){document.querySelectorAll('.chip').forEach(function(c){c.classList.remove('on')});b.classList.add('on');st.cat=b.dataset.c;render();trk('sif_screener_filter',{filter:'category',value:st.cat})})});
$('house').addEventListener('change',function(){st.house=this.value;render();trk('sif_screener_filter',{filter:'house',value:st.house})});
$('age').addEventListener('change',function(){st.minAge=+this.value;render();trk('sif_screener_filter',{filter:'min_age',value:this.value})});
document.querySelectorAll('th[data-k]').forEach(function(th){th.addEventListener('click',function(){var k=th.dataset.k; if(st.sort==k)st.dir=-st.dir; else{st.sort=k;st.dir=(k=='name'||k=='cat')?1:-1} render();trk('sif_screener_sort',{key:k})})});
render();
})();
</script>'''.replace('__DATA__', json.dumps({'schemes': rows}, ensure_ascii=False, separators=(',', ':')))

def ld(o): return '<script type="application/ld+json">' + json.dumps(o, ensure_ascii=False) + '</script>'
URL = SITE + '/sif-screener'
chips = '<button class="chip on" data-c="all">All</button>' + ''.join(f'<button class="chip" data-c="{e(c)}">{e(c.replace(" Long-Short", ""))} ({CC[c]})</button>' for c in CATS if CC[c])
opts = '<option value="all">All fund houses</option>' + ''.join(f'<option>{e(h)}</option>' for h in HOUSES)
th = lambda k, t, cls='': f'<th data-k="{k}" class="{cls}" tabindex="0">{t}</th>'
page = f'''<!DOCTYPE html>
<html lang="en">
<head>
{HEAD_COMMON}
<title>{e(TITLE)} | OverlapIQ</title>
<meta name="description" content="{e(DESC)}" />
<link rel="canonical" href="{URL}" />
<meta property="og:type" content="website" /><meta property="og:url" content="{URL}" />
<meta property="og:title" content="{e(TITLE)}" /><meta property="og:description" content="{e(DESC)}" />
{ld({"@context":"https://schema.org","@type":"WebApplication","name":"SIF Screener","url":URL,"applicationCategory":"FinanceApplication","operatingSystem":"Any","description":DESC,"offers":{"@type":"Offer","price":"0","priceCurrency":"INR"},"publisher":{"@type":"Organization","name":"OverlapIQ","url":SITE}})}
{ld({"@context":"https://schema.org","@type":"Dataset","name":"SIF schemes in India","description":DESC,"url":URL,"dateModified":AS_OF,"creator":{"@type":"Organization","name":"OverlapIQ"},"variableMeasured":["Assets","3-month return","6-month return","1-year return","Maximum drawdown","Volatility"]})}
{ld({"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":1,"name":"Home","item":SITE+"/"},{"@type":"ListItem","position":2,"name":"SIF Hub","item":SITE+"/sif"},{"@type":"ListItem","position":3,"name":"SIF Screener","item":URL}]})}
{ld({"@context":"https://schema.org","@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in FAQS]})}
<style>
.rw{{max-width:1180px}}
.chip{{border:1px solid #c7d2fe;background:#fff;color:#4338ca;border-radius:999px;padding:6px 12px;font-size:13px;font-weight:600;margin:0 6px 6px 0;cursor:pointer}}
.chip.on{{background:#4f46e5;color:#fff;border-color:#4f46e5}}
.ctl{{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin:10px 0}}
.ctl select{{border:1px solid #cbd5e1;border-radius:10px;padding:7px 10px;font-size:14px;background:#fff}}
table.sf{{width:100%;border-collapse:collapse;font-size:13.5px;min-width:1000px}}
table.sf th{{text-align:left;color:#475569;font-weight:600;padding:9px 8px;border-bottom:1px solid #e2e8f0;cursor:pointer;white-space:nowrap;position:sticky;top:0;background:#fff}}
table.sf th.on{{color:#4338ca}} table.sf th:after{{content:' ↕';color:#cbd5e1}}
table.sf td{{padding:9px 8px;border-bottom:1px solid #f1f5f9;vertical-align:top}}
table.sf td.n,table.sf th.n{{text-align:right;white-space:nowrap}}
.nm{{font-weight:600;color:#0f172a}} .sub{{font-size:12px;color:#64748b;font-weight:400}}
</style>
</head>
<body>
{HEADER}
<main class="rw">
  <nav class="text-sm text-slate-500 mb-4"><a href="/" class="hover:text-indigo-600">Home</a> <span class="mx-1">›</span> <a href="/sif" class="hover:text-indigo-600">SIF Hub</a> <span class="mx-1">›</span> <span class="text-slate-700">SIF Screener</span></nav>
  <div class="text-xs font-semibold mb-2"><span class="bg-indigo-50 text-indigo-700 px-2 py-0.5 rounded-full">Free tool</span> <span class="text-slate-400 ml-1">Data as of {DATE} · refreshed monthly</span></div>
  <h1 class="text-3xl sm:text-4xl font-extrabold text-slate-900 leading-tight mb-2">SIF screener: compare all {N} SIF schemes</h1>
  <p class="text-lg text-slate-600 mb-4">Every Specialised Investment Fund in India in one table. Filter by strategy and fund house, then sort by returns, risk or size.</p>
  <div class="bg-slate-50 border-l-4 border-indigo-500 p-4 my-5 text-sm rounded"><p class="font-semibold text-indigo-900 mb-1">📊 Direct answer</p><p class="text-slate-700 m-0">{e(ANSWER)}</p></div>
  <div class="rc">
    <div>{chips}</div>
    <div class="ctl"><select id="house" aria-label="Fund house">{opts}</select>
      <select id="age" aria-label="Minimum age"><option value="0">Any age</option><option value="6">6 months or older</option><option value="12">1 year or older</option></select>
      <span id="cnt" class="text-sm text-slate-500"></span></div>
    <div class="rx"><table class="sf"><thead><tr>{th("name","Scheme")}{th("cat","Strategy")}{th("aum","Assets (₹ cr)","n")}{th("age","Age","n")}{th("r3","3M","n")}{th("r6","6M","n")}{th("r1","1Y","n")}{th("dd","Max fall","n")}{th("vol","Volatility","n")}<th class="n">Equity / debt / cash %</th>{th("exit","Exit load","n")}</tr></thead><tbody id="tb">{TABLE_ROWS}</tbody></table></div>
    <p class="rn" style="margin-top:8px">Direct plan, growth option, from Tickertape on {DATE}. Returns are point-to-point, not annualised, and blank where the scheme is too young. "Max fall" is the largest drop from a peak since launch. Volatility is annualised. Equity / debt / cash is the gross portfolio; short positions through derivatives are not shown. Tap a column to sort.</p>
  </div>

  <h2 class="rh2">How to read SIF numbers</h2>
  <ul class="rul">
    <li><strong>Most SIFs are young.</strong> {young} of {N} schemes are under six months old. A few months of returns mostly reflect when the scheme happened to launch.</li>
    <li><strong>Compare within a strategy.</strong> A hybrid long-short SIF aims for steady, low-volatility returns, so do not judge it against an equity long-short scheme. Use the strategy buttons above.</li>
    <li><strong>Look at the fall, not just the return.</strong> The point of a long-short fund is to fall less in bad markets. A scheme with a small "max fall" and modest returns may be doing its job.</li>
    <li><strong>Check overlap with what you already own.</strong> A SIF's long book can hold the same large companies as your mutual funds. Read <a class="rl" href="/blog/sif-mutual-fund-overlap">do SIFs overlap with mutual funds?</a></li>
  </ul>

  <h2 class="rh2">Questions people ask</h2>
  {''.join(f'<details class="rf"><summary>{e(q)}</summary><div>{e(a)}</div></details>' for q, a in FAQS)}

  <h2 class="rh2">Keep reading</h2>
  <ul class="rul"><li><a class="rl" href="/blog/sif-funds-list-india">Full list of SIF funds, by fund house</a></li><li><a class="rl" href="/blog/sif-performance-comparison">SIF performance vs the Nifty</a></li><li><a class="rl" href="/blog/what-is-a-sif-specialised-investment-fund">What is a SIF?</a></li><li><a class="rl" href="/blog/sif-taxation-guide">How SIFs are taxed</a></li><li><a class="rl" href="/blog/is-sif-minimum-worth-it">Is the ₹10 lakh minimum worth it?</a></li></ul>
  <p class="text-xs text-slate-400 mt-8"><em>For education only, not investment advice or a recommendation to buy any scheme. Figures are from Tickertape's fund data and can lag the fund houses' own disclosures; check the scheme documents before investing. SIFs need a minimum investment of ₹10 lakh and carry higher risk than most mutual funds.</em></p>
</main>
{FOOTER}
{JS}
</body>
</html>'''
open(os.path.join(ROOT, 'static/sif-screener.html'), 'w', encoding='utf-8').write(page)
print(f'sif-screener.html: {N} schemes, {len(HOUSES)} houses, ₹{TOT:,.0f} cr; best 1y {best1["name"] if best1 else None}')
