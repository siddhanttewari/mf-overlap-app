#!/usr/bin/env python3
"""Build /fund-overlap pages (one per fund + a hub) from snapshot.py.

Run from the repo root:  python3 scripts/build_fund_pages.py
Needs: snapshot.py, app.py (for the holdings cleaner) and static/xray.html (for header/footer).
Only funds whose holdings look freshly scraped (not the older hand-entered ones) get a page; see CURRENT_ONLY below.
"""
import re, json, html, base64, itertools, os, sys, importlib.util
from urllib.parse import quote

ROOT = os.environ.get('OIQ_ROOT', os.getcwd())
OUT = os.environ.get('OIQ_OUT', os.path.join(ROOT, 'static'))
SITE = 'https://www.overlapiq.in'

spec = importlib.util.spec_from_file_location('snap', os.path.join(ROOT, 'snapshot.py'))
snap = importlib.util.module_from_spec(spec); spec.loader.exec_module(snap)
S = snap.SNAPSHOT_SCHEMES
MONTH = snap.SNAPSHOT_DATE            # e.g. "Nov 2026"

src = open(os.path.join(ROOT, 'app.py'), encoding='utf-8').read()
ns = {}; exec(src[src.index('import re\n\n_JUNK'):src.index('_CLEAN_STATS')], ns)
clean_holdings = ns['clean_holdings']

# ---- which funds get a page ---------------------------------------------------------------
# Funds with freshly scraped holdings only (scraper leaves rows like "Fund returns" / "5 years" and 2-decimal weights).
# The older hand-entered funds are skipped until their holdings are refreshed.
EXCLUDE = {-132: 'Asian fund, not an Indian equity fund', -156: 'unclear fund identity', -180: 'unclear fund identity',
           -177: 'duplicate of Sundaram Focused', -146: 'unclear fund identity', -151: 'unclear fund identity',
           -209: 'multi-asset, covered in a blog post', -214: 'placeholder name', -202: 'placeholder name',
           -154: 'placeholder name', -155: 'placeholder name', -181: 'placeholder name', -130: 'placeholder name'}
NAME_FIX = {-128: 'Franklin India Opportunities Fund', -203: 'HDFC Nifty 50 Index Fund', -204: 'HDFC BSE Sensex Index Fund',
            -113: 'IDBI India Top 100 Equity Fund', -145: 'HDFC Long Term Advantage Fund', -75: 'Nippon India Focused Equity Fund'}
AMC_FIX = {-139: 'Taurus', -142: 'Taurus', -144: 'Taurus', -143: 'Taurus', -140: 'Taurus', -141: 'Taurus',
           -113: 'IDBI', -170: 'Principal', -106: 'Quantum', -107: 'Quantum'}
CAT = {  # display category by fund id (the database labels are inconsistent, so these come from the fund names)
 'Large Cap': [-167, -133, -210, -153, -113, -2, -7, -179, -10, -140, -12, -125],
 'Index Fund': [-203, -204],
 'Large & Mid Cap': [-55, -170],
 'Mid Cap': [-126, -150, -191, -161, -141],
 'Small Cap': [-123, -30],
 'Flexi Cap': [-144],
 'Multi Cap': [-62],
 'ELSS (Tax Saver)': [-175, -117, -110, -165, -134, -129, -81, -145, -197, -107, -139, -168],
 'Focused': [-116, -157, -148, -75, -173],
 'Value': [-119, -147, -66, -106, -163, -176],
 'Dividend Yield': [-124, -164],
 'Sectoral / Thematic': [-109, -108, -131, -128, -127, -149, -138, -193, -99, -178, -160, -166, -142, -143],
 'Balanced Advantage': [-90, -194],
 'Equity Savings': [-118, -159],
 'Aggressive Hybrid': [-189],
}
CAT_OF = {fid: c for c, ids in CAT.items() for fid in ids}
CAT_ORDER = list(CAT.keys())


def slugify(n):
    s = n.lower().replace('&', 'and')
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-')


def nice_name(fid, s):
    n = NAME_FIX.get(fid, s['name'])
    if not re.search(r'(fund|plan|scheme)$', n, re.I) and 'Index' not in n.split()[-1:]:
        n += ' Fund'
    return n


def amc_of(fid, s):
    return AMC_FIX.get(fid, s['amc'].replace(' Mutual Fund', ''))


# Funds with full Tickertape portfolios (source == 'tickertape') get a page from their own category.
TT_CAT = {'Large Cap': 'Large Cap', 'Large & Mid Cap': 'Large & Mid Cap', 'Mid Cap': 'Mid Cap', 'Small Cap': 'Small Cap',
          'Flexi Cap': 'Flexi Cap', 'Multi Cap': 'Multi Cap', 'ELSS': 'ELSS (Tax Saver)', 'Focused': 'Focused', 'Value': 'Value',
          'Contra': 'Value', 'Dividend Yield': 'Dividend Yield', 'Sectoral/Thematic': 'Sectoral / Thematic', 'Thematic': 'Sectoral / Thematic',
          'Balanced Advantage': 'Balanced Advantage', 'Dynamic Asset Allocation': 'Balanced Advantage', 'Equity Savings': 'Equity Savings',
          'Aggressive Hybrid': 'Aggressive Hybrid', 'Multi Asset Allocation': 'Multi Asset', 'Balanced Hybrid': 'Aggressive Hybrid', 'Index': 'Index Fund'}
if 'Multi Asset' not in CAT_ORDER:
    CAT_ORDER.append('Multi Asset')

F = {}
for fid, s in S.items():
    tt = s.get('source') == 'tickertape'
    if fid in EXCLUDE or not (fid in CAT_OF or (tt and s.get('category') in TT_CAT)):
        continue
    raw = s['holdings']; c, dropped = clean_holdings(raw.items())
    if tt:
        if len(c) < 10:
            continue
        F[fid] = dict(id=fid, name=nice_name(fid, s), amc=amc_of(fid, s), cat=TT_CAT[s['category']], h=c, cov=sum(c.values()),
                      db_cat=s['category'], db_amc=s['amc'], full=True)
        F[fid]['slug'] = slugify(F[fid]['name'])
        continue
    dec = sum(1 for v in raw.values() if abs(v * 10 - round(v * 10)) > 1e-6) / max(1, len(raw))
    if not (dropped or dec >= 0.3):       # hand-entered, skip
        continue
    if len(c) < 10 or sum(c.values()) < 20:
        continue
    F[fid] = dict(id=fid, name=nice_name(fid, s), amc=amc_of(fid, s), cat=CAT_OF[fid], h=c, cov=sum(c.values()), db_cat=s['category'], db_amc=s['amc'], full=False)
    F[fid]['slug'] = slugify(F[fid]['name'])
slugs = [f['slug'] for f in F.values()]
assert len(slugs) == len(set(slugs)), [x for x in slugs if slugs.count(x) > 1]
ids = sorted(F, key=lambda i: (CAT_ORDER.index(F[i]['cat']), F[i]['name']))


def overlap(a, b):
    A, B = F[a]['h'], F[b]['h']
    shared = sorted(((min(A[k], B[k]), k) for k in A.keys() & B.keys()), reverse=True)
    return sum(w for w, _ in shared), shared


PAIR = {}
for a, b in itertools.combinations(F, 2):
    o, sh = overlap(a, b); PAIR[(a, b)] = PAIR[(b, a)] = (o, sh)

M = len(F)
holders = {}
for f in F.values():
    for k in f['h']:
        holders[k] = holders.get(k, 0) + 1
avg_ov = {a: sum(PAIR[(a, b)][0] for b in F if b != a) / (M - 1) for a in F}
rank_avg = {a: 1 + sum(1 for b in F if avg_ov[b] > avg_ov[a]) for a in F}
pool_avg = sum(avg_ov.values()) / M

# ---- templates ------------------------------------------------------------------------------
x = open(os.path.join(OUT, 'xray.html'), encoding='utf-8').read()
icon = re.search(r'<link rel="icon".*?\' />', x, re.S).group(0)
header = re.search(r'<header.*?</header>', x, re.S).group(0)
header = header.replace('<a href="/xray" class="text-indigo-600 font-semibold">X-Ray</a>',
    '<a href="/xray" class="text-slate-600 hover:text-indigo-600 font-medium">X-Ray</a>\n      <a href="/fund-overlap" class="text-indigo-600 font-semibold">Fund overlap</a>\n      <a href="/switch-cost-calculator" class="text-slate-600 hover:text-indigo-600 font-medium">Switch cost</a>\n      <a href="/lump-sum-vs-sip-calculator" class="text-slate-600 hover:text-indigo-600 font-medium">Lump sum vs SIP</a>')
assert 'Fund overlap' in header
footer = re.search(r'<footer.*?</footer>', x, re.S).group(0)
J = lambda o: '<script type="application/ld+json">' + json.dumps(o, ensure_ascii=False) + '</script>'
E = html.escape
HEAD = '''<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title}</title>
<meta name="description" content="{desc}" />
<link rel="canonical" href="{url}" />
<meta property="og:title" content="{title}" />
<meta property="og:description" content="{desc}" />
<meta property="og:url" content="{url}" />
<meta property="og:type" content="website" />
{ld}
<script async src="https://www.googletagmanager.com/gtag/js?id=G-N1QH6QYEC9"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}gtag('js',new Date());gtag('config','G-N1QH6QYEC9');</script>
<link rel="stylesheet" href="/css/site.css?v=48b1e08d">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>html,body{{font-family:'Inter',sans-serif;}} body{{background:linear-gradient(180deg,#f8fafc 0%,#eef2ff 100%);min-height:100vh;}} .fo-scroll{{overflow-x:auto}} .fo-t{{width:100%;border-collapse:collapse;font-size:.875rem}} .fo-t th{{text-align:left;font-size:.75rem;color:#64748b;font-weight:600;padding:.4rem .5rem;border-bottom:1px solid #e2e8f0;white-space:nowrap}} .fo-t td{{padding:.5rem;border-bottom:1px solid #f1f5f9;vertical-align:top}} .fo-bar{{height:6px;border-radius:3px;background:#e0e7ff;margin-top:4px}} @media (max-width:639px){{.fo-hide-m{{display:none}}}} .fo-bar i{{display:block;height:6px;border-radius:3px;background:#6366f1}}</style>
{icon}
<script defer src="/js/track.js?v=6"></script>'''


def link_p(ids_):
    rows = [[F[i]['id'], F[i]['name'], F[i]['amc'], F[i]['cat']] for i in ids_]
    b = base64.b64encode(json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).decode()
    return '/?p=' + quote(b, safe='')


def pct(v): return f'{v:.1f}%'
def shown(k): return k.replace(' Ltd', '').replace(' Limited', '')


def page_for(a):
    f = F[a]; name = f['name']
    others = [b for b in F if b != a]
    ranked = sorted(others, key=lambda b: -PAIR[(a, b)][0])
    top = ranked[:8]; low = [b for b in sorted(others, key=lambda b: PAIR[(a, b)][0])][:5]
    same_cat = [b for b in ranked if F[b]['cat'] == f['cat']][:5]
    best = top[0]; bo, bsh = PAIR[(a, best)]
    hold = sorted(f['h'].items(), key=lambda kv: -kv[1])
    top10 = sum(v for _, v in hold[:10])
    url = f"{SITE}/fund-overlap/{f['slug']}"
    title = f"{name} Overlap: Which Funds Hold the Same Stocks? | OverlapIQ"
    if len(title) > 70: title = f"{name} Overlap With Other Funds | OverlapIQ"
    desc = (f"See which mutual funds overlap most with {name} using {MONTH} holdings: highest is {F[best]['name']} at {pct(bo)}. "
            f"Top shared stocks, lowest-overlap funds and a one-click comparison. Free, no signup.")
    avgs = avg_ov[a]
    hi_lo = 'higher' if avgs > pool_avg else 'lower'
    faq = [
     (f"Which funds are most similar to {name}?",
      f"Using {MONTH} top holdings, the funds that overlap most with {name} are " + '; '.join(f"{F[b]['name']} ({pct(PAIR[(a,b)][0])})" for b in top[:4]) + ". Overlap is the sum of the smaller weight of each stock the two funds both hold, so it is a minimum: the true overlap is at least this high."),
     (f"How much does {name} overlap with {F[best]['name']}?",
      f"At least {pct(bo)} of each fund's money sits in the same companies, across {len(bsh)} shared stocks. The largest shared holdings are " + ', '.join(f"{shown(k)} ({pct(w)})" for w, k in bsh[:3]) + ". This uses only the top holdings we have for each fund."),
     (f"Is overlap between {name} and another fund a problem?",
      "Not by itself. Overlap only tells you how much two funds hold the same companies. If you hold both, a high number means you are less diversified than two funds suggest, and a fall in the shared stocks would hit both. It is not a verdict on a fund and not a recommendation to buy, sell or switch."),
     ("How current is this data, and what is missing?",
      (f"The holdings are the latest we have ({MONTH}). We have {name}'s full disclosed share portfolio ({f['cov']:.0f}% of the fund is in shares; the rest is bonds, cash or other assets). Some other funds are still loaded with their top holdings only, so overlap with those is a floor." if f.get('full') else f"The holdings are the latest we have ({MONTH}). We hold each fund's top holdings, which cover about {f['cov']:.0f}% of {name}, so smaller holdings are not counted and every overlap figure is a floor.") + f" Funds shown are the {M} funds for which we currently hold up-to-date holdings, so a fund missing from the list is not necessarily different from {name}."),
    ]
    ld = J({"@context": "https://schema.org", "@type": "WebPage", "name": title, "url": url, "description": desc, "isPartOf": {"@type": "WebSite", "name": "OverlapIQ", "url": SITE + "/"}}) + \
         J({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
             {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
             {"@type": "ListItem", "position": 2, "name": "Fund overlap", "item": SITE + "/fund-overlap"},
             {"@type": "ListItem", "position": 3, "name": name, "item": url}]}) + \
         J({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": t}} for q, t in faq]})
    rows = ''
    for b in top:
        o, sh = PAIR[(a, b)]
        rows += (f'<tr><td><a href="/fund-overlap/{F[b]["slug"]}" class="font-semibold text-indigo-700 hover:underline">{E(F[b]["name"])}</a>'
                 f'<div class="text-xs text-slate-500">{E(F[b]["cat"])}</div></td>'
                 f'<td style="min-width:90px"><b>{pct(o)}</b><div class="fo-bar"><i style="width:{min(100, o):.0f}%"></i></div></td>'
                 f'<td class="fo-hide-m">{len(sh)}</td><td class="text-slate-600 fo-hide-m">{E(", ".join(shown(k) for _, k in sh[:3]))}</td>'
                 f'<td><a data-track="fund-overlap-compare" href="{link_p([a, b])}" class="text-xs font-semibold text-indigo-600 hover:underline whitespace-nowrap">Compare &rarr;</a></td></tr>')
    lowrows = ''.join(f'<li><a href="/fund-overlap/{F[b]["slug"]}" class="text-indigo-700 hover:underline font-medium">{E(F[b]["name"])}</a> <span class="text-slate-500">({E(F[b]["cat"])}): {pct(PAIR[(a,b)][0])}</span></li>' for b in low)
    holdrows = ''.join(f'<tr><td>{E(shown(k))}</td><td><b>{v:.1f}%</b></td><td class="text-slate-600">{holders[k] - 1} of {M - 1} other funds</td></tr>' for k, v in hold[:10])
    samecat = ''.join(f'<li><a href="/fund-overlap/{F[b]["slug"]}" class="text-indigo-700 hover:underline font-medium">{E(F[b]["name"])}</a> <span class="text-slate-500">{pct(PAIR[(a,b)][0])}</span></li>' for b in same_cat)
    faq_html = ''.join(f'<details class="group rounded-xl border border-slate-200 bg-white px-4 py-3 mb-3"><summary class="cursor-pointer text-sm sm:text-base font-semibold text-slate-900">{E(q)}</summary><p class="mt-2 text-sm text-slate-600 leading-relaxed">{E(t)}</p></details>' for q, t in faq)
    quick = (f"<b>Quick answer:</b> in our {MONTH} data, {E(name)} overlaps most with <b>{E(F[best]['name'])}</b> (at least {pct(bo)}, {len(bsh)} shared stocks) "
             f"and least with <b>{E(F[low[0]]['name'])}</b> ({pct(PAIR[(a,low[0])][0])}). On average it shares {pct(avgs)} of its holdings with the other {M - 1} funds, "
             f"which is {hi_lo} than the typical fund in this set ({pct(pool_avg)}); it ranks {rank_avg[a]} of {M} for overlap with the others (1 = most).")
    body = f'''<main class="max-w-5xl mx-auto px-5 py-8 sm:py-12">
  <nav class="text-sm text-slate-500 mb-5"><a href="/" class="hover:text-indigo-600">Home</a> <span class="mx-1">&rsaquo;</span> <a href="/fund-overlap" class="hover:text-indigo-600">Fund overlap</a> <span class="mx-1">&rsaquo;</span> <span class="text-slate-700">{E(name)}</span></nav>
  <section class="mb-6">
    <div class="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-700 bg-indigo-50 border border-indigo-200 rounded-full px-3 py-1 mb-3">{E(f['cat'])} &middot; {E(f['amc'])} &middot; holdings as of {E(MONTH)}</div>
    <h1 class="text-2xl sm:text-4xl font-extrabold text-slate-900 leading-tight">{E(name)} overlap: which funds hold the same stocks?</h1>
    <p class="mt-3 text-sm sm:text-base text-slate-700 leading-relaxed rounded-xl bg-white border border-slate-200 p-4">{quick}</p>
    <div class="mt-4"><a data-track="fund-overlap-open-checker" href="{link_p([a] + top[:3])}" class="inline-block rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 text-white font-semibold text-sm px-5 py-3">Open {E(name)} with its 3 most similar funds &rarr;</a> <a href="/" class="ml-2 text-sm font-semibold text-indigo-600 hover:underline">or check your own funds</a></div>
  </section>
  <section class="rounded-2xl bg-white border border-slate-200 p-5 sm:p-6 mb-6">
    <h2 class="text-lg font-bold text-slate-900">Funds most like {E(name)}</h2>
    <p class="text-sm text-slate-500 mt-1">Overlap is the sum of the smaller weight of every stock both funds hold. Higher means more of the same companies.</p>
    <div class="fo-scroll mt-3"><table class="fo-t"><thead><tr><th>Fund</th><th>Overlap</th><th class="fo-hide-m">Shared stocks</th><th class="fo-hide-m">Biggest shared</th><th></th></tr></thead><tbody>{rows}</tbody></table></div>
  </section>
  <section class="grid sm:grid-cols-2 gap-6 mb-6">
    <div class="rounded-2xl bg-white border border-slate-200 p-5"><h2 class="text-lg font-bold text-slate-900">Least in common</h2><p class="text-sm text-slate-500 mt-1">Funds in our set with the lowest overlap with {E(name)}. A low number shows different holdings, not a better or worse fund.</p><ul class="mt-3 space-y-1.5 text-sm">{lowrows}</ul></div>
    <div class="rounded-2xl bg-white border border-slate-200 p-5"><h2 class="text-lg font-bold text-slate-900">Same category: {E(f['cat'])}</h2><p class="text-sm text-slate-500 mt-1">Closest funds in the same category.</p><ul class="mt-3 space-y-1.5 text-sm">{samecat or '<li class="text-slate-500">No other fund in this category in our current set.</li>'}</ul></div>
  </section>
  <section class="rounded-2xl bg-white border border-slate-200 p-5 sm:p-6 mb-6">
    <h2 class="text-lg font-bold text-slate-900">What {E(name)} holds</h2>
    <p class="text-sm text-slate-500 mt-1">Its 10 biggest holdings add up to {top10:.1f}% of the fund ({len(f['h'])} holdings listed, covering about {f['cov']:.0f}% in all).</p>
    <div class="fo-scroll mt-3"><table class="fo-t"><thead><tr><th>Stock</th><th>Weight</th><th>Also held by</th></tr></thead><tbody>{holdrows}</tbody></table></div>
  </section>
  <section class="rounded-xl bg-slate-50 border border-slate-200 p-4 text-sm text-slate-600 mb-6"><b class="text-slate-800">How to read this.</b> We use each fund's latest disclosed top holdings, so overlap shown is a floor, not an exact figure. The list covers the {M} funds for which we hold up-to-date holdings. This is information, not advice: overlap does not say whether a fund is good, and nothing here is a recommendation to buy, sell or switch. Method: <a href="/blog/what-is-mutual-fund-overlap" class="text-indigo-600 underline">what is mutual fund overlap</a>.</section>
  <section class="mt-8"><h2 class="text-xl font-bold text-slate-900 mb-3">Questions</h2>{faq_html}</section>
  <div class="mt-8 bg-indigo-50 border border-indigo-200 rounded-xl p-6"><p class="text-base font-semibold text-indigo-900 mb-2">Already hold {E(name)}?</p><p class="text-sm text-indigo-700">Check it against your other funds in the <a href="/" class="underline font-semibold">overlap checker</a>. Thinking about moving out of a fund? The <a href="/switch-cost-calculator" class="underline font-semibold">switch cost calculator</a> shows the tax and exit load first, and the <a href="/lump-sum-vs-sip-calculator" class="underline font-semibold">lump sum vs SIP back-tester</a> shows how different ways of investing turned out.</p></div>
</main>'''
    return f'<!DOCTYPE html>\n<html lang="en">\n<head>\n{HEAD.format(title=E(title), desc=E(desc), url=url, ld=ld, icon=icon)}\n</head>\n<body class="text-slate-800">\n\n{header}\n\n{body}\n{footer}\n</body>\n</html>\n', url


def hub():
    url = f'{SITE}/fund-overlap'
    title = 'Mutual Fund Overlap by Fund: Which Funds Hold the Same Stocks? | OverlapIQ'
    desc = f'Pick a mutual fund and see which other funds hold the same stocks, using {MONTH} holdings. {M} Indian equity and hybrid funds, free and no signup.'
    ld = J({"@context": "https://schema.org", "@type": "CollectionPage", "name": title, "url": url, "description": desc}) + \
         J({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
             {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
             {"@type": "ListItem", "position": 2, "name": "Fund overlap", "item": url}]})
    secs = ''
    for c in CAT_ORDER:
        mem = [i for i in ids if F[i]['cat'] == c]
        if not mem: continue
        secs += f'<section class="rounded-2xl bg-white border border-slate-200 p-5 mb-4"><h2 class="text-lg font-bold text-slate-900">{E(c)} <span class="text-sm font-normal text-slate-500">({len(mem)})</span></h2><ul class="mt-3 grid sm:grid-cols-2 gap-x-6 gap-y-1.5 text-sm">' + ''.join(f'<li><a href="/fund-overlap/{F[i]["slug"]}" class="text-indigo-700 hover:underline font-medium">{E(F[i]["name"])}</a> <span class="text-slate-500">{E(F[i]["amc"])}</span></li>' for i in mem) + '</ul></section>'
    top_pairs = sorted({tuple(sorted(p)) for p in PAIR}, key=lambda p: -PAIR[p][0])[:10]
    pr = ''.join(f'<tr><td><a href="/fund-overlap/{F[a]["slug"]}" class="text-indigo-700 hover:underline font-medium">{E(F[a]["name"])}</a></td><td><a href="/fund-overlap/{F[b]["slug"]}" class="text-indigo-700 hover:underline font-medium">{E(F[b]["name"])}</a></td><td><b>{pct(PAIR[(a,b)][0])}</b></td><td><a data-track="fund-overlap-compare" href="{link_p([a,b])}" class="text-xs font-semibold text-indigo-600 hover:underline whitespace-nowrap">Compare &rarr;</a></td></tr>' for a, b in top_pairs)
    body = f'''<main class="max-w-5xl mx-auto px-5 py-8 sm:py-12">
  <nav class="text-sm text-slate-500 mb-5"><a href="/" class="hover:text-indigo-600">Home</a> <span class="mx-1">&rsaquo;</span> <span class="text-slate-700">Fund overlap</span></nav>
  <h1 class="text-2xl sm:text-4xl font-extrabold text-slate-900 leading-tight">Mutual fund overlap, fund by fund</h1>
  <p class="mt-3 text-sm sm:text-base text-slate-700 leading-relaxed">Two funds can have different names and still hold the same companies. Pick a fund below to see which funds overlap with it, the stocks they share and the funds with the least in common. Holdings are as of {E(MONTH)}. Overlap shown is a minimum, because we use each fund's top holdings.</p>
  <section class="rounded-2xl bg-white border border-slate-200 p-5 sm:p-6 my-6"><h2 class="text-lg font-bold text-slate-900">The 10 most overlapping pairs in this set</h2><div class="fo-scroll mt-3"><table class="fo-t"><thead><tr><th>Fund</th><th>Fund</th><th>Overlap</th><th></th></tr></thead><tbody>{pr}</tbody></table></div></section>
  {secs}
  <p class="text-xs text-slate-500 mt-4">The list covers the {M} funds for which we hold up-to-date holdings and will grow as more are refreshed. Educational use only; not investment advice.</p>
</main>'''
    return f'<!DOCTYPE html>\n<html lang="en">\n<head>\n{HEAD.format(title=E(title), desc=E(desc), url=url, ld=ld, icon=icon)}\n</head>\n<body class="text-slate-800">\n\n{header}\n\n{body}\n{footer}\n</body>\n</html>\n', url


if __name__ == '__main__':
    d = os.path.join(OUT, 'fund-overlap'); os.makedirs(d, exist_ok=True)
    # Pages are overwritten, never deleted, so a URL that is already indexed keeps working.
    urls = []
    for a in ids:
        h, u = page_for(a); open(os.path.join(d, F[a]['slug'] + '.html'), 'w', encoding='utf-8').write(h); urls.append(u)
    h, u = hub(); open(os.path.join(OUT, 'fund-overlap.html'), 'w', encoding='utf-8').write(h)
    json.dump({'urls': [u] + urls, 'funds': [{'slug': F[i]['slug'], 'name': F[i]['name'], 'cat': F[i]['cat']} for i in ids]}, open(os.path.join(os.path.dirname(OUT.rstrip('/')) or '.', 'fund_pages_manifest.json'), 'w'))
    sm_p = os.path.join(ROOT, 'static', 'sitemap.xml')
    if os.path.exists(sm_p):
        today = __import__('datetime').date.today().isoformat()
        live = sorted(f[:-5] for f in os.listdir(d) if f.endswith('.html'))
        sm = open(sm_p, encoding='utf-8').read()
        sm = re.sub(r'<url><loc>https://www\.overlapiq\.in/fund-overlap[^<]*</loc>.*?</url>\n?', '', sm)
        block = f'<url><loc>{SITE}/fund-overlap</loc><lastmod>{today}</lastmod><priority>0.8</priority></url>\n' + ''.join(
            f'<url><loc>{SITE}/fund-overlap/{sl}</loc><lastmod>{today}</lastmod><priority>0.6</priority></url>\n' for sl in live)
        open(sm_p, 'w', encoding='utf-8').write(sm.replace('</urlset>', block + '</urlset>'))
    print(M, 'fund pages + hub written to', OUT)
