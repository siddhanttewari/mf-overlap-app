"""
MF Overlap App — Backend
========================
Thin proxy to MFData.in (https://mfdata.in) with in-memory caching.
Snapshot (bundled holdings) is the PRIMARY data source for reliability.
MFData.in is used as a supplementary source when available.

Endpoints:
  GET  /                              -> serves the frontend
  GET  /api/health                    -> health check
  GET  /api/stats                     -> total scheme/AMC counts
  GET  /api/search?q=...              -> live scheme search (deduped by family_id)
  GET  /api/holdings/<family_id>      -> holdings for a fund (cached)
  POST /api/refresh                   -> bust caches
"""

import urllib.request
import urllib.parse
import urllib.error
import json
import os
import time
from threading import Lock
from flask import Flask, jsonify, send_from_directory, request, redirect, abort
from flask_cors import CORS

from snapshot import SNAPSHOT_SCHEMES, SNAPSHOT_DATE

# Merge international funds into main snapshot
try:
    from international_funds import INTL_SCHEMES
    SNAPSHOT_SCHEMES.update(INTL_SCHEMES)
except ImportError:
    pass  # international_funds.py not present, skip

# --- v12 holdings cleanup (17 Oct 2026) ---------------------------------------------------
# The scraped Indian-fund holdings contain rows that are not companies (returns, ranks, category averages, cash, repo, G-secs, NCDs, CDs,
# fund units) and the same company under several spellings. They are cleaned here when the app starts and again for Supabase reads;
# nothing in the database is changed. International funds and ETFs (ids below -1000) are curated and left as they are.
import re

_JUNK = re.compile(
    r"^(fund returns?|category average|rank)\b"
    r"|^\d+\s*(years?|yrs?|months?|days?)\b"
    r"|^(repo|reverse repo|tri-?party repo|treps|cblo|others? cblo|net current assets|cash/net current assets|net receivables?|"
    r"cash margin|cash and cash equivalents|cash & cash equivalents|margin money|others?)\b"
    r"|\b(ncd|cd|bd|loa|cp|ptc|fvrs\w*|t-?bills?|sdl|g-?sec)\b"
    r"|\bfv\s?rs\b"
    r"|^(government of india|central government loan|state development loan|goi\b|\d+(\.\d+)?%\s*(goi|government|[a-z]))"
    r"|securitisation trust"
    r"|\(\d{1,2}[-/][a-z0-9]{2,3}[-/]\d{2,4}\)"
    r"|direct[- ]growth|regular[- ]growth|direct plan|plan[- ]growth|\bbond fund\b|\bliquid fund\b"
    r"|^(national bank for agriculture|small industries dev|export import bank|national housing bank)"
    r"|^current assets|\b(etf|fof)\b|(^|\s)funds?$|\bdebt\b|^[a-z ]+ state$|^\d+(\.\d+)?\s+[a-z]",
    re.I)
_FOOT = re.compile(r"(\s*[*#]+)+\s*$")


def clean_name(name):
    s = (name or "").strip()
    s = _FOOT.sub("", s).strip()
    s = re.sub(r"\s*\((?:taiwan|korea|china|hong kong|japan)\)\s*forgn\.?\s*eq\s*$", "", s, flags=re.I)
    s = re.sub(r"\bLtd\.", "Ltd", s)
    s = re.sub(r"\bLimited$", "Ltd", s)
    s = re.sub(r"\bPvt\.", "Pvt", s)
    s = re.sub(r"\s+", " ", s).rstrip(".").strip()
    return s


def is_junk(name):
    n = (name or "").strip()
    if "(not itemised)" in n:      # an ETF's own remainder bucket is kept (it is what makes overlap a floor)
        return False
    return bool(_JUNK.search(n))


def clean_holdings(pairs):
    """pairs: iterable of (name, weight). Returns (dict name->weight rounded to 4dp, dropped list of (name, weight))."""
    out, dropped = {}, []
    for name, w in pairs:
        if w is None:
            continue
        if is_junk(name):
            dropped.append((name, w))
            continue
        c = clean_name(name)
        if not c:
            dropped.append((name, w))
            continue
        out[c] = round(out.get(c, 0.0) + float(w), 4)
    return out, dropped

_CLEAN_STATS = {"funds": 0, "rows_dropped": 0, "weight_dropped": 0.0}
for _fid, _s in SNAPSHOT_SCHEMES.items():
    if _fid > -1000:
        _c, _d = clean_holdings(_s["holdings"].items())
        _CLEAN_STATS["funds"] += 1
        _CLEAN_STATS["rows_dropped"] += len(_d)
        _CLEAN_STATS["weight_dropped"] += sum(w for _, w in _d)
        _s["holdings"] = _c
_CLEAN_STATS["weight_dropped"] = round(_CLEAN_STATS["weight_dropped"], 1)
# Funds with no company shares left after cleaning (money-market, government-securities, fund-of-funds) cannot be compared; hide them.
_NO_EQUITY = {_f for _f, _s in SNAPSHOT_SCHEMES.items() if _f > -1000 and not _s["holdings"]}
_CLEAN_STATS["hidden_no_equity"] = len(_NO_EQUITY)
# --- end v12 holdings cleanup ---------------------------------------------------

app = Flask(__name__, static_folder="static", static_url_path="")
CORS(app)

# ---------- Supabase config (persistent cache layer) ----------
_SUPABASE_RAW = (os.environ.get("SUPABASE_URL") or "").rstrip("/")
if _SUPABASE_RAW.endswith("/rest/v1"):
    _SUPABASE_RAW = _SUPABASE_RAW[: -len("/rest/v1")]
SUPABASE_URL = _SUPABASE_RAW
SUPABASE_KEY = os.environ.get("SUPABASE_KEY") or ""
SUPABASE_ENABLED = bool(SUPABASE_URL and SUPABASE_KEY)
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN") or ""

MFAPI_BASE = "https://api.mfapi.in/mf"

# ---------- Config ----------
MFDATA_BASE = "https://mfdata.in/api/v1"
HOLDINGS_TTL = 60 * 60
HOLDINGS_STALE_OK = 24 * 60 * 60
SEARCH_TTL = 10 * 60
SEARCH_STALE_OK = 6 * 60 * 60
STATS_TTL = 60 * 60
STATS_STALE_OK = 24 * 60 * 60
REQUEST_TIMEOUT = 6
OUTAGE_COOLDOWN = 5 * 60

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://mfdata.in/",
    "Origin": "https://mfdata.in",
}

PLAN_SUFFIXES = [
    " - Direct Plan - Growth", " - Direct Plan - IDCW",
    " - Direct Plan", " - Direct Growth",
    " - Regular Plan - Growth", " - Regular Plan - IDCW",
    " - Regular Plan", " - Regular Growth",
    " - IDCW Payout", " - IDCW Reinvestment", " - IDCW",
    " Direct Plan Growth", " Direct Plan IDCW", " Direct Plan",
    " Regular Plan Growth", " Regular Plan IDCW", " Regular Plan",
]

# ---------- State ----------
_lock = Lock()
_holdings_cache = {}
_search_cache = {}
_stats_cache = {"data": None, "fetched_at": 0}
_upstream_outage_until = 0


# ---------- Supabase REST helpers ----------
def _supabase_request(method, path, params=None, body=None, timeout=12):
    if not SUPABASE_ENABLED:
        raise RuntimeError("Supabase not configured")
    url = f"{SUPABASE_URL}/rest/v1/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params, safe=".*,()<>=:")
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Accept": "application/json",
    }
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        headers["Prefer"] = "return=minimal,resolution=merge-duplicates"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body_text = resp.read().decode("utf-8")
        if not body_text:
            return None
        return json.loads(body_text)


def supabase_search_schemes(q, limit=50):
    qe = q.replace("*", "").replace(",", "")
    params = {
        "select": "family_id,name,amc,category,amfi_code",
        "or": f"(name.ilike.*{qe}*,amc.ilike.*{qe}*,category.ilike.*{qe}*)",
        "limit": str(limit),
        "order": "name.asc",
    }
    return _supabase_request("GET", "schemes", params=params) or []


def supabase_get_holdings(family_id):
    scheme_rows = _supabase_request("GET", "schemes", params={
        "select": "family_id,name,amc,category",
        "family_id": f"eq.{family_id}",
        "limit": "1",
    }) or []
    if not scheme_rows:
        return None
    holdings_rows = _supabase_request("GET", "holdings", params={
        "select": "stock_name,weight_pct,sector,as_of_month",
        "family_id": f"eq.{family_id}",
        "order": "weight_pct.desc",
    }) or []
    months = [h.get("as_of_month") for h in holdings_rows if h.get("as_of_month")]
    _cleaned, _ = clean_holdings([(h["stock_name"], h["weight_pct"]) for h in holdings_rows])
    _sector_by = {clean_name(h["stock_name"]): h.get("sector") for h in holdings_rows}
    return {
        "month": months[0] if months else SNAPSHOT_DATE,
        "total_aum": None,
        "equity_pct": None,
        "equity_holdings": [
            {"stock_name": n, "weight_pct": w, "sector": _sector_by.get(n)}
            for n, w in _cleaned.items()
        ],
        "_source": "supabase",
    }


def supabase_count_schemes():
    try:
        rows = _supabase_request("GET", "schemes", params={"select": "family_id"})
        return len(rows or [])
    except Exception:
        return 0


def supabase_upsert(table, rows):
    if not rows:
        return 0
    CHUNK = 500
    inserted = 0
    for i in range(0, len(rows), CHUNK):
        _supabase_request("POST", table, body=rows[i:i + CHUNK], timeout=30)
        inserted += len(rows[i:i + CHUNK])
    return inserted


def _fund_key(name):
    """Stable slug from a fund name. MUST match scrape_groww_v2.py and
    migrations/p2_holdings_history.sql: lower -> non-[a-z0-9] runs -> '-' -> trim '-'."""
    s = (name or "").strip().lower()
    out = []
    prev_dash = False
    for ch in s:
        if ch.isascii() and ch.isalnum():
            out.append(ch)
            prev_dash = False
        elif not prev_dash:
            out.append("-")
            prev_dash = True
    return "".join(out).strip("-")


def supabase_history_for_key(fund_key):
    """All history rows for one fund_key, newest month first."""
    return _supabase_request("GET", "holdings_history", params={
        "select": "fund_name,amc,stock_name,weight_pct,sector,as_of_month",
        "fund_key": f"eq.{fund_key}",
        "order": "as_of_month.desc",
    }) or []


def _upstream_is_down():
    return time.time() < _upstream_outage_until


def _mark_upstream_down():
    global _upstream_outage_until
    _upstream_outage_until = time.time() + OUTAGE_COOLDOWN


def _http_get_json(url, retries=1, timeout=None):
    t = timeout if timeout is not None else REQUEST_TIMEOUT
    last_err = None
    for attempt in range(retries + 1):
        if attempt > 0:
            time.sleep(0.4)
        try:
            req = urllib.request.Request(url, headers=HTTP_HEADERS)
            with urllib.request.urlopen(req, timeout=t) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (408, 429, 500, 502, 503, 504, 522, 524):
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last_err = e
            continue
    raise last_err if last_err else RuntimeError("Unknown error")


def _fresh(entry, ttl):
    return (
        entry
        and entry.get("data") is not None
        and (time.time() - entry.get("fetched_at", 0) < ttl)
    )


def _stale_ok(entry, stale_ttl):
    return (
        entry
        and entry.get("data") is not None
        and (time.time() - entry.get("fetched_at", 0) < stale_ttl)
    )


def _strip_plan_suffix(name):
    if not name:
        return ""
    n = name.strip()
    for suf in PLAN_SUFFIXES:
        if n.endswith(suf):
            return n[: -len(suf)].strip()
    return n


# ---------- Frontend ----------
@app.route("/")
def index():
    return send_from_directory("static", "index.html")

@app.route("/robots.txt")
def robots():
    return send_from_directory("static", "robots.txt")

@app.route("/sitemap.xml")
def sitemap():
    return send_from_directory("static", "sitemap.xml")

@app.route("/llms.txt")
def llms_txt():
    return send_from_directory("static", "llms.txt", mimetype="text/plain")

@app.route("/blog")
@app.route("/blog/")
def blog_index():
    return send_from_directory("static/blog", "index.html")

@app.route("/sif")
@app.route("/sif/")
def sif_hub():
    return send_from_directory("static", "sif.html")

@app.route("/gift-city")
@app.route("/gift-city/")
def gift_city_hub():
    return send_from_directory("static", "gift-city.html")

@app.route("/reits")
@app.route("/reits/")
def reits_hub():
    return send_from_directory("static", "reits.html")

REIT_PAGES = {"embassy-office-parks-reit", "mindspace-business-parks-reit", "brookfield-india-reit",
              "nexus-select-trust", "knowledge-realty-trust", "bagmane-prime-office-reit", "yields", "income-calculator"}

@app.route("/reits/<slug>")
@app.route("/reits/<slug>/")
def reit_page(slug):
    if slug not in REIT_PAGES:
        abort(404)
    return send_from_directory("static/reits", slug + ".html")

@app.route("/reit-yield-tracker")
def reit_yield_alias():
    return redirect("/reits/yields", code=301)

@app.route("/privacy")
@app.route("/privacy/")
def privacy_page():
    return send_from_directory("static", "privacy.html")


@app.route("/international")
@app.route("/international/")
def international_hub():
    return send_from_directory("static", "international.html")

BLOG_REDIRECTS = {
    "best-mutual-fund-combinations-no-overlap": "best-mutual-fund-combinations-low-overlap",
    "how-many-mutual-funds-to-hold": "how-many-mutual-funds-should-you-hold",
    "flexi-cap-vs-large-cap": "flexi-cap-vs-large-cap-overlap",
    "large-cap-fund-overlap": "large-cap-fund-overlap-india",
}


@app.after_request
def cache_static_css(resp):
    """Compiled stylesheet is content-hashed via ?v=, so it can be cached for a year."""
    if request.path.startswith("/css/"):
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return resp


@app.before_request
def legacy_blog_redirects():
    """301 old thin duplicate posts to their replacements (also covers the .html form)."""
    p = request.path
    if p.startswith("/blog/"):
        slug = p[len("/blog/"):].rstrip("/")
        if slug.endswith(".html"):
            slug = slug[:-5]
        target = BLOG_REDIRECTS.get(slug)
        if target:
            return redirect("/blog/" + target, code=301)


@app.route("/blog/<slug>")
def blog_post(slug):
    return send_from_directory("static/blog", f"{slug}.html")


# ---------- API ----------
@app.route("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "holdings_cached": len(_holdings_cache),
        "search_cached": len(_search_cache),
        "snapshot_funds": len(SNAPSHOT_SCHEMES) - len(_NO_EQUITY),
        "data_source": "snapshot (primary) + mfdata.in (supplementary)",
    })


def _snapshot_stats():
    amcs = {s["amc"] for s in SNAPSHOT_SCHEMES.values()}
    return {
        "total_schemes": len(SNAPSHOT_SCHEMES) - len(_NO_EQUITY),
        "total_amcs": len(amcs),
        "latest_holdings_month": SNAPSHOT_DATE,
        "_source": "snapshot",
    }


def _snapshot_search(q):
    ql = (q or "").lower()
    results = []
    for fid, s in SNAPSHOT_SCHEMES.items():
        hay = f"{s['name']} {s['amc']} {s.get('category', '')}".lower()
        if ql in hay:
            results.append({
                "family_id": fid,
                "name": s["name"],
                "category": s.get("category"),
                "amc": s["amc"],
                "amfi_code": None,
                "_source": "snapshot",
            })
    results.sort(key=lambda x: x["name"].lower())
    return results


def _snapshot_holdings_payload(fid):
    s = SNAPSHOT_SCHEMES[fid]
    return {
        "month": s.get("month", SNAPSHOT_DATE),
        "total_aum": None,
        "equity_pct": None,
        "equity_holdings": [
            {"stock_name": stock, "weight_pct": weight, "sector": None}
            for stock, weight in s["holdings"].items()
        ],
        "_source": "snapshot",
    }


# ============================================================
# SEARCH — Snapshot is PRIMARY, live sources supplement
# ============================================================
@app.route("/api/search")
def api_search():
    q = (request.args.get("q") or "").strip()
    if len(q) < 2:
        return jsonify([])

    key = q.lower()

    # 1) ALWAYS start with snapshot results (primary — always available)
    results_by_name = {}
    for fid, s in SNAPSHOT_SCHEMES.items():
        hay = f"{s['name']} {s['amc']} {s.get('category', '')}".lower()
        if key in hay:
            clean_name = s["name"].lower().strip()
            results_by_name[clean_name] = {
                "family_id": fid,
                "name": s["name"],
                "category": s.get("category"),
                "amc": s["amc"],
                "amfi_code": None,
                "_source": "snapshot",
            }

    # 2) Supplement with Supabase (if configured)
    if SUPABASE_ENABLED:
        try:
            sb_results = supabase_search_schemes(q)
            for r in (sb_results or []):
                clean_name = (r.get("name") or "").lower().strip()
                if clean_name not in results_by_name:
                    results_by_name[clean_name] = r
        except Exception as e:
            print(f"[supabase] search failed for '{q}': {e}")

    # 3) Supplement with MFData.in (only if not in outage — bonus, not required)
    if not _upstream_is_down():
        with _lock:
            cached = _search_cache.get(key)
        if _fresh(cached, SEARCH_TTL):
            for r in cached["data"]:
                clean_name = (r.get("name") or "").lower().strip()
                if clean_name not in results_by_name:
                    results_by_name[clean_name] = r
        else:
            url = f"{MFDATA_BASE}/search?q={urllib.parse.quote(q)}"
            try:
                resp = _http_get_json(url)
                schemes = resp.get("data", []) if isinstance(resp, dict) else []
                by_family = {}
                for s in schemes:
                    fid = s.get("family_id")
                    if not fid:
                        continue
                    is_direct = s.get("plan_type") == "direct"
                    is_growth = "Growth" in (s.get("name") or "") or "IDCW" not in (s.get("name") or "")
                    priority = (1 if is_direct else 0) * 10 + (1 if is_growth else 0)
                    existing = by_family.get(fid)
                    if not existing or priority > existing["_priority"]:
                        by_family[fid] = {
                            "family_id": fid,
                            "name": _strip_plan_suffix(s.get("name") or ""),
                            "category": s.get("category"),
                            "amc": s.get("amc_name"),
                            "amfi_code": s.get("amfi_code"),
                            "_priority": priority,
                        }
                live_results = []
                for entry in by_family.values():
                    entry.pop("_priority", None)
                    live_results.append(entry)
                with _lock:
                    _search_cache[key] = {"data": live_results, "fetched_at": time.time()}
                for r in live_results:
                    clean_name = (r.get("name") or "").lower().strip()
                    if clean_name not in results_by_name:
                        results_by_name[clean_name] = r
            except Exception:
                _mark_upstream_down()

    result = sorted((r for r in results_by_name.values() if r.get("family_id") not in _NO_EQUITY), key=lambda x: (x.get("name") or "").lower())
    return jsonify(result)


# ============================================================
# STATS — Snapshot is PRIMARY
# ============================================================
@app.route("/api/stats")
def api_stats():
    # Snapshot stats are always the base
    stats = _snapshot_stats()

    # Enrich with live data if available (non-blocking)
    if not _upstream_is_down():
        try:
            resp = _http_get_json(f"{MFDATA_BASE}/stats")
            live_data = resp.get("data", {})
            if live_data.get("total_schemes", 0) > stats.get("total_schemes", 0):
                stats["total_schemes_live"] = live_data["total_schemes"]
            if live_data.get("latest_holdings_month"):
                stats["latest_holdings_month"] = live_data["latest_holdings_month"]
            stats["_live_available"] = True
        except Exception:
            _mark_upstream_down()
            stats["_live_available"] = False

    return jsonify(stats)


# ============================================================
# HOLDINGS — Snapshot for negative IDs, live for positive
# ============================================================
@app.route("/api/data-quality")
def api_data_quality():
    return jsonify({"holdings_cleanup": _CLEAN_STATS})


@app.route("/mutual-fund-overlap-checker")
@app.route("/mutual-fund-overlap-checker/")
def overlap_checker_page():
    # Consolidated into the homepage, which hosts the actual tool (Dec 2026)
    return redirect("/", code=301)


@app.route("/fund-overlap")
@app.route("/fund-overlap/")
def fund_overlap_hub():
    return send_from_directory("static", "fund-overlap.html")


@app.route("/fund-overlap/<slug>")
def fund_overlap_page(slug):
    return send_from_directory("static/fund-overlap", f"{slug}.html")


@app.route("/us-investing-cost-calculator")
@app.route("/us-investing-cost-calculator/")
def us_cost_calculator_page():
    return send_from_directory("static", "us-investing-cost-calculator.html")


@app.route("/lump-sum-vs-sip-calculator")
@app.route("/lump-sum-vs-sip-calculator/")
def lump_sum_vs_sip_page():
    return send_from_directory("static", "lump-sum-vs-sip-calculator.html")


@app.route("/switch-cost-calculator")
@app.route("/switch-cost-calculator/")
def switch_cost_page():
    return send_from_directory("static", "switch-cost-calculator.html")


@app.route("/stocks")
@app.route("/stocks/")
def stocks_hub():
    return send_from_directory("static", "stocks.html")


@app.route("/stocks/<slug>")
@app.route("/stocks/<slug>/")
def stock_page(slug):
    if not re.fullmatch(r"[a-z0-9-]+", slug) or not os.path.exists(os.path.join(app.static_folder, "stocks", slug + ".html")):
        abort(404)
    return send_from_directory("static/stocks", slug + ".html")


@app.route("/sif-screener")
@app.route("/sif-screener/")
def sif_screener_page():
    return send_from_directory("static", "sif-screener.html")


@app.route("/xray")
@app.route("/xray/")
def xray_page():
    return send_from_directory("static", "xray.html")


@app.route("/api/xray/index")
def api_xray_index():
    """Lightweight fund list for the Portfolio X-Ray (client-side matching). Snapshot funds with company holdings only."""
    out = [{"id": fid, "name": s["name"], "amc": s.get("amc", ""), "category": s.get("category", "")}
           for fid, s in SNAPSHOT_SCHEMES.items() if fid not in _NO_EQUITY]
    resp = jsonify(out)
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


_LEARN_SLUGS = ['candlesticks-and-volume', 'diversification-and-overlap', 'drawdowns-and-recovery', 'journal', 'lab', 'reading-a-price-chart', 'risk-return-and-volatility', 'sip-vs-lump-sum', 'stocks-indexes-and-funds', 'trends-and-moving-averages', 'what-is-the-stock-market']


@app.route("/learn")
@app.route("/learn/")
def learn_hub():
    return send_from_directory("static", "learn.html")


@app.route("/learn/<slug>")
def learn_page(slug):
    if slug not in _LEARN_SLUGS:
        return send_from_directory("static", "learn.html"), 404
    return send_from_directory("static/learn", f"{slug}.html")


@app.route("/api/holdings/<int(signed=True):family_id>")
def api_holdings(family_id):
    # Snapshot entries (negative IDs) — serve directly
    if family_id < 0:
        if family_id in SNAPSHOT_SCHEMES:
            return jsonify(_snapshot_holdings_payload(family_id))
        if SUPABASE_ENABLED:
            try:
                data = supabase_get_holdings(family_id)
                if data and data.get("equity_holdings"):
                    return jsonify(data)
            except Exception as e:
                print(f"[supabase] holdings failed for {family_id}: {e}")
        return jsonify({"error": "Unknown snapshot fund"}), 404

    # Positive IDs — try cache, Supabase, then MFData.in
    with _lock:
        cached = _holdings_cache.get(family_id)
        if _fresh(cached, HOLDINGS_TTL):
            return jsonify(cached["data"])

    if SUPABASE_ENABLED:
        try:
            data = supabase_get_holdings(family_id)
            if data and data.get("equity_holdings"):
                with _lock:
                    _holdings_cache[family_id] = {"data": data, "fetched_at": time.time()}
                return jsonify(data)
        except Exception as e:
            print(f"[supabase] holdings failed for {family_id}: {e}")

    if _upstream_is_down():
        if _stale_ok(cached, HOLDINGS_STALE_OK):
            return jsonify(cached["data"])
        return jsonify({"error": "Live data source temporarily unavailable. Try a snapshot fund instead."}), 503

    url = f"{MFDATA_BASE}/families/{family_id}/holdings"
    try:
        resp = _http_get_json(url)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return jsonify({"error": "Holdings not available for this fund"}), 404
        _mark_upstream_down()
        if _stale_ok(cached, HOLDINGS_STALE_OK):
            return jsonify(cached["data"])
        return jsonify({"error": f"Upstream returned {e.code}"}), 502
    except Exception as e:
        _mark_upstream_down()
        if _stale_ok(cached, HOLDINGS_STALE_OK):
            return jsonify(cached["data"])
        return jsonify({"error": f"Upstream unavailable: {e}"}), 502

    if resp.get("status") != "success" or not resp.get("data"):
        if _stale_ok(cached, HOLDINGS_STALE_OK):
            return jsonify(cached["data"])
        return jsonify({"error": "No holdings data"}), 404

    payload = resp["data"]
    with _lock:
        _holdings_cache[family_id] = {"data": payload, "fetched_at": time.time()}
    return jsonify(payload)


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    global _upstream_outage_until
    with _lock:
        _holdings_cache.clear()
        _search_cache.clear()
        _stats_cache["data"] = None
        _stats_cache["fetched_at"] = 0
    _upstream_outage_until = 0
    return jsonify({"status": "refreshed"})


# ============================================================
# P2 — Monthly Portfolio Change Tracker
# GET /api/portfolio/diff?names=<fund name>&names=<...>[&from=YYYY-MM&to=YYYY-MM]
# Reads holdings_history (keyed by stable fund_key) and returns per-fund and
# portfolio-level added / exited / re-weighted stocks between two months.
# ============================================================
@app.route("/api/portfolio/diff")
def api_portfolio_diff():
    if not SUPABASE_ENABLED:
        return jsonify({
            "status": "unavailable",
            "message": "History storage is not configured.",
        })

    names = request.args.getlist("names")
    names = [n.strip() for n in names if n and n.strip()][:25]
    if not names:
        return jsonify({"status": "no_funds", "message": "No funds provided."})

    MIN_DELTA = 0.05  # ignore sub-0.05pp wobble (rounding noise)

    funds_data = {}     # fund_key -> {name, amc, months:{month:{stock:{w,sector}}}}
    all_months = set()
    for nm in names:
        fk = _fund_key(nm)
        if fk in funds_data:
            continue
        try:
            rows = supabase_history_for_key(fk)
        except Exception as e:
            print(f"[history] fetch failed for {fk}: {e}")
            rows = []
        months, disp_name, disp_amc = {}, nm, ""
        for r in rows:
            m = r.get("as_of_month")
            if not m:
                continue
            all_months.add(m)
            months.setdefault(m, {})[r["stock_name"]] = {
                "w": float(r["weight_pct"]),
                "sector": r.get("sector"),
            }
            disp_name = r.get("fund_name") or disp_name
            disp_amc = r.get("amc") or disp_amc
        funds_data[fk] = {"name": disp_name, "amc": disp_amc, "months": months}

    months_sorted = sorted(all_months)
    if len(months_sorted) < 2:
        return jsonify({
            "status": "insufficient_history",
            "available_months": months_sorted,
            "message": ("Month-over-month changes appear once at least two "
                        "monthly snapshots have been captured."),
        })

    # Resolve the comparison window
    req_from = request.args.get("from")
    req_to = request.args.get("to")
    to_month = req_to if req_to in months_sorted else months_sorted[-1]
    if req_from in months_sorted and req_from != to_month:
        from_month = req_from
    else:
        earlier = [m for m in months_sorted if m < to_month]
        from_month = earlier[-1] if earlier else months_sorted[0]

    def diff_maps(a, b):
        added, removed, changed = [], [], []
        for stock, info in b.items():
            if stock not in a:
                added.append({"stock_name": stock,
                              "weight_pct": round(info["w"], 2),
                              "sector": info.get("sector")})
            else:
                d = info["w"] - a[stock]["w"]
                if abs(d) >= MIN_DELTA:
                    changed.append({"stock_name": stock,
                                    "from_pct": round(a[stock]["w"], 2),
                                    "to_pct": round(info["w"], 2),
                                    "delta": round(d, 2)})
        for stock, info in a.items():
            if stock not in b:
                removed.append({"stock_name": stock,
                                "weight_pct": round(info["w"], 2),
                                "sector": info.get("sector")})
        added.sort(key=lambda x: -x["weight_pct"])
        removed.sort(key=lambda x: -x["weight_pct"])
        changed.sort(key=lambda x: -abs(x["delta"]))
        return added, removed, changed

    funds_out = []
    agg = {from_month: {}, to_month: {}}
    n_with_data = {from_month: 0, to_month: 0}

    for fk, fd in funds_data.items():
        a = fd["months"].get(from_month, {})
        b = fd["months"].get(to_month, {})
        if not a and not b:
            continue
        added, removed, changed = diff_maps(a, b)
        funds_out.append({
            "fund_key": fk,
            "name": fd["name"],
            "amc": fd["amc"],
            "has_from": bool(a),
            "has_to": bool(b),
            "added": added,
            "removed": removed,
            "changed": changed,
            "summary": {"added": len(added), "removed": len(removed),
                        "changed": len(changed)},
        })
        for mlabel, mp in ((from_month, a), (to_month, b)):
            if mp:
                n_with_data[mlabel] += 1
                for stock, info in mp.items():
                    agg[mlabel][stock] = agg[mlabel].get(stock, 0.0) + info["w"]

    def norm_agg(mlabel):
        n = max(1, n_with_data[mlabel])
        return {s: w / n for s, w in agg[mlabel].items()}

    a_agg, b_agg = norm_agg(from_month), norm_agg(to_month)
    pa, pr, pc = [], [], []
    for stock, w in b_agg.items():
        if stock not in a_agg:
            pa.append({"stock_name": stock, "weight_pct": round(w, 2)})
        else:
            d = w - a_agg[stock]
            if abs(d) >= MIN_DELTA:
                pc.append({"stock_name": stock,
                           "from_pct": round(a_agg[stock], 2),
                           "to_pct": round(w, 2), "delta": round(d, 2)})
    for stock, w in a_agg.items():
        if stock not in b_agg:
            pr.append({"stock_name": stock, "weight_pct": round(w, 2)})
    pa.sort(key=lambda x: -x["weight_pct"])
    pr.sort(key=lambda x: -x["weight_pct"])
    pc.sort(key=lambda x: -abs(x["delta"]))

    funds_out.sort(key=lambda f: -(f["summary"]["added"]
                                   + f["summary"]["removed"]
                                   + f["summary"]["changed"]))

    return jsonify({
        "status": "ok",
        "from_month": from_month,
        "to_month": to_month,
        "available_months": months_sorted,
        "funds": funds_out,
        "portfolio": {
            "added": pa, "removed": pr, "changed": pc,
            "note": "Average stock weight across your tracked funds.",
        },
    })


# ---------- Admin endpoints ----------
def _require_admin():
    if not ADMIN_TOKEN:
        return jsonify({"error": "ADMIN_TOKEN env var not set"}), 503
    provided = request.headers.get("X-Admin-Token") or request.args.get("token", "")
    if provided != ADMIN_TOKEN:
        return jsonify({"error": "Unauthorized"}), 401
    return None


@app.route("/api/admin/status")
def admin_status():
    err = _require_admin()
    if err:
        return err
    return jsonify({
        "supabase_enabled": SUPABASE_ENABLED,
        "supabase_url": SUPABASE_URL if SUPABASE_ENABLED else None,
        "supabase_scheme_count": supabase_count_schemes() if SUPABASE_ENABLED else 0,
        "upstream_outage_active": _upstream_is_down(),
        "snapshot_count": len(SNAPSHOT_SCHEMES),
    })


@app.route("/api/admin/seed-snapshot", methods=["GET", "POST"])
def admin_seed_snapshot():
    err = _require_admin()
    if err:
        return err
    if not SUPABASE_ENABLED:
        return jsonify({"error": "Supabase not configured"}), 503

    scheme_rows = []
    holdings_rows = []
    for fid, s in SNAPSHOT_SCHEMES.items():
        scheme_rows.append({
            "family_id": fid,
            "name": s["name"],
            "amc": s["amc"],
            "category": s.get("category"),
            "amfi_code": None,
        })
        for stock, weight in s["holdings"].items():
            holdings_rows.append({
                "family_id": fid,
                "stock_name": stock,
                "weight_pct": weight,
                "sector": None,
                "as_of_month": s.get("month", SNAPSHOT_DATE),
            })

    try:
        s_count = supabase_upsert("schemes", scheme_rows)
        h_count = supabase_upsert("holdings", holdings_rows)
        return jsonify({
            "status": "ok",
            "schemes_seeded": s_count,
            "holdings_seeded": h_count,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/admin/seed-holdings-batch", methods=["GET", "POST"])
def admin_seed_holdings_batch():
    err = _require_admin()
    if err:
        return err
    if not SUPABASE_ENABLED:
        return jsonify({"error": "Supabase not configured"}), 503

    batch_size = min(int(request.args.get("batch_size", "50")), 100)

    try:
        all_schemes = _supabase_request("GET", "schemes", params={
            "select": "family_id",
            "family_id": "gt.0",
            "limit": "10000",
        }) or []
        existing_holdings = _supabase_request("GET", "holdings", params={
            "select": "family_id",
            "limit": "100000",
        }) or []
    except Exception as e:
        return jsonify({"error": f"Supabase query failed: {e}"}), 502

    with_holdings = {h["family_id"] for h in existing_holdings}
    pending = [s["family_id"] for s in all_schemes if s["family_id"] not in with_holdings]

    if not pending:
        return jsonify({
            "status": "complete",
            "total_schemes": len(all_schemes),
            "schemes_with_holdings": len(with_holdings),
            "remaining": 0,
        })

    batch = pending[:batch_size]
    seeded = 0
    errors = 0
    for fid in batch:
        try:
            url = f"{MFDATA_BASE}/families/{fid}/holdings"
            resp = _http_get_json(url, timeout=30, retries=2)
            if resp.get("status") != "success":
                errors += 1
                continue
            payload = resp.get("data", {})
            month = payload.get("month")
            rows = [
                {
                    "family_id": fid,
                    "stock_name": h["stock_name"],
                    "weight_pct": h["weight_pct"],
                    "sector": h.get("sector"),
                    "as_of_month": month,
                }
                for h in payload.get("equity_holdings", [])
                if h.get("stock_name") and h.get("weight_pct") is not None
            ]
            if rows:
                supabase_upsert("holdings", rows)
                seeded += 1
            time.sleep(2.2)
        except Exception:
            errors += 1

    return jsonify({
        "status": "batch_done",
        "batch_size": len(batch),
        "seeded_this_batch": seeded,
        "errors_this_batch": errors,
        "total_remaining": len(pending) - len(batch),
        "total_schemes": len(all_schemes),
        "schemes_with_holdings": len(with_holdings) + seeded,
    })


@app.route("/api/admin/seed-from-mfdata", methods=["GET", "POST"])
def admin_seed_from_mfdata():
    err = _require_admin()
    if err:
        return err
    if not SUPABASE_ENABLED:
        return jsonify({"error": "Supabase not configured"}), 503

    cats_param = request.args.get("categories", "")
    if cats_param:
        categories = [c.strip() for c in cats_param.split(",") if c.strip()]
    else:
        categories = [
            "Flexi Cap", "Large Cap", "Large & Mid Cap", "Mid Cap", "Small Cap",
            "Multi Cap", "ELSS", "Focused Fund", "Value Fund", "Contra Fund",
            "Index Funds", "Sectoral/Thematic", "Dividend Yield Fund",
            "Multi Asset Allocation", "Aggressive Hybrid Fund",
            "Balanced Advantage Fund", "Equity Savings",
        ]
    max_per_cat = int(request.args.get("max_per_category", "200"))
    fetch_holdings = request.args.get("fetch_holdings", "0") == "1"

    families = {}
    fetched_log = []
    for cat in categories:
        try:
            url = (
                f"{MFDATA_BASE}/schemes?category={urllib.parse.quote(cat)}"
                f"&plan_type=direct&limit={max_per_cat}"
            )
            resp = _http_get_json(url, timeout=45, retries=2)
            for s in resp.get("data", []):
                fid = s.get("family_id")
                if not fid or fid in families:
                    continue
                families[fid] = {
                    "family_id": fid,
                    "name": _strip_plan_suffix(s.get("name") or ""),
                    "amc": s.get("amc_name"),
                    "category": s.get("category") or cat,
                    "amfi_code": s.get("amfi_code"),
                }
            fetched_log.append({"category": cat, "running_total": len(families)})
            time.sleep(2.0)
        except Exception as e:
            fetched_log.append({"category": cat, "error": str(e)})

    if not families:
        return jsonify({
            "status": "no_data",
            "error": "MFData.in returned no schemes",
            "log": fetched_log,
        }), 502

    scheme_rows = list(families.values())
    schemes_seeded = supabase_upsert("schemes", scheme_rows)

    holdings_seeded = 0
    holdings_errors = 0
    if fetch_holdings:
        for fid in families:
            try:
                url = f"{MFDATA_BASE}/families/{fid}/holdings"
                resp = _http_get_json(url, timeout=30, retries=2)
                if resp.get("status") != "success":
                    continue
                payload = resp.get("data", {})
                month = payload.get("month")
                rows = [
                    {
                        "family_id": fid,
                        "stock_name": h["stock_name"],
                        "weight_pct": h["weight_pct"],
                        "sector": h.get("sector"),
                        "as_of_month": month,
                    }
                    for h in payload.get("equity_holdings", [])
                    if h.get("stock_name") and h.get("weight_pct") is not None
                ]
                if rows:
                    supabase_upsert("holdings", rows)
                    holdings_seeded += len(rows)
                time.sleep(2.5)
            except Exception:
                holdings_errors += 1

    return jsonify({
        "status": "ok",
        "schemes_seeded": schemes_seeded,
        "holdings_seeded": holdings_seeded,
        "holdings_errors": holdings_errors,
        "categories_log": fetched_log,
    })


# ---------- Run ----------
if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    is_local = os.environ.get("PORT") is None
    print()
    print("=" * 60)
    print("  MF Overlap App — backend running")
    print("=" * 60)
    print(f"  Snapshot funds : {len(SNAPSHOT_SCHEMES)} (primary)")
    print(f"  Live source    : mfdata.in (supplementary)")
    if is_local:
        print(f"  Open in browser: http://localhost:{port}")
        print(f"  To stop: press Ctrl+C in this window")
    else:
        print(f"  Listening on port {port}")
    print("=" * 60)
    print()
    app.run(host="0.0.0.0", port=port, debug=False)

