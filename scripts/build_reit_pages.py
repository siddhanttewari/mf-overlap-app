"""Build the per-REIT pages and the REIT yield tracker from static/data/reits.json.

Run from the repo root:  python3 scripts/build_reit_pages.py
Writes static/reits/<slug>.html for each REIT and static/reits/yields.html.
Refresh the JSON (prices, distributions, latest-quarter facts) and re-run.
"""
import json, html, datetime, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = json.load(open(os.path.join(ROOT, 'static/data/reits.json'), encoding='utf-8'))
OUT = os.path.join(ROOT, 'static/reits')
os.makedirs(OUT, exist_ok=True)
SITE = 'https://www.overlapiq.in'

def dt(s): return datetime.date.fromisoformat(s)
def nice(s): return dt(s).strftime('%-d %b %Y')
def inr(v, d=0): return '₹' + (f'{v:,.{d}f}')
def pct(v, d=1): return ('+' if v > 0 else ('−' if v < 0 else '')) + f'{abs(v):.{d}f}%'
def e(s): return html.escape(s, quote=True)

AS_OF = nice(D['asOf'])
WSTART = dt(D['windowStart'])

def metrics(r):
    dist = sorted(r['dist'], key=lambda x: x[0], reverse=True)
    latest = dist[0][1]
    fwd = latest * 4 / r['price'] * 100
    window = [a for d, a in dist if dt(d) >= WSTART]
    ttm = sum(window) if len(window) == 4 else None
    trail = ttm / r['price'] * 100 if ttm else None
    if r.get('priceYearAgo'):
        tr = (r['price'] - r['priceYearAgo'] + sum(window)) / r['priceYearAgo'] * 100
        tr_label = '1-year total return'
    else:
        tr = (r['price'] - r['issuePrice'] + sum(window)) / r['issuePrice'] * 100
        tr_label = 'Return since listing'
    per_lakh = 100000 / r['price'] * latest
    return dict(dist=dist, latest=latest, fwd=fwd, trail=trail, ttm=ttm, tr=tr, tr_label=tr_label, per_lakh=per_lakh)

M = {r['slug']: metrics(r) for r in D['reits']}

HEAD_COMMON = '''<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<meta name="robots" content="index, follow, max-snippet:-1, max-image-preview:large" />
<meta property="og:site_name" content="OverlapIQ" />
<meta name="twitter:card" content="summary_large_image" />
<script async src="https://www.googletagmanager.com/gtag/js?id=G-N1QH6QYEC9"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('js',new Date());gtag('config','G-N1QH6QYEC9');</script>
<link rel="stylesheet" href="/css/site.css?v=48b1e08d">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="icon" type="image/svg+xml" href='data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><defs><linearGradient id="fa" x1="0%25" y1="0%25" x2="100%25" y2="100%25"><stop offset="0%25" stop-color="%236366f1"/><stop offset="100%25" stop-color="%233b82f6"/></linearGradient><linearGradient id="fb" x1="0%25" y1="0%25" x2="100%25" y2="100%25"><stop offset="0%25" stop-color="%23a855f7"/><stop offset="100%25" stop-color="%23ec4899"/></linearGradient></defs><circle cx="14" cy="20" r="11" fill="url(%23fa)" opacity=".85"/><circle cx="26" cy="20" r="11" fill="url(%23fb)" opacity=".85"/></svg>' />
<style>
html,body{font-family:'Inter',sans-serif}body{background:linear-gradient(180deg,#f8fafc 0%,#eef2ff 100%);min-height:100vh;color:#1e293b}
.rw{max-width:960px;margin:0 auto;padding:24px 20px 64px}
.rc{background:#fff;border:1px solid #e2e8f0;border-radius:16px;padding:18px}
.rs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}@media(max-width:760px){.rs{grid-template-columns:repeat(2,minmax(0,1fr))}}
.rs .rc{padding:14px}.rk{font-size:12px;color:#64748b;font-weight:600}.rv{font-size:22px;font-weight:800;color:#0f172a;margin-top:2px}.rn{font-size:12px;color:#64748b;margin-top:2px}
.rh2{font-size:22px;font-weight:800;color:#0f172a;margin:32px 0 10px}.rp{font-size:15px;line-height:1.7;color:#334155;margin:0 0 12px}
.rt{width:100%;border-collapse:collapse;font-size:14px}.rt th{text-align:left;color:#64748b;font-weight:600;padding:8px 10px 8px 0;border-bottom:1px solid #e2e8f0}.rt td{padding:8px 10px 8px 0;border-bottom:1px solid #f1f5f9;color:#334155;vertical-align:top}
.rt tr.me td{background:#eef2ff;font-weight:600}.rx{overflow-x:auto}.rl{color:#4f46e5;text-decoration:underline}
.rhero{background:linear-gradient(135deg,#4f46e5,#7c3aed 60%,#c026d3);color:#fff;border-radius:16px;padding:20px;margin:18px 0}.rhero p{margin:0;color:#e0e7ff;font-size:15px;line-height:1.6}.rhero b{color:#fff}
ul.rul{padding-left:20px;list-style:disc;font-size:15px;line-height:1.7;color:#334155}
details.rf{border:1px solid #e2e8f0;border-radius:12px;background:#fff;margin-bottom:10px}details.rf summary{cursor:pointer;padding:14px 16px;font-weight:600;color:#0f172a}details.rf div{padding:0 16px 14px;color:#475569;font-size:14px;line-height:1.6}
</style>
<script defer src="/js/track.js?v=4"></script>'''

HEADER = '''<header class="border-b border-slate-200/70 bg-white/85 backdrop-blur-sm sticky top-0 z-30">
  <div class="max-w-6xl mx-auto px-5 py-4 flex items-center justify-between">
    <a href="/" class="flex items-center gap-3">
      <svg class="w-9 h-9" viewBox="0 0 40 40"><defs><linearGradient id="g1" x1="0%" y1="0%" x2="100%" y2="100%"><stop offset="0%" stop-color="#6366f1"/><stop offset="100%" stop-color="#3b82f6"/></linearGradient><linearGradient id="g2" x1="0%" y1="0%" x2="100%" y2="100%"><stop offset="0%" stop-color="#a855f7"/><stop offset="100%" stop-color="#ec4899"/></linearGradient></defs><circle cx="14" cy="20" r="11" fill="url(#g1)" opacity="0.85"/><circle cx="26" cy="20" r="11" fill="url(#g2)" opacity="0.85"/></svg>
      <span class="text-xl font-bold bg-gradient-to-r from-indigo-600 via-violet-600 to-pink-500 bg-clip-text text-transparent">OverlapIQ</span>
    </a>
    <nav class="flex gap-4 text-sm">
      <a href="/" class="text-slate-600 hover:text-indigo-600 font-medium">Analyzer</a>
      <a href="/blog" class="text-indigo-600 font-semibold">Blog</a><a href="/reits" class="text-violet-600 hover:text-indigo-700 font-semibold">REITs</a>
    </nav>
  </div>
</header>'''

FOOTER = '''<footer class="max-w-3xl mx-auto px-5 py-8 border-t border-slate-200 text-xs text-slate-500 text-center">
  <a href="/" class="text-indigo-600 hover:underline">← OverlapIQ Analyzer</a> · <a href="/reits" class="text-indigo-600 hover:underline">REIT Hub</a> · <a href="/blog" class="text-indigo-600 hover:underline">All Posts</a> · <a href="/privacy" class="text-indigo-600 hover:underline">Privacy</a>
</footer>'''

DISCLAIMER = f'<p class="text-xs text-slate-400 mt-8"><em>For education only, not investment advice or a recommendation to buy or sell any REIT. Prices are NSE closing prices on {AS_OF}; distributions from exchange records via Tickertape; quarterly facts from each REIT\'s results and filings. Yields and returns are our own calculations, before tax, and change every trading day. Past distributions do not guarantee future ones.</em></p>'

def ld(obj): return '<script type="application/ld+json">' + json.dumps(obj, ensure_ascii=False) + '</script>'

def peer_table(current=None):
    rows = ''
    order = sorted(D['reits'], key=lambda r: -M[r['slug']]['fwd'])
    for r in order:
        m = M[r['slug']]
        me = ' class="me"' if r['slug'] == current else ''
        name = r['short'] if r['slug'] == current else f'<a class="rl" href="/reits/{r["slug"]}">{r["short"]}</a>'
        rows += (f'<tr{me}><td>{name}</td><td>{r["sector"]}</td><td>{inr(r["price"],2)}</td><td>{m["latest"]:g}</td>'
                 f'<td>{m["fwd"]:.1f}%</td><td>{"—" if m["trail"] is None else f"{m["trail"]:.1f}%"}</td><td>{pct(m["tr"])}{"" if r.get("priceYearAgo") else "*"}</td></tr>')
    return ('<div class="rc rx"><table class="rt" style="min-width:680px"><thead><tr><th>REIT</th><th>Sector</th><th>Price</th><th>Latest payout (₹)</th>'
            '<th>Yield: latest × 4</th><th>Yield: last 12 months</th><th>1-year total return</th></tr></thead><tbody>' + rows +
            f'</tbody></table><p class="rn" style="margin-top:8px">NSE closing prices on {AS_OF}. Sorted by yield. *Bagmane: since its May 2026 listing at ₹100. Total return = price change plus distributions, before tax, not reinvested.</p></div>')

def reit_page(r):
    m = M[r['slug']]; url = f'{SITE}/reits/{r["slug"]}'
    title = f'{r["searchName"]} Dividend: Yield, Payout History and Tax (Dec 2026)'
    desc = (f'{r["short"]} REIT at {inr(r["price"],2)}: {m["fwd"]:.1f}% yield on its latest ₹{m["latest"]:g} payout, every distribution since listing, '
            f'what part is tax-free and how it compares with India\'s other 5 REITs.')
    if len(desc) > 160: desc = desc[:157].rsplit(' ', 1)[0] + '…'
    dist_rows = ''
    for i, (d, a) in enumerate(m['dist']):
        yago = next((b for dd, b in m['dist'] if 350 <= (dt(d) - dt(dd)).days <= 380), None)
        chg = pct((a / yago - 1) * 100) if yago else '—'
        dist_rows += f'<tr><td>{nice(d)}</td><td>₹{a:g}</td><td>{chg}</td></tr>'
    split = r['split']; tot = sum(x[1] for x in split['rows'])
    split_rows = ''.join(f'<tr><td>{e(k)}</td><td>₹{v:.2f}</td><td>{v/tot*100:.0f}%</td><td>{tax_note(k)}</td></tr>' for k, v in split['rows'])
    last_feb = next((d for d, a in m['dist'] if dt(d).month in (1, 2)), None)
    next_line = (f'REITs pay every quarter. {r["short"]}\'s next payout, for October to December 2026, is usually announced with its results in late January or early February'
                 + (f'; last year the ex-date was {nice(last_feb)}.' if last_feb else '.'))
    faqs = [
        (f'What is the dividend yield of {r["name"]}?', f'At ₹{r["price"]:.2f} on {AS_OF}, {r["short"]}\'s latest quarterly payout of ₹{m["latest"]:g} works out to about {m["fwd"]:.1f}% a year.' + (f' On the ₹{m["ttm"]:.2f} it actually paid over the last 12 months, the yield is {m["trail"]:.1f}%.' if m['trail'] else '') + ' Yield moves with the unit price, so recalculate with today\'s price.'),
        (f'Is the {r["short"]} REIT dividend taxable?', f'Only parts of it. From 1 April 2026 the dividend part of a REIT payout is tax-free for unitholders. Interest is taxed at your slab rate, and repayment of debt is generally not taxed when received but is set against what you paid for the units. In {split["label"]}, {split_part_text(split)}.'),
        (f'When does {r["short"]} pay its distribution?', next_line + ' You need to hold units before the ex-date to receive it.'),
        (f'How much will I earn from ₹1 lakh in {r["short"]}?', f'At the latest payout and price, ₹1 lakh buys about {100000/r["price"]:.0f} units, which would earn about {inr(m["per_lakh"])} a quarter, or about {inr(m["per_lakh"]*4)} a year, before tax. Payouts can rise or fall.'),
    ]
    faq_html = ''.join(f'<details class="rf"><summary>{e(q)}</summary><div>{e(a)}</div></details>' for q, a in faqs)
    src = ''.join(f'<li><a class="rl" href="{u}" rel="nofollow noopener" target="_blank">{e(n)}</a></li>' for n, u in r['sources'])
    src += f'<li><a class="rl" href="https://www.tickertape.in/" rel="nofollow noopener" target="_blank">Tickertape: distribution history and 52-week prices</a></li><li><a class="rl" href="https://www.nseindia.com/get-quotes/equity?symbol={r["nse"]}" rel="nofollow noopener" target="_blank">NSE: {r["nse"]} price</a></li>'
    others = [x for x in D['reits'] if x['slug'] != r['slug']]
    body = f'''<!DOCTYPE html>
<html lang="en">
<head>
{HEAD_COMMON}
<title>{e(title)} | OverlapIQ</title>
<meta name="description" content="{e(desc)}" />
<link rel="canonical" href="{url}" />
<meta property="og:type" content="article" /><meta property="og:url" content="{url}" />
<meta property="og:title" content="{e(title)}" /><meta property="og:description" content="{e(desc)}" />
{ld({"@context":"https://schema.org","@type":"Article","headline":title,"description":desc,"url":url,"datePublished":"2026-12-13","dateModified":D['asOf'],"author":{"@type":"Organization","name":"OverlapIQ"},"publisher":{"@type":"Organization","name":"OverlapIQ","url":SITE}})}
{ld({"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":1,"name":"Home","item":SITE+"/"},{"@type":"ListItem","position":2,"name":"REIT Hub","item":SITE+"/reits"},{"@type":"ListItem","position":3,"name":r['name'],"item":url}]})}
{ld({"@context":"https://schema.org","@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faqs]})}
</head>
<body>
{HEADER}
<main class="rw">
  <nav class="text-sm text-slate-500 mb-4"><a href="/" class="hover:text-indigo-600">Home</a> <span class="mx-1">›</span> <a href="/reits" class="hover:text-indigo-600">REIT Hub</a> <span class="mx-1">›</span> <span class="text-slate-700">{e(r["short"])}</span></nav>
  <div class="text-xs font-semibold mb-2"><span class="bg-indigo-50 text-indigo-700 px-2 py-0.5 rounded-full">REIT data</span> <span class="text-slate-400 ml-1">NSE: {r["nse"]} · Prices as of {AS_OF} · Results: {D["quarter"]}</span></div>
  <h1 class="text-3xl sm:text-4xl font-extrabold text-slate-900 leading-tight mb-2">{e(r["name"])}: yield, payouts and tax</h1>
  <p class="text-lg text-slate-600 mb-4">{e(r["intro"])} Listed {r["listed"]}.</p>
  <div class="rs">
    <div class="rc"><div class="rk">Unit price</div><div class="rv">{inr(r["price"],2)}</div><div class="rn">52-week {inr(r["low52"])}–{inr(r["high52"])}</div></div>
    <div class="rc"><div class="rk">Yield (latest × 4)</div><div class="rv">{m["fwd"]:.1f}%</div><div class="rn">on ₹{m["latest"]:g} a quarter</div></div>
    <div class="rc"><div class="rk">Yield (last 12 months)</div><div class="rv">{"—" if m["trail"] is None else f"{m['trail']:.1f}%"}</div><div class="rn">{"listed under a year ago" if m["trail"] is None else f"₹{m['ttm']:.2f} paid"}</div></div>
    <div class="rc"><div class="rk">{m["tr_label"]}</div><div class="rv">{pct(m["tr"])}</div><div class="rn">price change + payouts</div></div>
  </div>
  <div class="rhero"><p><b>₹1 lakh in {e(r["short"])}</b> buys about {100000/r["price"]:.0f} units and, at the latest payout, would earn about <b>{inr(m["per_lakh"])} a quarter</b> ({inr(m["per_lakh"]*4)} a year) before tax. <a href="/reits/yields" style="color:#fff;text-decoration:underline">Compare all six REITs →</a></p></div>

  <h2 class="rh2">Latest results: {D["quarter"]}</h2>
  <ul class="rul">{''.join(f'<li>{e(f)}</li>' for f in r["facts"])}</ul>

  <h2 class="rh2">What part of the payout is tax-free?</h2>
  <p class="rp">A REIT payout is a mix of parts that are taxed differently. Since 1 April 2026 the dividend part is tax-free for unitholders. Here is {e(r["short"])}'s latest split we could verify ({e(split["label"])}):</p>
  <div class="rc rx"><table class="rt" style="min-width:560px"><thead><tr><th>Part</th><th>Per unit</th><th>Share</th><th>How it is taxed</th></tr></thead><tbody>{split_rows}</tbody></table><p class="rn" style="margin-top:8px">{e(split["note"])} Full rules in our <a class="rl" href="/blog/reit-taxation-guide">REIT tax guide</a>.</p></div>

  <h2 class="rh2">Every distribution</h2>
  <p class="rp">Each payout by ex-date (you must hold units before this date to receive it), with the change on the same quarter a year earlier.</p>
  <div class="rc rx"><table class="rt" style="min-width:420px"><thead><tr><th>Ex-date</th><th>Per unit</th><th>vs a year earlier</th></tr></thead><tbody>{dist_rows}</tbody></table></div>
  <p class="rp" style="margin-top:12px">{e(next_line)}</p>

  <h2 class="rh2">{e(r["short"])} vs India's other REITs</h2>
  {peer_table(r["slug"])}

  <h2 class="rh2">Questions people ask</h2>
  {faq_html}

  <h2 class="rh2">Keep reading</h2>
  <ul class="rul"><li><a class="rl" href="/reits/income-calculator">REIT income calculator: what your money earns after tax</a></li><li><a class="rl" href="/reits/yields">REIT yields today: all six compared</a></li><li><a class="rl" href="/blog/comparing-india-reits">India's 6 REITs compared on Q2 FY27 results</a></li><li><a class="rl" href="/blog/reit-taxation-guide">How REIT payouts are taxed</a></li><li><a class="rl" href="/blog/reit-portfolio-allocation">How much of your portfolio to put in REITs</a></li>{''.join(f'<li><a class="rl" href="/reits/{x["slug"]}">{e(x["name"])}</a></li>' for x in others)}</ul>
  <h2 class="rh2" style="font-size:16px">Sources</h2>
  <ul class="rul" style="font-size:13px">{src}</ul>
  {DISCLAIMER}
</main>
{FOOTER}
</body>
</html>'''
    open(os.path.join(OUT, r['slug'] + '.html'), 'w', encoding='utf-8').write(body)

def tax_note(k):
    k = k.lower()
    if k.startswith('dividend'): return 'Tax-free from FY27'
    if k.startswith('interest, dividend'): return 'Mixed: interest is taxed at your slab rate; dividend is tax-free'
    if k.startswith('interest,'): return 'Mixed: interest is taxed at your slab rate; repayment usually reduces your cost'
    if k.startswith('interest'): return 'Taxed at your slab rate; TDS deducted'
    if 'repayment' in k: return 'Usually not taxed when received; set against your cost'
    return 'Taxed at your slab rate'

def split_part_text(split):
    rows = split['rows']; tot = sum(v for _, v in rows)
    div = next((v for k, v in rows if k.lower().startswith('dividend')), None)
    if div is not None:
        return f'₹{div:g} of the ₹{tot:.2f} payout ({div/tot*100:.0f}%) was dividend'
    rep = next((v for k, v in rows if 'repayment' in k.lower()), None)
    return f'₹{rep:g} of the ₹{tot:.2f} payout was repayment of debt'

def yields_page():
    url = f'{SITE}/reits/yields'
    order = sorted(D['reits'], key=lambda r: -M[r['slug']]['fwd'])
    top, low = order[0], order[-1]
    title = 'REIT Yields in India Today (Dec 2026): All 6 REITs Compared'
    desc = f'Distribution yield, last 12 months\' payouts and 1-year total return for Embassy, Mindspace, Brookfield, Nexus, KRT and Bagmane at {AS_OF} prices.'
    best_tr = max(D['reits'], key=lambda r: M[r['slug']]['tr'] if r.get('priceYearAgo') else -99)
    worst_tr = min(D['reits'], key=lambda r: M[r['slug']]['tr'] if r.get('priceYearAgo') else 99)
    answer = (f'At NSE closing prices on {AS_OF}, India\'s six listed REITs yield between {M[low["slug"]]["fwd"]:.1f}% ({low["short"]}) and '
              f'{M[top["slug"]]["fwd"]:.1f}% ({top["short"]}) a year on their latest quarterly payout. Over the past year, total returns including payouts ranged from '
              f'{pct(M[worst_tr["slug"]]["tr"])} ({worst_tr["short"]}) to {pct(M[best_tr["slug"]]["tr"])} ({best_tr["short"]}).')
    faqs = [
        ('Which REIT has the highest yield in India?', f'{top["name"]}, at about {M[top["slug"]]["fwd"]:.1f}% on its latest payout and {inr(top["price"],2)} unit price on {AS_OF}. A higher yield often reflects a lower unit price, so check the 1-year total return and leverage too.'),
        ('What is a good REIT yield in India?', f'India\'s REITs currently yield about {M[low["slug"]]["fwd"]:.1f}% to {M[top["slug"]]["fwd"]:.1f}% a year before tax. Part of that is now tax-free dividend, so compare after-tax income with fixed deposits rather than headline rates.'),
        ('Is REIT yield the same as return?', f'No. Yield is the payout divided by the price. Total return adds the change in unit price. Over the past year {worst_tr["short"]} paid a yield of about {M[worst_tr["slug"]]["trail"]:.1f}% but returned {pct(M[worst_tr["slug"]]["tr"])} overall because its price fell.'),
    ]
    body = f'''<!DOCTYPE html>
<html lang="en">
<head>
{HEAD_COMMON}
<title>{e(title)} | OverlapIQ</title>
<meta name="description" content="{e(desc)}" />
<link rel="canonical" href="{url}" />
<meta property="og:type" content="article" /><meta property="og:url" content="{url}" />
<meta property="og:title" content="{e(title)}" /><meta property="og:description" content="{e(desc)}" />
{ld({"@context":"https://schema.org","@type":"Dataset","name":"Indian REIT distribution yields","description":desc,"url":url,"dateModified":D['asOf'],"creator":{"@type":"Organization","name":"OverlapIQ"},"temporalCoverage":f"{D['windowStart']}/{D['asOf']}","variableMeasured":["Distribution yield","Trailing 12-month yield","1-year total return"]})}
{ld({"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":1,"name":"Home","item":SITE+"/"},{"@type":"ListItem","position":2,"name":"REIT Hub","item":SITE+"/reits"},{"@type":"ListItem","position":3,"name":"REIT yields","item":url}]})}
{ld({"@context":"https://schema.org","@type":"FAQPage","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in faqs]})}
</head>
<body>
{HEADER}
<main class="rw">
  <nav class="text-sm text-slate-500 mb-4"><a href="/" class="hover:text-indigo-600">Home</a> <span class="mx-1">›</span> <a href="/reits" class="hover:text-indigo-600">REIT Hub</a> <span class="mx-1">›</span> <span class="text-slate-700">REIT yields</span></nav>
  <div class="text-xs font-semibold mb-2"><span class="bg-indigo-50 text-indigo-700 px-2 py-0.5 rounded-full">Updated {AS_OF}</span></div>
  <h1 class="text-3xl sm:text-4xl font-extrabold text-slate-900 leading-tight mb-2">REIT yields in India today</h1>
  <p class="text-lg text-slate-600 mb-4">All six listed REITs side by side: what each pays, what that means as a yield at today's price, and what investors actually earned over the past year.</p>
  <div class="bg-slate-50 border-l-4 border-indigo-500 p-4 my-5 text-sm rounded"><p class="font-semibold text-indigo-900 mb-1">📊 Direct answer</p><p class="text-slate-700 m-0">{e(answer)}</p></div>
  {peer_table()}
  <div class="rhero"><p><b>How much would you earn?</b> Enter an amount and your tax slab to see each REIT's income after tax, next to a bank FD. <a href="/reits/income-calculator" style="color:#fff;text-decoration:underline;font-weight:700">Open the REIT income calculator →</a></p></div>
  <h2 class="rh2">How to read this table</h2>
  <ul class="rul">
    <li><strong>Yield: latest × 4</strong> takes the most recent quarterly payout, multiplies it by four and divides by today's price. It shows what you would earn if payouts stay where they are.</li>
    <li><strong>Yield: last 12 months</strong> adds up the four payouts that actually went ex in the past year. It is lower when payouts have been rising.</li>
    <li><strong>1-year total return</strong> adds the change in unit price to those payouts. It is what an investor who bought a year ago actually made, before tax.</li>
    <li>Part of every payout is now tax-free dividend, and the share differs by REIT. See each REIT's page for its split.</li>
  </ul>
  <h2 class="rh2">Each REIT in detail</h2>
  <div class="rs" style="grid-template-columns:repeat(auto-fit,minmax(260px,1fr))">{''.join(f'<a class="rc" href="/reits/{r["slug"]}" style="display:block;text-decoration:none"><div class="rk">{e(r["sector"])}</div><div class="rv" style="font-size:18px">{e(r["name"])}</div><div class="rn">{M[r["slug"]]["fwd"]:.1f}% yield · {pct(M[r["slug"]]["tr"])} {"1-yr" if r.get("priceYearAgo") else "since listing"} · payout history, tax split →</div></a>' for r in order)}</div>
  <h2 class="rh2">Questions people ask</h2>
  {''.join(f'<details class="rf"><summary>{e(q)}</summary><div>{e(a)}</div></details>' for q,a in faqs)}
  <h2 class="rh2">Keep reading</h2>
  <ul class="rul"><li><a class="rl" href="/reits/income-calculator">REIT income calculator: what your money earns after tax</a></li><li><a class="rl" href="/blog/comparing-india-reits">India's 6 REITs compared on Q2 FY27 results</a></li><li><a class="rl" href="/blog/reit-taxation-guide">How REIT payouts are taxed</a></li><li><a class="rl" href="/blog/reit-vs-invit">REIT vs InvIT</a></li><li><a class="rl" href="/blog/sm-reits-explained">SM REITs explained</a></li></ul>
  {DISCLAIMER}
</main>
{FOOTER}
</body>
</html>'''
    open(os.path.join(OUT, 'yields.html'), 'w', encoding='utf-8').write(body)

for r in D['reits']: reit_page(r)
yields_page()
print('built', len(D['reits']) + 1, 'pages in static/reits/')
for r in D['reits']:
    m = M[r['slug']]
    print(f"{r['short']:16s} fwd {m['fwd']:.2f}%  trail {m['trail'] and round(m['trail'],2)}  TR {m['tr']:.2f}%  per lakh {m['per_lakh']:.0f}")
