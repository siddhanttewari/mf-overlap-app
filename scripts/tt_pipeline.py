#!/usr/bin/env python3
"""Fund holdings pipeline built on Tickertape data (fetched through the Tickertape MCP).

The MCP can only be called by Claude, so a scheduled Claude run does the fetching and this script
does everything else. Run from the repo root.

  python3 scripts/tt_pipeline.py add-funds FILE [FILE ...]   # screener result files -> data/tt/funds.json
  python3 scripts/tt_pipeline.py add-holdings MFID FILE       # holdings result file -> data/tt/holdings/MFID.json
  python3 scripts/tt_pipeline.py next N                       # the next N mfIds to fetch (missing first by AUM, then stalest)
  python3 scripts/tt_pipeline.py status                       # coverage summary
  python3 scripts/tt_pipeline.py build                        # merge into snapshot.py (keeps existing fund ids)

Screener query used to list funds (10 per page, page with offset 0,10,20,...):
  match {"sector":["Equity","Hybrid"],"option":["Growth"]}
  project ["mfId","name","sector","subsector","option","aum","amc"], sortBy "aum"
Holdings: in_mf_data_read type=holdings mfId=... with _save_result_to_file=true.
"""
import json, os, re, sys, datetime, difflib, importlib.util, collections

ROOT = os.getcwd()
DATA = os.path.join(ROOT, 'data', 'tt')
HOLD = os.path.join(DATA, 'holdings')
FUNDS = os.path.join(DATA, 'funds.json')
TODAY = datetime.date.today().isoformat()

# Categories we do not compare: arbitrage funds hold hedged positions, conservative hybrids are
# mostly debt, fund-of-funds hold other funds.
SKIP_SUBSECTORS = {'Arbitrage Fund', 'Conservative Hybrid Fund'}
# SIFs are included (their long book is compared; short positions through derivatives are not shown).
SIF_SUBSECTORS = {'Long,Short Fund', 'Ex,Top 100 Long,Short Fund', 'Sector Rotation Long,Short Fund', 'Active Asset Allocator Long,Short Fund'}
MAX_DOMESTIC = 999          # domestic fund ids run -1..-999; international funds use -1000 and below

AMC_BRANDS = [  # (substring of Tickertape AMC name, brand used on the site)
    ('PPFAS', 'PPFAS Mutual Fund'), ('Aditya Birla', 'Aditya Birla Sun Life Mutual Fund'), ('ICICI', 'ICICI Prudential Mutual Fund'),
    ('HDFC', 'HDFC Mutual Fund'), ('SBI', 'SBI Mutual Fund'), ('Nippon', 'Nippon India Mutual Fund'), ('Kotak', 'Kotak Mahindra Mutual Fund'),
    ('Axis', 'Axis Mutual Fund'), ('UTI', 'UTI Mutual Fund'), ('DSP', 'DSP Mutual Fund'), ('Tata', 'Tata Mutual Fund'),
    ('Mirae', 'Mirae Asset Mutual Fund'), ('Motilal', 'Motilal Oswal Mutual Fund'), ('Franklin', 'Franklin Templeton Mutual Fund'),
    ('Invesco', 'Invesco Mutual Fund'), ('Edelweiss', 'Edelweiss Mutual Fund'), ('Quant', 'Quant Mutual Fund'), ('Quantum', 'Quantum Mutual Fund'),
    ('Canara', 'Canara Robeco Mutual Fund'), ('Bandhan', 'Bandhan Mutual Fund'), ('Sundaram', 'Sundaram Mutual Fund'), ('HSBC', 'HSBC Mutual Fund'),
    ('Baroda', 'Baroda BNP Paribas Mutual Fund'), ('Mahindra', 'Mahindra Manulife Mutual Fund'), ('LIC', 'LIC Mutual Fund'),
    ('PGIM', 'PGIM India Mutual Fund'), ('Union', 'Union Mutual Fund'), ('WhiteOak', 'WhiteOak Capital Mutual Fund'),
    ('Bank of India', 'Bank of India Mutual Fund'), ('ITI', 'ITI Mutual Fund'), ('JM Financial', 'JM Financial Mutual Fund'),
    ('Groww', 'Groww Mutual Fund'), ('Navi', 'Navi Mutual Fund'), ('Zerodha', 'Zerodha Mutual Fund'), ('Helios', 'Helios Mutual Fund'),
    ('Samco', 'Samco Mutual Fund'), ('Shriram', 'Shriram Mutual Fund'), ('Trust', 'Trust Mutual Fund'), ('NJ ', 'NJ Mutual Fund'),
    ('Old Bridge', 'Old Bridge Mutual Fund'), ('360 ONE', '360 ONE Mutual Fund'), ('Taurus', 'Taurus Mutual Fund'), ('IDBI', 'IDBI Mutual Fund'),
    ('Unifi', 'Unifi Mutual Fund'), ('Angel One', 'Angel One Mutual Fund'), ('Jio', 'Jio BlackRock Mutual Fund'), ('Capitalmind', 'Capitalmind Mutual Fund'),
    ('Choice', 'Choice Mutual Fund'), ('Abakkus', 'Abakkus Mutual Fund'),
    ('AlphaGrep', 'AlphaGrep Mutual Fund'), ('Wealth Company', 'The Wealth Company Mutual Fund'),
]
NAME_EXPAND = [(r'^Qsif\b', 'qSIF'), (r'\bLong Short\b', 'Long-Short'), (r'^ICICI Pru\b', 'ICICI Prudential'), (r'^ABSL\b', 'Aditya Birla Sun Life'), (r'^WOC\b', 'WhiteOak Capital'),
               (r'^TRUSTMF\b', 'Trust MF'), (r'\bIDCW\b', 'IDCW')]


def load(path, default):
    try:
        return json.load(open(path, encoding='utf-8'))
    except FileNotFoundError:
        return default


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'), sort_keys=True)


def brand(amc):
    amc = re.sub(r'\s*-\s*SIF$', '', amc or '')
    for k, v in AMC_BRANDS:
        if k.lower() in (amc or '').lower():
            return v
    return re.sub(r'\s*(Asset Management|Investment Managers|Fund Managers|Funds Management|AMC|Mutual Fund).*$', '', amc or 'Unknown').strip() + ' Mutual Fund'


def site_name(n):
    for a, b in NAME_EXPAND:
        n = re.sub(a, b, n)
    return re.sub(r'\s+', ' ', n).strip()


def is_sif(f):
    return f.get('subsector') in SIF_SUBSECTORS or 'SIF' in (f.get('amc') or '')


def category(sub, f=None):
    s = sub or ''
    if f is not None and is_sif(f):
        if s.startswith('Ex,Top 100'): return 'SIF: Equity Ex-Top 100 Long-Short'
        if s.startswith('Sector Rotation'): return 'SIF: Sector Rotation Long-Short'
        if s.startswith('Active Asset Allocator'): return 'SIF: Active Asset Allocator Long-Short'
        return 'SIF: ' + ('Hybrid' if f.get('sector') == 'Hybrid' else 'Equity') + ' Long-Short'
    if s.startswith('Sectoral'):
        return 'Sectoral/Thematic'
    if s.startswith('Thematic'):
        return 'Thematic'
    if 'ELSS' in s:
        return 'ELSS'
    if s in ('Index Fund', 'Index Funds'):
        return 'Index'
    if s.startswith('FoFs'):
        return 'Fund of Funds'
    return re.sub(r'\s+Funds?$', '', s).strip() or 'Other'


def cmd_add_funds(files):
    funds = load(FUNDS, {})
    n0 = len(funds)
    for f in files:
        d = json.load(open(f, encoding='utf-8'))
        for r in d.get('result', []):
            m = r.get('metrics', {})
            funds[r['mfId']] = {'name': r.get('name') or m.get('name'), 'sector': m.get('sector') or r.get('sector'),
                                'subsector': m.get('subsector'), 'amc': m.get('amc'), 'aum': round(m.get('aum') or 0, 2),
                                'listed': funds.get(r['mfId'], {}).get('listed', TODAY)}
        if d.get('count') and int(d['count']) >= funds.get('_meta', {}).get('screener_count', 0):
            funds.setdefault('_meta', {})['screener_count'] = int(d['count'])   # the full equity+hybrid query, not a sub-list
    meta = funds.setdefault('_meta', {})
    if len([k for k in funds if not k.startswith('_')]) >= meta.get('screener_count', 10**9):
        meta['listed_on'] = TODAY
    save(FUNDS, funds)
    print(f'funds.json: {n0} -> {len(funds)} entries')


def cmd_add_holdings(mfid, f):
    d = json.load(open(f, encoding='utf-8'))
    rows = d.get('currentAllocation') or []
    if not rows:
        print(f'{mfid}: no holdings in result, nothing written'); return
    eq, split = [], collections.Counter()
    for r in rows:
        t = r.get('type') or 'Others'
        w = r.get('latest')
        if w is None:
            continue
        split[t] += w
        if t == 'Equity':
            eq.append([r.get('title', '').strip(), r.get('sid') or '', round(w, 4)])
    eq.sort(key=lambda x: -x[2])
    save(os.path.join(HOLD, f'{mfid}.json'), {'mfId': mfid, 'fetched': TODAY, 'equity': eq,
                                             'split': {k: round(v, 2) for k, v in split.items()}})
    print(f'{mfid}: {len(eq)} equity holdings, equity {split["Equity"]:.1f}%')


def comparable(mfid, f):
    return not mfid.startswith('_') and f.get('subsector') not in SKIP_SUBSECTORS and not (f.get('subsector') or '').startswith('FoFs')


def cmd_next(n):
    funds = load(FUNDS, {})
    have = {fn[:-5]: load(os.path.join(HOLD, fn), {}).get('fetched', '0') for fn in os.listdir(HOLD)} if os.path.isdir(HOLD) else {}
    pool = [(k, v) for k, v in funds.items() if comparable(k, v)]
    pool.sort(key=lambda kv: -kv[1].get('aum', 0))
    pool = pool[:MAX_DOMESTIC]
    missing = [k for k, v in pool if k not in have and is_sif(v)] + [k for k, v in pool if k not in have and not is_sif(v)]
    stale = sorted([k for k, _ in pool if k in have], key=lambda k: have[k])
    stale = [k for k in stale if (datetime.date.today() - datetime.date.fromisoformat(have[k])).days >= 25]
    print('\n'.join((missing + stale)[:n]))


def cmd_status():
    funds = load(FUNDS, {})
    meta = funds.get('_meta', {})
    pool = sorted([(k, v) for k, v in funds.items() if comparable(k, v)], key=lambda kv: -kv[1].get('aum', 0))[:MAX_DOMESTIC]
    have = {fn[:-5]: load(os.path.join(HOLD, fn), {}) for fn in os.listdir(HOLD)} if os.path.isdir(HOLD) else {}
    got = [k for k, _ in pool if k in have]
    aum_all = sum(v.get('aum', 0) for _, v in pool) or 1
    aum_got = sum(v.get('aum', 0) for k, v in pool if k in have)
    ages = [(datetime.date.today() - datetime.date.fromisoformat(have[k]['fetched'])).days for k in got]
    print(json.dumps({'screener_count': meta.get('screener_count'), 'listed': len([k for k in funds if not k.startswith('_')]),
                      'comparable_target': len(pool), 'fetched': len(got), 'aum_covered_pct': round(100 * aum_got / aum_all, 1),
                      'oldest_days': max(ages) if ages else None, 'stale_25d': sum(a >= 25 for a in ages)}, indent=1))


def norm(n):
    n = site_name(n).lower().replace('&', 'and')
    n = re.sub(r'\b(fund|plan|direct|growth|option|the|scheme|mutual)\b', ' ', n)
    return re.sub(r'[^a-z0-9]+', ' ', n).strip()


def canon_stock(title):
    s = re.sub(r'\bLimited\b\.?', 'Ltd', title)
    s = re.sub(r'\bLtd\.', 'Ltd', s)
    s = re.sub(r'\s+', ' ', s).strip().rstrip('.')
    return s


def cmd_build():
    spec = importlib.util.spec_from_file_location('snap', os.path.join(ROOT, 'snapshot.py'))
    snap = importlib.util.module_from_spec(spec); spec.loader.exec_module(snap)
    old = snap.SNAPSHOT_SCHEMES
    funds = load(FUNDS, {})
    have = {fn[:-5]: load(os.path.join(HOLD, fn), {}) for fn in os.listdir(HOLD)} if os.path.isdir(HOLD) else {}
    # one display name per stock (by sid), so every fund spells a company the same way
    names = collections.defaultdict(collections.Counter)
    for h in have.values():
        for t, sid, _ in h['equity']:
            if sid:
                names[sid][canon_stock(t)] += 1
    sid_name = {sid: c.most_common(1)[0][0] for sid, c in names.items()}
    # match Tickertape funds to existing ids by name so fund pages and links keep working
    old_by_norm = {norm(v['name']): k for k, v in old.items() if -1000 < k < 0}
    map_path = os.path.join(DATA, 'id_map.json')
    id_map = load(map_path, {})
    used = set(id_map.values())
    for mfid in sorted(have, key=lambda k: -funds.get(k, {}).get('aum', 0)):
        if mfid in id_map or mfid not in funds:
            continue
        nn = norm(funds[mfid]['name'])
        fid = old_by_norm.get(nn)
        if fid is None:
            best = difflib.get_close_matches(nn, list(old_by_norm), n=1, cutoff=0.93)
            fid = old_by_norm[best[0]] if best else None
        if fid is not None and fid not in used:
            id_map[mfid] = fid
        else:
            free = next(i for i in range(-1, -1000, -1) if i not in used and i not in old)
            id_map[mfid] = free
        used.add(id_map[mfid])
    save(map_path, id_map)
    out = {k: v for k, v in old.items() if -1000 < k < 0}
    month = None
    for mfid, fid in id_map.items():
        if mfid not in have or mfid not in funds:
            continue
        f, h = funds[mfid], have[mfid]
        hold = {}
        for t, sid, w in h['equity']:
            nm = sid_name.get(sid) or canon_stock(t)
            hold[nm] = round(hold.get(nm, 0) + w, 2)
        m = datetime.date.fromisoformat(h['fetched']).strftime('%b %Y')
        month = max(month or m, m, key=lambda x: datetime.datetime.strptime(x, '%b %Y'))
        out[fid] = {'family_id': fid, 'name': site_name(f['name']), 'category': category(f.get('subsector'), f),
                    'amc': brand(f.get('amc')), 'month': m, 'holdings': hold, 'source': 'tickertape', 'mfId': mfid}
    tt = sum(1 for v in out.values() if v.get('source') == 'tickertape')
    lines = ['"""', f'snapshot.py — {len(out)} Indian funds ({tt} with full holdings from Tickertape, the rest from the older Groww scrape).',
             f'Generated: {TODAY} by scripts/tt_pipeline.py build', '"""', '',
             f'SNAPSHOT_DATE = {json.dumps(month or snap.SNAPSHOT_DATE)}', '', 'SNAPSHOT_SCHEMES = {']
    for fid in sorted(out, reverse=True):
        v = dict(out[fid]); v.setdefault('month', snap.SNAPSHOT_DATE)
        lines.append(f'    {fid}: {json.dumps(v, ensure_ascii=False)},')
    lines.append('}')
    open(os.path.join(ROOT, 'snapshot.py'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    print(f'snapshot.py: {len(out)} funds, {tt} from Tickertape, month {month}')


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a:
        print(__doc__); sys.exit(1)
    {'add-funds': lambda: cmd_add_funds(a[1:]), 'add-holdings': lambda: cmd_add_holdings(a[1], a[2]),
     'next': lambda: cmd_next(int(a[1])), 'status': cmd_status, 'build': cmd_build}[a[0]]()
