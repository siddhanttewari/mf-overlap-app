"""Build "which mutual funds hold this stock" pages from snapshot.py.

Writes static/stocks/<slug>.html for every company held by at least MIN_FUNDS tracked funds,
static/stocks.html (search + top stocks) and static/data/stocks-list.json (for the search box),
and updates the /stocks entries in static/sitemap.xml. Run from the repo root after
`python3 scripts/tt_pipeline.py build`, so pages follow the latest holdings.
"""
import json, os, re, html, base64, datetime, collections, importlib.util
from urllib.parse import quote

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://www.overlapiq.in'
MIN_FUNDS = 3
TODAY = datetime.date.today().isoformat()

SRC = open(os.path.join(ROOT, 'scripts/build_reit_pages.py'), encoding='utf-8').read()
AS_OF = TODAY
exec(SRC[SRC.index('HEAD_COMMON = '):SRC.index('def ld(obj)')], globals())
HEAD_COMMON = HEAD_COMMON.replace('/js/track.js?v=4', '/js/track.js?v=7')
HEADER = HEADER.replace('<a href="/reits" class="text-violet-600 hover:text-indigo-700 font-semibold">REITs</a>',
                        '<a href="/stocks" class="text-violet-600 hover:text-indigo-700 font-semibold">Stocks</a>')
FOOTER = FOOTER.replace('<a href="/reits" class="text-indigo-600 hover:underline">REIT Hub</a>', '<a href="/stocks" class="text-indigo-600 hover:underline">Stocks in Funds</a>')

app_src = open(os.path.join(ROOT, 'app.py'), encoding='utf-8').read()
ns = {}; exec(app_src[app_src.index('import re\n\n_JUNK'):app_src.index('_CLEAN_STATS')], ns)
clean_holdings = ns['clean_holdings']
spec = importlib.util.spec_from_file_location('snap', os.path.join(ROOT, 'snapshot.py'))
snap = importlib.util.module_from_spec(spec); spec.loader.exec_module(snap)

def e(s): return html.escape(str(s), quote=True)
def slugify(n):
    return re.sub(r'[^a-z0-9]+', '-', n.lower().replace('&', 'and')).strip('-')
def shown(n): return re.sub(r'\s+(Ltd|Limited)\.?$', '', n).strip()
def stock_slug(n): return slugify(shown(n))

FUNDS = {}
for fid, s in snap.SNAPSHOT_SCHEMES.items():
    if not (-1000 < fid < 0):
        continue
    h, _ = clean_holdings(s['holdings'].items())
    if len(h) < 5:
        continue
    FUNDS[fid] = {'id': fid, 'name': s['name'], 'amc': s.get('amc', '').replace(' Mutual Fund', ''), 'cat': s.get('category', ''),
                  'month': s.get('month', snap.SNAPSHOT_DATE), 'full': s.get('source') == 'tickertape', 'h': h}
NF = len(FUNDS); NFULL = sum(f['full'] for f in FUNDS.values())
fo_pages = {f[:-5] for f in os.listdir(os.path.join(ROOT, 'static/fund-overlap'))} if os.path.isdir(os.path.join(ROOT, 'static/fund-overlap')) else set()

BY = collections.defaultdict(list)
for fid, f in FUNDS.items():
    for name, w in f['h'].items():
        if w > 0:
            BY[name].append((w, fid))
# merge spellings that share a slug (e.g. "Infosys Ltd" vs "Infosys Limited")
MERGED = collections.defaultdict(dict)
LABEL = {}
for name, lst in BY.items():
    sl = stock_slug(name)
    if not sl:
        continue
    for w, fid in lst:
        MERGED[sl][fid] = MERGED[sl].get(fid, 0) + w
    if len(lst) > len(BY.get(LABEL.get(sl, ''), [])):
        LABEL[sl] = name
STOCKS = {sl: sorted(((w, fid) for fid, w in d.items()), reverse=True) for sl, d in MERGED.items() if len(d) >= MIN_FUNDS}
order = sorted(STOCKS, key=lambda sl: -len(STOCKS[sl]))
MONTH = max((f['month'] for f in FUNDS.values()), key=lambda m: datetime.datetime.strptime(m, '%b %Y'))

def link_p(fids):
    rows = [[fid, FUNDS[fid]['name'], FUNDS[fid]['amc'] + ' Mutual Fund', FUNDS[fid]['cat']] for fid in fids]
    b = base64.b64encode(json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).decode()
    return '/?p=' + quote(b, safe='')

def ld(o): return '<script type="application/ld+json">' + json.dumps(o, ensure_ascii=False) + '</script>'

STYLE = '''<style>.rw{max-width:1000px} .bar{height:6px;border-radius:3px;background:#e0e7ff;margin-top:4px;min-width:40px} .bar i{display:block;height:6px;border-radius:3px;background:#6366f1}
#q{width:100%;border:1px solid #cbd5e1;border-radius:12px;padding:12px 14px;font-size:16px;background:#fff} #sug a{display:flex;justify-content:space-between;padding:9px 12px;border-bottom:1px solid #f1f5f9;color:#0f172a} #sug a:hover{background:#eef2ff}
.grid3{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:6px 18px;font-size:14px}</style>'''

SEARCH_JS = '''<script>(function(){var L=null,box=document.getElementById('q'),sug=document.getElementById('sug');
function load(cb){if(L)return cb();fetch('/data/stocks-list.json?v=__V__').then(function(r){return r.json()}).then(function(d){L=d.stocks;cb()}).catch(function(){})}
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function show(){var q=box.value.trim().toLowerCase();if(q.length<2){sug.innerHTML='';return}
load(function(){var m=L.filter(function(s){return s[0].toLowerCase().indexOf(q)>-1}).slice(0,8);
sug.innerHTML=m.length?m.map(function(s){return '<a href="/stocks/'+s[1]+'" data-track="stock-search-result"><span>'+esc(s[0])+'</span><span class="text-slate-500 text-sm">'+s[2]+' funds</span></a>'}).join(''):'<div class="p-3 text-sm text-slate-500">No company held by at least __MIN__ of the funds we track matches that.</div>'})}
var t;box.addEventListener('input',function(){clearTimeout(t);t=setTimeout(show,120)});box.addEventListener('focus',function(){load(function(){})});
box.addEventListener('keydown',function(ev){if(ev.key==='Enter'){var a=sug.querySelector('a');if(a){try{window.oiqTrack&&window.oiqTrack('stock_search',{q:box.value.slice(0,40)})}catch(e){};location.href=a.href}}});})();</script>'''.replace('__V__', TODAY).replace('__MIN__', str(MIN_FUNDS))

SEARCH_BOX = '<div class="rc" style="padding:14px"><label for="q" class="rk" style="display:block;margin-bottom:6px">Search a company</label><input id="q" type="search" autocomplete="off" placeholder="e.g. HDFC Bank, Zomato, Infosys"><div id="sug"></div></div>'

def coverage_note():
    return (f'Based on the {NF} Indian equity and hybrid funds we track ({NFULL} with complete portfolios, the rest with their largest holdings only). '
            f'Coverage grows every day as we add funds, so a fund missing here may simply not be loaded yet.')

def stock_page(sl):
    lst = STOCKS[sl]; label = shown(LABEL[sl]); n = len(lst)
    url = f'{SITE}/stocks/{sl}'
    top = lst[0]; avg = sum(w for w, _ in lst) / n
    cats = collections.Counter(FUNDS[f]['cat'] for _, f in lst)
    amcs = len({FUNDS[f]['amc'] for _, f in lst})
    title = f'Mutual Funds Holding {label} ({MONTH}): {n} Funds and Their Stake'
    desc = (f'{n} mutual funds hold {label} as of {MONTH}. {FUNDS[top[1]]["name"]} has the most at {top[0]:.2f}% of its portfolio. '
            f'See every fund, its weight and category.')
    if len(desc) > 160: desc = desc[:157].rsplit(' ', 1)[0] + '…'
    mx = top[0]
    rows = ''
    for i, (w, fid) in enumerate(lst, 1):
        f = FUNDS[fid]; fs = slugify(f['name'])
        nm = f'<a class="rl" href="/fund-overlap/{fs}">{e(f["name"])}</a>' if fs in fo_pages else e(f['name'])
        rows += (f'<tr><td class="n">{i}</td><td>{nm}<div class="sub" style="font-size:12px;color:#64748b">{e(f["amc"])}</div></td><td>{e(f["cat"])}</td>'
                 f'<td class="n"><b>{w:.2f}%</b><div class="bar"><i style="width:{max(4, w / mx * 100):.0f}%"></i></div></td></tr>')
    answer = (f'{n} of the {NF} mutual funds we track hold {label} ({MONTH} portfolios). The biggest stake is in {FUNDS[top[1]]["name"]}, '
              f'where it makes up {top[0]:.2f}% of the fund. Across these funds it averages {avg:.2f}% of the portfolio, spread over {amcs} fund houses '
              f'and mostly in {", ".join(c for c, _ in cats.most_common(2))} funds.')
    faqs = [(f'Which mutual funds hold {label}?', f'{n} of the funds we track, led by ' + ', '.join(f'{FUNDS[f]["name"]} ({w:.2f}%)' for w, f in lst[:3]) + f'. The full list with each fund\'s stake is on this page ({MONTH} portfolios).'),
            (f'Which fund has the highest holding in {label}?', f'{FUNDS[top[1]]["name"]}, at {top[0]:.2f}% of its portfolio as of {MONTH}.'),
            (f'If I own several of these funds, am I overexposed to {label}?', f'Possibly. Your real exposure is each fund\'s stake times what you have in that fund, added up. Use the free overlap checker to see your combined exposure across the funds you hold.')]
    cmp_ids = [f for _, f in lst[:4]]
    others = [s for s in order if s != sl][:12]
    body = f'''<!DOCTYPE html>
<html lang="en">
<head>
{HEAD_COMMON}
<title>{e(title)} | OverlapIQ</title>
<meta name="description" content="{e(desc)}" />
<link rel="canonical" href="{url}" />
<meta property="og:type" content="article" /><meta property="og:url" content="{url}" />
<meta property="og:title" content="{e(title)}" /><meta property="og:description" content="{e(desc)}" />
{ld({"@context":"https://schema.org","@type":"Dataset","name":f"Mutual funds holding {label}","description":desc,"url":url,"dateModified":TODAY,"creator":{"@type":"Organization","name":"OverlapIQ"},"variableMeasured":"Portfolio weight (%)"})}
{ld({"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":1,"name":"Home","item":SITE+"/"},{"@type":"ListItem","position":2,"name":"Stocks in mutual funds","item":SITE+"/stocks"},{"@type":"ListItem","position":3,"name":label,"item":url}]})}
{ld({"@context":"https://schema.org","@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faqs]})}
{STYLE}
</head>
<body>
{HEADER}
<main class="rw">
  <nav class="text-sm text-slate-500 mb-4"><a href="/" class="hover:text-indigo-600">Home</a> <span class="mx-1">›</span> <a href="/stocks" class="hover:text-indigo-600">Stocks in mutual funds</a> <span class="mx-1">›</span> <span class="text-slate-700">{e(label)}</span></nav>
  <div class="text-xs font-semibold mb-2"><span class="bg-indigo-50 text-indigo-700 px-2 py-0.5 rounded-full">Fund holdings</span> <span class="text-slate-400 ml-1">{MONTH} portfolios · updated {datetime.date.fromisoformat(TODAY).strftime('%-d %b %Y')}</span></div>
  <h1 class="text-3xl sm:text-4xl font-extrabold text-slate-900 leading-tight mb-2">Mutual funds holding {e(label)}</h1>
  <div class="bg-slate-50 border-l-4 border-indigo-500 p-4 my-5 text-sm rounded"><p class="font-semibold text-indigo-900 mb-1">📊 Direct answer</p><p class="text-slate-700 m-0">{e(answer)}</p></div>
  <div class="rs" style="grid-template-columns:repeat(3,minmax(0,1fr))">
    <div class="rc"><div class="rk">Funds holding it</div><div class="rv">{n}</div><div class="rn">of {NF} tracked</div></div>
    <div class="rc"><div class="rk">Highest stake</div><div class="rv">{top[0]:.2f}%</div><div class="rn">{e(FUNDS[top[1]]["name"])}</div></div>
    <div class="rc"><div class="rk">Average stake</div><div class="rv">{avg:.2f}%</div><div class="rn">across {amcs} fund houses</div></div>
  </div>
  <div class="rhero"><p><b>Hold more than one of these funds?</b> You may own more {e(label)} than you think. <a href="{link_p(cmp_ids)}" data-track="stock-to-overlap" style="color:#fff;text-decoration:underline">Check the overlap of the top {len(cmp_ids)} holders →</a> or add your own funds in the <a href="/#analyzer" style="color:#fff;text-decoration:underline">overlap checker</a>.</p></div>
  <h2 class="rh2">Every fund holding {e(label)}</h2>
  <div class="rc rx"><table class="rt" style="min-width:560px"><thead><tr><th class="n">#</th><th>Fund</th><th>Category</th><th class="n">Stake in fund</th></tr></thead><tbody>{rows}</tbody></table>
  <p class="rn" style="margin-top:8px">Stake is the share of each fund's portfolio in {e(label)}, from the fund's latest disclosed portfolio ({MONTH}). {coverage_note()}</p></div>
  <h2 class="rh2">Questions people ask</h2>
  {''.join(f'<details class="rf"><summary>{e(q)}</summary><div>{e(a)}</div></details>' for q, a in faqs)}
  <h2 class="rh2">Look up another company</h2>
  {SEARCH_BOX}
  <div class="grid3" style="margin-top:12px">{''.join(f'<a class="rl" href="/stocks/{s}">{e(shown(LABEL[s]))}</a>' for s in others)}</div>
  <p class="text-xs text-slate-400 mt-8"><em>For education only, not investment advice. Holdings come from fund portfolio disclosures via Tickertape and older public data, and can be a month or more old. Check the fund's own factsheet before deciding.</em></p>
</main>
{FOOTER}
{SEARCH_JS}
</body>
</html>'''
    open(os.path.join(ROOT, 'static/stocks', sl + '.html'), 'w', encoding='utf-8').write(body)

def hub():
    url = f'{SITE}/stocks'
    title = f'Which Mutual Funds Hold a Stock? Search {len(STOCKS):,} Companies ({MONTH})'
    desc = f'Type any company to see every mutual fund that holds it and how big its stake is. Covers {NF} Indian equity and hybrid funds, {MONTH} portfolios.'
    top = order[:60]
    lis = ''.join(f'<a class="rl" href="/stocks/{s}">{e(shown(LABEL[s]))} <span class="text-slate-400">({len(STOCKS[s])})</span></a>' for s in top)
    body = f'''<!DOCTYPE html>
<html lang="en">
<head>
{HEAD_COMMON}
<title>{e(title)} | OverlapIQ</title>
<meta name="description" content="{e(desc)}" />
<link rel="canonical" href="{url}" />
<meta property="og:type" content="website" /><meta property="og:url" content="{url}" />
<meta property="og:title" content="{e(title)}" /><meta property="og:description" content="{e(desc)}" />
{ld({"@context":"https://schema.org","@type":"WebApplication","name":"Stock in mutual funds finder","url":url,"applicationCategory":"FinanceApplication","operatingSystem":"Any","description":desc,"offers":{"@type":"Offer","price":"0","priceCurrency":"INR"}})}
{STYLE}
</head>
<body>
{HEADER}
<main class="rw">
  <div class="text-xs font-semibold mb-2"><span class="bg-indigo-50 text-indigo-700 px-2 py-0.5 rounded-full">Free tool</span> <span class="text-slate-400 ml-1">{MONTH} portfolios · {NF} funds</span></div>
  <h1 class="text-3xl sm:text-4xl font-extrabold text-slate-900 leading-tight mb-2">Which mutual funds hold this stock?</h1>
  <p class="text-lg text-slate-600 mb-4">Type a company to see every fund that owns it, and how much of each fund it makes up.</p>
  {SEARCH_BOX}
  <h2 class="rh2">Most widely held companies</h2>
  <div class="grid3">{lis}</div>
  <p class="rn" style="margin-top:12px">Number in brackets: funds holding it. {coverage_note()}</p>
  <h2 class="rh2">Why this matters</h2>
  <ul class="rul"><li>If your funds all hold the same big companies, you are less diversified than the number of funds suggests.</li><li>A stock you like may already be a large part of your portfolio through your funds. Check before buying it directly.</li><li>Use the <a class="rl" href="/#analyzer">overlap checker</a> to see exactly how much your funds share.</li></ul>
</main>
{FOOTER}
{SEARCH_JS}
</body>
</html>'''
    open(os.path.join(ROOT, 'static/stocks.html'), 'w', encoding='utf-8').write(body)

os.makedirs(os.path.join(ROOT, 'static/stocks'), exist_ok=True)
for fn in os.listdir(os.path.join(ROOT, 'static/stocks')):
    if fn.endswith('.html') and fn[:-5] not in STOCKS:
        os.remove(os.path.join(ROOT, 'static/stocks', fn))
for sl in order:
    stock_page(sl)
hub()
json.dump({'month': MONTH, 'stocks': [[shown(LABEL[s]), s, len(STOCKS[s])] for s in order]},
          open(os.path.join(ROOT, 'static/data/stocks-list.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
# sitemap: replace the /stocks block
sm_p = os.path.join(ROOT, 'static/sitemap.xml'); sm = open(sm_p, encoding='utf-8').read()
sm = re.sub(r'<url><loc>https://www\.overlapiq\.in/stocks[^<]*</loc>.*?</url>\n?', '', sm)
block = f'<url><loc>{SITE}/stocks</loc><lastmod>{TODAY}</lastmod><priority>0.9</priority></url>\n' + ''.join(
    f'<url><loc>{SITE}/stocks/{s}</loc><lastmod>{TODAY}</lastmod><priority>0.6</priority></url>\n' for s in order)
sm = sm.replace('</urlset>', block + '</urlset>')
open(sm_p, 'w', encoding='utf-8').write(sm)
print(f'stocks: {len(STOCKS)} pages from {NF} funds ({NFULL} full); month {MONTH}')
