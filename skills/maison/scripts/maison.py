#!/usr/bin/env python3
"""Deterministic house valuation helpers for France (stdlib only).

Subcommands:
  geocode "<address>"          -> lat, lon, INSEE code, match score/type (api-adresse.data.gouv.fr)
  risks <lat> <lon>            -> Géorisques: risks at the address + CatNat history of the commune
  estimate <subject.json> [--json]
                               -> DVF comparables, adjustments, value range, price check, score

Run with `python3 -B -I` (no bytecode in the skill folder, isolated imports).
Every number is computed here from public data and ../references/params.json: the same
subject.json (with `today` set) and the same DVF release give the same result.
Web responses are parsed into typed fields; raw bodies are never printed.
"""
import csv
import http.client
import json
import math
import os
import statistics
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
PARAMS = json.load(open(os.path.join(HERE, "..", "references", "params.json"), encoding="utf-8"))
CACHE = os.path.expanduser(os.environ.get("MAISON_CACHE", "~/.cache/maison-dvf"))
DVF_URL = "https://files.data.gouv.fr/geo-dvf/latest/csv/{year}/communes/{dep}/{insee}.csv"
NO_DVF_DEPS = {"57", "67", "68", "976"}  # Alsace-Moselle (Livre foncier) and Mayotte
UA = {"User-Agent": "maison-skill/1.0", "Accept": "application/json"}
RISK_LEVELS = tuple(PARAMS["score"]["risks"]["penalty"])
NET_ERRORS = (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError, ValueError)
WARNINGS = []  # filled by helpers, printed in the report
YES, NO, UNKNOWN = {"oui", "true", "yes", "1"}, {"non", "false", "no", "0", "aucun", "aucune"}, {"inconnu", "unknown", ""}


def die(msg):
    sys.exit(f"error: {msg}")


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)


def norm(s):
    """lower-case ASCII: 'Élevé' -> 'eleve'."""
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().strip().lower()


def dep_of(insee):
    return insee[:3] if insee.startswith("97") else insee[:2]


# ---------------------------------------------------------------- geocode / risks
def geocode(address):
    q = urllib.parse.urlencode({"q": address, "limit": 1})
    try:
        feats = get_json(f"https://api-adresse.data.gouv.fr/search/?{q}").get("features") or []
    except urllib.error.HTTPError as e:
        if e.code < 500:
            die(f"geocoding refused the address ({e.code}): give a real address, street or commune")
        die(f"geocoding service unavailable ({e.code}): retry later or pass insee/lat/lon")
    if not feats:
        die(f"address not found: {address}")
    p, (lon, lat) = feats[0]["properties"], feats[0]["geometry"]["coordinates"]
    return {"label": p.get("label"), "score": round(p.get("score", 0), 2), "type": p.get("type"),
            "lat": lat, "lon": lon, "insee": p.get("citycode"), "postcode": p.get("postcode")}


def risks(lat, lon):
    o = get_json(f"https://georisques.gouv.fr/api/v1/resultats_rapport_risque?latlon={lon},{lat}")
    commune = o.get("commune") or {}
    out = {"adresse": (o.get("adresse") or {}).get("libelle"), "commune": commune.get("libelle"),
           "insee": commune.get("codeInsee"), "url": o.get("url"), "present": [], "absent": [], "catnat": None}
    for family in ("risquesNaturels", "risquesTechnologiques"):
        for key, r in (o.get(family) or {}).items():
            if not isinstance(r, dict):
                continue
            if r.get("present"):
                out["present"].append({"famille": family, "cle": key, "libelle": r.get("libelle"),
                                       "statut_adresse": r.get("libelleStatutAdresse"),
                                       "statut_commune": r.get("libelleStatutCommune")})
            else:
                out["absent"].append(key)
    if out["insee"]:
        try:
            ev = get_json(f"https://georisques.gouv.fr/api/v1/gaspar/catnat?code_insee={out['insee']}&page_size=100").get("data") or []
            by_kind = {}
            for e in ev:
                by_kind.setdefault(e.get("libelle_risque_jo") or "?", []).append(e.get("date_debut_evt") or "")

            def ymd(d):  # dd/mm/yyyy -> yyyymmdd for sorting
                return "".join(reversed(d.split("/")))
            out["catnat"] = {"arretes_lus": len(ev), "par_type": {k: {"n": len(v), "derniers": sorted(v, key=ymd)[-5:]}
                                                                 for k, v in by_kind.items()}}
        except NET_ERRORS as e:
            out["catnat"] = f"indisponible ({type(e).__name__})"
    return out


# ---------------------------------------------------------------- DVF loading
def dvf_rows(insee, year):
    path = os.path.join(CACHE, str(year), f"{insee}.csv")
    fresh = os.path.exists(path) and (year < date.today().year - 1  # older years are final
                                      or time.time() - os.path.getmtime(path) < PARAMS["cache_days"] * 86400)
    if not fresh:
        url = DVF_URL.format(year=year, dep=dep_of(insee), insee=insee)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                data = r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return []  # no sale that year, or year not published yet
            if not os.path.exists(path):
                die(f"DVF download {year}/{insee} failed ({e.code})")
            WARNINGS.append(f"DVF {year}/{insee} : téléchargement en échec ({e.code}), copie en cache utilisée")
            data = None
        except NET_ERRORS as e:
            if not os.path.exists(path):
                die(f"DVF download {year}/{insee} failed ({type(e).__name__})")
            WARNINGS.append(f"DVF {year}/{insee} : téléchargement en échec ({type(e).__name__}), copie en cache utilisée")
            data = None
    if not fresh and data is not None:
        if not data.startswith(b"id_mutation,"):
            die(f"DVF {year}/{insee}: response is not a DVF CSV (proxy or error page?)")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fnum(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def house_sales(rows):
    """One record per DVF mutation that is the sale of exactly one house (+ outbuildings/land)."""
    muts = {}
    for r in rows:
        muts.setdefault(r["id_mutation"], []).append(r)
    sales = []
    for mid, rs in muts.items():
        if rs[0]["nature_mutation"] != "Vente":
            continue
        types = {r["type_local"] for r in rs if r["type_local"]}
        if types - {"Maison", "Dépendance"}:
            continue  # apartment or commercial premises in the same deed
        houses = {(r["id_parcelle"], r["surface_reelle_bati"], r["nombre_pieces_principales"])
                  for r in rs if r["type_local"] == "Maison"}
        if len(houses) != 1:
            continue  # 0 houses, or several houses sold under one price
        h = next(r for r in rs if r["type_local"] == "Maison")
        price, surf = fnum(h["valeur_fonciere"]), fnum(h["surface_reelle_bati"])
        if not price or not surf or surf < 20 or price < 10000:
            continue
        # land: one row per (parcel, culture), repeated for every local of the deed
        land = sum(fnum(v) or 0 for v in {(r["id_parcelle"], r["code_nature_culture"], r["surface_terrain"]): r["surface_terrain"]
                                          for r in rs if r["surface_terrain"]}.values())
        sales.append({"id": mid, "date": h["date_mutation"], "price": price, "surface": surf, "land": land,
                      "rooms": int(fnum(h["nombre_pieces_principales"]) or 0), "insee": h["code_commune"],
                      "commune": h["nom_commune"], "lat": fnum(h["latitude"]), "lon": fnum(h["longitude"]),
                      "address": " ".join(x for x in (h["adresse_numero"], h["adresse_nom_voie"]) if x).strip()})
    return sales


def km(lat1, lon1, lat2, lon2):
    if None in (lat1, lon1, lat2, lon2):
        return None
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


def nearby_communes(insee, lat, lon, radius_km, warnings):
    """INSEE codes whose town-hall centre lies within radius (own and neighbouring départements)."""
    codes = {insee}
    if lat is None:
        return sorted(codes)
    deps, allc = {dep_of(insee)}, []
    try:
        dlat, dlon = radius_km / 111, radius_km / (111 * math.cos(lat * math.pi / 180))
        for i in range(8):  # probe the circle every 45° for a département border
            a = i * math.pi / 4
            for c in get_json(f"https://geo.api.gouv.fr/communes?lat={lat + dlat * math.sin(a)}&lon={lon + dlon * math.cos(a)}&fields=codeDepartement"):
                deps.add(c["codeDepartement"])
        for dep in sorted(deps - NO_DVF_DEPS):
            allc += get_json(f"https://geo.api.gouv.fr/communes?codeDepartement={dep}&fields=code,centre&format=json")
    except NET_ERRORS as e:
        warnings.append(f"geo.api.gouv.fr indisponible ({type(e).__name__}) : comparables de la seule commune du bien")
        return sorted(codes)
    for c in allc:
        clon, clat = (c.get("centre") or {}).get("coordinates", (None, None))
        d = km(lat, lon, clat, clon)
        if d is not None and d <= radius_km:
            codes.add(c["code"])
    return sorted(codes)


# ---------------------------------------------------------------- validation
def feature_pct(key, val):
    """% for a feature, None when unknown. Yes/no features accept true/false/oui/non/inconnu."""
    table = PARAMS["features"].get(key)
    if table is None:
        die(f"unknown feature {key}; known: {list(PARAMS['features'])}")
    if "pct" in table:
        if val is None:
            return None
        v = ("oui" if val else "non") if isinstance(val, bool) else norm(val)
        if v in UNKNOWN:
            return None
        if v in YES:
            return table["pct"]
        if v in NO:
            return 0.0
        die(f"feature {key}={val!r}: use true/false (or \"inconnu\")")
    v = norm(val).replace(" ", "_").replace("-", "_") if val is not None else ""
    if v in UNKNOWN:
        return None
    if v not in table:
        die(f"feature {key}={val!r}: allowed {list(table)} or \"inconnu\"")
    return table[v]


def validate(subj):
    for k in ("surface", "condition", "dpe"):
        if subj.get(k) in (None, ""):
            die(f"subject.{k} is required")
    for k in ("surface", "land", "asking_price", "works_budget", "agency_fee", "land_value_m2", "rooms", "dmto_rate", "lat", "lon"):
        if subj.get(k) is not None and (isinstance(subj[k], bool) or not isinstance(subj[k], (int, float))):
            die(f"subject.{k} must be a number (got {subj[k]!r})")
    for k in ("land", "works_budget", "agency_fee", "rooms", "land_value_m2"):
        if subj.get(k) is not None and subj[k] < 0:
            die(f"subject.{k} must be >= 0")
    for k in ("surface", "asking_price"):
        if subj.get(k) is not None and subj[k] <= 0:
            die(f"subject.{k} must be > 0")
    if subj.get("agency_fee") is not None and 0 < subj["agency_fee"] < 100:
        die("agency_fee is an amount in €, not a rate")
    if subj.get("agency_fee") and subj.get("asking_price") and subj.get("asking_includes_agency_fee", True) and subj["agency_fee"] >= subj["asking_price"]:
        die("agency_fee must be below asking_price")
    if subj.get("asking_includes_agency_fee") not in (None, True, False):
        die("asking_includes_agency_fee must be true or false")
    if (subj.get("lat") is None) != (subj.get("lon") is None):
        die("give both lat and lon, or neither")
    if subj.get("insee") is not None and not (isinstance(subj["insee"], str) and len(subj["insee"]) == 5):
        die('insee must be a 5-character string, e.g. "35238" or "2A004"')
    if subj.get("today") is not None:
        try:
            date.fromisoformat(subj["today"])
        except (TypeError, ValueError):
            die('today must be an ISO date string, e.g. "2026-12-14"')
    for k, typ in (("features", dict), ("risks", list), ("other_pct", list), ("exclude", list), ("communes", list), ("years", list)):
        if subj.get(k) is not None and not isinstance(subj[k], typ):
            die(f"subject.{k} must be a {typ.__name__}")
    if not all(isinstance(x, str) for x in subj.get("exclude") or []):
        die('exclude items are DVF mutation ids as strings, e.g. "2025-459765"')
    if not all(isinstance(x, str) and len(x) == 5 for x in subj.get("communes") or []):
        die("communes items are 5-character INSEE strings")
    if not all(isinstance(x, int) for x in subj.get("years") or []):
        die("years items are integers")
    if not all(isinstance(r, dict) for r in subj.get("risks") or []):
        die('risks items are objects: {"level": "moyen", "label": "…"}')
    subj["dpe"] = str(subj["dpe"]).upper()
    if subj["dpe"] not in PARAMS["dpe_pct"]:
        die(f"dpe must be one of {list(PARAMS['dpe_pct'])}")
    subj["condition"] = norm(subj["condition"])
    if subj["condition"] not in PARAMS["condition"]:
        die(f"condition must be one of {list(PARAMS['condition'])}")
    if subj.setdefault("context", "periurbain") not in PARAMS["tiers"]["km"]:
        die(f"context must be one of {list(PARAMS['tiers']['km'])}")
    for key, val in (subj.get("features") or {}).items():
        feature_pct(key, val)
    for r in subj.get("risks") or []:
        r["level"] = norm(r.get("level", ""))
        if r["level"] not in RISK_LEVELS:
            die(f"risk level {r.get('level')!r}: use one of {list(RISK_LEVELS)}")
    for item in subj.get("other_pct") or []:
        if not (isinstance(item, list) and len(item) == 2 and isinstance(item[0], str)
                and isinstance(item[1], (int, float)) and not isinstance(item[1], bool)):
            die('other_pct items must be ["label", fraction], e.g. ["vue mer", 0.05]')
        if abs(item[1]) > 0.5:
            die(f"other_pct {item}: a fraction (0.05 = +5 %), not a percentage")
    if subj.get("dmto_rate") is not None and not 0.04 < subj["dmto_rate"] < 0.08:
        die("dmto_rate is the TOTAL transfer-tax rate as a fraction, e.g. 0.058066 (département at 4.5 %), 0.063185 (5 %)")
    if subj.get("insee") and dep_of(subj["insee"]) in NO_DVF_DEPS:
        die("Alsace-Moselle and Mayotte are not in DVF: no deterministic estimate, run the audit only")


# ---------------------------------------------------------------- estimation
def months_between(d1, d2):
    return (d2.year - d1.year) * 12 + (d2.month - d1.month)


def pct(xs, q):
    xs = sorted(xs)
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def annual_trend(sales):
    """Local yearly €/m² change between the medians of the first and last full-enough years (clamped)."""
    by_year = {}
    for s in sales:
        by_year.setdefault(int(s["date"][:4]), []).append(s["price"] / s["surface"])
    years = sorted(y for y, v in by_year.items() if len(v) >= PARAMS["trend"]["min_sales_per_year"])
    if len(years) < 2:
        return 0.0, "pas assez de ventes par an : tendance fixée à 0"
    y0, y1 = years[0], years[-1]
    m0, m1 = statistics.median(by_year[y0]), statistics.median(by_year[y1])
    r = (m1 / m0) ** (1 / (y1 - y0)) - 1
    cap = PARAMS["trend"]["clamp_per_year"]
    r = max(-cap, min(cap, r))
    return r, f"médiane €/m² {y0} : {m0:.0f}, {y1} : {m1:.0f} → {r*100:+.1f} %/an (borné à ±{cap*100:.0f} %)"


def land_gap(a, b):
    """log ratio of land areas, smoothed so that 0 m² stays comparable."""
    s = PARAMS["adjust"]["land_smoothing_m2"]
    return abs(math.log((a + s) / (b + s)))


def tier_of(s, subj, ctx, anchor):
    """Recency is measured from the newest DVF sale (publication lag), not from today."""
    t = PARAMS["tiers"]
    s["km"] = km(subj.get("lat"), subj.get("lon"), s["lat"], s["lon"])
    s["age"] = months_between(date.fromisoformat(s["date"]), anchor)
    checks = [(s["age"], t["months"]), (abs(s["surface"] / subj["surface"] - 1), t["surface_ratio"])]
    if s["km"] is not None:
        checks.append((s["km"], t["km"][ctx]))
    if subj.get("land") is not None:
        checks.append((land_gap(s["land"], subj["land"]), [math.log(1 + x) for x in t["land_ratio"]]))
    tier = 1
    for value, bounds in checks:
        level = next((i + 1 for i, b in enumerate(bounds) if value <= b), None)
        if level is None:
            return None
        tier = max(tier, level)
    return tier


def estimate(subj):
    validate(subj)
    today = date.fromisoformat(subj.get("today") or date.today().isoformat())
    warnings = []
    if not subj.get("insee"):
        if not subj.get("address"):
            die("subject needs insee or address")
        g = geocode(subj["address"])
        subj["insee"] = g["insee"]
        validate(subj)  # Alsace-Moselle check now that the INSEE code is known
        if g["type"] in ("housenumber", "street") and g["score"] >= PARAMS["geocode_min_score"]:
            if subj.get("lat") is None:
                subj["lat"], subj["lon"] = g["lat"], g["lon"]
            if g["type"] == "street":
                warnings.append(f"localisé à la rue : « {g['label']} »")
        else:
            warnings.append(f"adresse trop imprécise ({g['type']}, score {g['score']}, « {g['label']} ») : comparables à l'échelle de la commune")
    ctx = subj["context"]
    radius = PARAMS["tiers"]["km"][ctx][-1]
    communes = subj.get("communes") or nearby_communes(subj["insee"], subj.get("lat"), subj.get("lon"), radius, warnings)
    years = subj.get("years") or list(range(today.year - PARAMS["years_back"], today.year + 1))
    sales = []
    for insee in communes:
        for y in years:
            sales += house_sales(dvf_rows(insee, y))
    exclude = set(subj.get("exclude") or [])
    sales = [s for s in sales if s["id"] not in exclude]
    if not sales:
        die(f"no DVF house sale found for {communes} in {years}")
    anchor = max(date.fromisoformat(s["date"]) for s in sales)

    med_all = statistics.median(s["price"] / s["surface"] for s in sales)
    f = PARAMS["outlier_factor"]
    sales = [s for s in sales if med_all / f <= s["price"] / s["surface"] <= med_all * f]
    trend, trend_note = annual_trend(sales)

    comps = []
    located = subj.get("lat") is not None
    for s in sales:
        if located and s["lat"] is None:
            continue  # distance unknown: cannot be ranked against located comps
        tier = tier_of(s, subj, ctx, anchor)
        if tier:
            s["tier"] = tier
            comps.append(s)
    t = PARAMS["tiers"]

    def dissimilarity(s):  # each criterion scaled by its widest band, summed
        d = s["age"] / t["months"][-1] + abs(s["surface"] / subj["surface"] - 1) / t["surface_ratio"][-1]
        if s["km"] is not None:
            d += s["km"] / t["km"][ctx][-1]
        if subj.get("land") is not None:
            d += land_gap(s["land"], subj["land"]) / math.log(1 + t["land_ratio"][-1])
        if subj.get("rooms") and s["rooms"]:
            d += abs(s["rooms"] - subj["rooms"]) / PARAMS["rooms_scale"]
        return d

    comps.sort(key=lambda s: (s["tier"], dissimilarity(s), s["id"]))  # tier first, then similarity
    if sum(1 for c in comps if c["tier"] <= 2) >= PARAMS["min_comps"]:
        comps = [c for c in comps if c["tier"] <= 2]
    comps = comps[:PARAMS["max_comps"]]
    if not comps:
        die(f"{len(sales)} house sales nearby but none comparable (surface/land/recency bands too far)")

    land_m2 = subj.get("land_value_m2") or PARAMS["land_value_ratio"][ctx] * med_all
    a = PARAMS["adjust"]
    for c in comps:
        ppm2 = c["price"] / c["surface"]
        adj = {  # trend applied up to the newest DVF sale only: no extrapolation beyond the data
            "date": c["price"] * ((1 + trend) ** (c["age"] / 12) - 1),
            "surface": (subj["surface"] - c["surface"]) * ppm2 * a["surface_marginal_factor"],
            "terrain": 0.0,
        }
        if subj.get("land") is not None:
            dl = max(-a["land_cap_m2"], min(a["land_cap_m2"], subj["land"] - c["land"]))
            adj["terrain"] = dl * land_m2
        flags = []
        for k, v in adj.items():
            cap = a["single_cap"] * c["price"]
            if abs(v) > cap:
                adj[k] = math.copysign(cap, v)
                flags.append(f"{k} plafonné")
        c["gross"] = sum(abs(v) for v in adj.values()) / c["price"]
        c["adj"], c["adjusted"] = adj, c["price"] + sum(adj.values())
        c["weight"] = PARAMS["tier_weight"][c["tier"] - 1] * (0.5 if c["gross"] > a["gross_cap"] else 1)
        if c["gross"] > a["gross_cap"]:
            flags.append("comparable faible (ajustement brut > %d %%), poids divisé par 2" % (a["gross_cap"] * 100))
        c["flags"] = flags

    excluded = []
    if len(comps) >= PARAMS["min_comps"]:  # Tukey fences on adjusted values
        q1, q3 = pct([c["adjusted"] for c in comps], 0.25), pct([c["adjusted"] for c in comps], 0.75)
        lo_f, hi_f = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
        excluded = [c for c in comps if not lo_f <= c["adjusted"] <= hi_f]
        comps = [c for c in comps if lo_f <= c["adjusted"] <= hi_f]
    adjusted = [c["adjusted"] for c in comps]
    wsum = sum(c["weight"] for c in comps)
    m_weighted = sum(c["adjusted"] * c["weight"] for c in comps) / wsum
    m_median = statistics.median(adjusted)
    # third method: comps' own €/m² (time-adjusted only) × subject surface
    m_ppm2 = statistics.median((c["price"] + c["adj"]["date"]) / c["surface"] for c in comps) * subj["surface"]
    base = (m_weighted + m_median + m_ppm2) / 3
    lo, hi = (pct(adjusted, 0.25), pct(adjusted, 0.75)) if len(comps) >= 4 else (min(adjusted), max(adjusted))
    lo, hi = min(lo, base), max(hi, base)

    # subject-only adjustments (DVF cannot see them): % on the base, then works in €
    s_adj, unknown = [], []
    cond = PARAMS["condition"][subj["condition"]]
    works = subj.get("works_budget")
    if works is None:
        works = cond.get("works_eur_m2", 0) * subj["surface"]
    if cond.get("pct"):
        s_adj.append(("état : " + subj["condition"], cond["pct"]))
    dpe_pct = PARAMS["dpe_pct"][subj["dpe"]]
    if dpe_pct < 0 and cond.get("works_include_energy"):
        s_adj.append((f"DPE {subj['dpe']} (neutralisé : rénovation lourde budgétée)", 0.0))
    else:
        s_adj.append((f"DPE {subj['dpe']}", dpe_pct))
    for key, val in (subj.get("features") or {}).items():
        p = feature_pct(key, val)
        if p is None:
            unknown.append(key)
        elif p:
            s_adj.append((key if isinstance(val, bool) or norm(val) in YES else f"{key} : {val}", p))
    for label, p in subj.get("other_pct") or []:
        s_adj.append((f"autre : {label}", p))
    total_pct = sum(p for _, p in s_adj)
    capped = max(-a["subject_pct_cap"], min(a["subject_pct_cap"], total_pct))
    # comps already reflect average condition: the market never discounts more than a share of
    # the value for works, whatever they cost (the full cost still goes into the budget)
    works_deducted = min(works, a["works_cap_ratio"] * base * (1 + capped))

    def final(v):
        return v * (1 + capped) - works_deducted

    value, v_lo, v_hi = final(base), final(lo), final(hi)

    n, avg_gross = len(comps), statistics.mean(c["gross"] for c in comps)
    t1, t12 = sum(1 for c in comps if c["tier"] == 1), sum(1 for c in comps if c["tier"] <= 2)
    if n >= 6 and t1 >= 4 and avg_gross < 0.10 and located and subj.get("land") is not None:
        conf = "haute"
    elif n >= 4 and t12 * 2 >= n and avg_gross < 0.15:
        conf = "moyenne"
    else:
        conf = "faible"
    if not located:
        warnings.append("pas de coordonnées : comparables à l'échelle de la commune, confiance plafonnée à « moyenne »")
    if subj.get("land") is None:
        warnings.append("terrain non fourni : non comparé ni ajusté, confiance plafonnée à « moyenne »")
    warnings += WARNINGS

    out = {
        "subject": {k: subj.get(k) for k in ("address", "insee", "lat", "lon", "surface", "land", "rooms", "dpe", "condition", "context", "asking_price")},
        "data": {"today": today.isoformat(), "dvf_latest_sale": anchor.isoformat(), "communes": communes, "years": years,
                 "house_sales": len(sales), "median_eur_m2": round(med_all), "trend": trend_note,
                 "land_value_m2": round(land_m2, 1), "excluded_by_request": sorted(exclude)},
        "warnings": warnings,
        "comps": [{"id": c["id"], "date": c["date"], "commune": c["commune"], "address": c["address"],
                   "km": None if c["km"] is None else round(c["km"], 2), "surface": round(c["surface"]), "land": round(c["land"]),
                   "rooms": c["rooms"], "price": round(c["price"]), "eur_m2": round(c["price"] / c["surface"]),
                   "adj": {k: round(v) for k, v in c["adj"].items()}, "gross_pct": round(c["gross"] * 100, 1),
                   "adjusted": round(c["adjusted"]), "tier": c["tier"], "flags": c["flags"]} for c in comps],
        "excluded_outliers": [{"id": c["id"], "date": c["date"], "address": c["address"], "price": round(c["price"]),
                               "surface": round(c["surface"]), "adjusted": round(c["adjusted"])} for c in excluded],
        "methods": {"weighted_mean": round(m_weighted), "median": round(m_median), "median_eur_m2_x_surface": round(m_ppm2), "base": round(base)},
        "subject_adjustments": [{"label": l, "pct": round(p * 100, 1)} for l, p in s_adj],
        "unknown_features": unknown,
        "subject_pct_total": round(capped * 100, 1),
        "subject_pct_uncapped": round(total_pct * 100, 1),
        "works_eur": round(works),
        "works_deducted_eur": round(works_deducted),
        "value": {"low": round(v_lo, -3), "mid": round(value, -3), "high": round(v_hi, -3), "confidence": conf},
    }
    if subj.get("asking_price"):
        asking = subj["asking_price"]
        fee = agency_fee(subj, asking)
        net = asking - fee["amount"] if fee["included"] else asking
        out["price_check"] = price_check(asking, net, fee, value, v_lo, v_hi)
        out["acquisition_costs"] = notary_fees(net, subj.get("dmto_rate"))
        out["budget_at_asking"] = round(net + fee["amount"] + out["acquisition_costs"]["total"] + works)
        # price paid + works above what the house is worth once brought to average condition
        renovated = base * (1 + capped)
        out["renovation_check"] = {"net_price_plus_works": round(net + works), "value_average_condition": round(renovated),
                                   "over": works >= PARAMS["renovation_check_min_works"] * renovated and net + works > renovated}
        out["score"] = score(subj, out, works, value)
    return out


def agency_fee(subj, asking):
    """DVF prices exclude agency fees paid by the buyer; listings usually include them (FAI)."""
    if subj.get("asking_includes_agency_fee") is False:
        fee = subj.get("agency_fee") or 0
        return {"amount": fee, "included": False,
                "source": f"prix net vendeur, honoraires acquéreur en sus {eur(fee)}" if fee else "prix net vendeur"}
    if subj.get("agency_fee") is not None:
        return {"amount": subj["agency_fee"], "included": True, "source": "montant fourni"}
    p = PARAMS["agency_fee_default"]
    return {"amount": round(asking * p / (1 + p)), "included": True, "source": f"hypothèse {p*100:.0f} % du net vendeur (non fourni)"}


def price_check(asking, net, fee, value, lo, hi):
    gap = net / value - 1
    label = next(b["label"] for b in PARAMS["price_bands"] if gap > b["above"])
    ceiling_net = min(net, value)  # never pay above the estimated value
    opening_net = min(ceiling_net, max(lo, value * (1 - PARAMS["negotiation"]["opening_below_value"])))
    def down(x):  # round down to 1 000 €: never above the asking price
        return math.floor(x / 1000) * 1000
    return {"asking": asking, "agency_fee": fee, "net_seller": round(net), "gap_pct": round(gap * 100, 1), "verdict": label,
            "in_range": lo <= net <= hi,
            "offer_net_seller": [down(opening_net), down(ceiling_net)],
            "discount_to_reach_value_pct": round(max(0, 1 - value / net) * 100, 1),
            "beyond_usual_margin": 1 - value / net > PARAMS["negotiation"]["usual_margin"]}


def notary_fees(price, dmto_rate=None):
    n = PARAMS["notary"]
    rate = dmto_rate if dmto_rate is not None else n["dmto_default"]
    dmto = price * rate
    emol, prev = 0.0, 0
    for upto, r in n["emoluments_brackets"]:
        top = price if upto is None else min(price, upto)
        if top > prev:
            emol += (top - prev) * r
        if upto is None or price <= upto:
            break
        prev = upto
    emol *= 1 + n["vat"]
    csi = max(n["csi_min"], price * n["csi_rate"])
    total = dmto + emol + csi + n["debours_flat"]
    return {"base": round(price), "dmto_rate_pct": round(rate * 100, 3), "dmto": round(dmto), "emoluments_ttc": round(emol),
            "csi": round(csi), "debours": n["debours_flat"], "total": round(total), "total_pct": round(total / price * 100, 2),
            "dmto_default_used": dmto_rate is None}


def score(subj, out, works, value):
    """Five dimensions. prix = is the price fair given everything (DPE and works included);
    travaux / energie = effort, cash and regulatory exposure the buyer carries on top: an
    overlap with prix by design, stated in the report."""
    sc = PARAMS["score"]
    gap = out["price_check"]["gap_pct"] / 100
    pts = {"prix": next(p for above, p in sc["price"] if gap > above),
           "fiabilite": sc["confidence"][out["value"]["confidence"]]}
    ratio = works / max(value, 1)
    pts["travaux"] = next(p for upto, p in sc["works_ratio"] if ratio <= upto)
    pts["energie"] = sc["dpe"][subj["dpe"]]
    r = sc["risks"]["max"]
    for risk in subj.get("risks") or []:
        r -= sc["risks"]["penalty"][risk["level"]]
    pts["risques"] = max(0, r)
    total = sum(pts.values())
    grade = next(g for g in sc["grades"] if total >= g["min"])
    return {"points": pts, "max": sc["max"], "total": total, "grade": grade["grade"], "verdict": grade["verdict"]}


# ---------------------------------------------------------------- report
def eur(v):
    return f"{v:,.0f} €".replace(",", " ")


def signed(v):
    return f"{v:+,}".replace(",", " ")


def markdown(o):
    L = []
    s, d, v = o["subject"], o["data"], o["value"]
    L.append(f"## Estimation — {s.get('address') or s['insee']}")
    if v["confidence"] == "faible":
        L.append(f"**Fourchette : {eur(v['low'])} – {eur(v['high'])}** (confiance faible : milieu indicatif {eur(v['mid'])}, ne pas le citer seul)")
    else:
        L.append(f"**Valeur estimée : {eur(v['mid'])}** (fourchette {eur(v['low'])} – {eur(v['high'])}, confiance {v['confidence']})")
    for w in o["warnings"]:
        L.append(f"⚠ {w}")
    if "price_check" in o:
        p = o["price_check"]
        L.append(f"Prix affiché {eur(p['asking'])}, soit {eur(p['net_seller'])} net vendeur (honoraires : {p['agency_fee']['source']}) → écart {p['gap_pct']:+.1f} % : **{p['verdict']}**")
        L.append(f"Offre net vendeur : ouverture {eur(p['offer_net_seller'][0])}, plafond {eur(p['offer_net_seller'][1])}"
                 + (f" (−{p['discount_to_reach_value_pct']} % : au-delà de la marge de négociation usuelle)" if p["beyond_usual_margin"] else ""))
    L.append(f"\nDonnées DVF : {d['house_sales']} ventes de maisons, communes {', '.join(d['communes'])}, dernière vente publiée {d['dvf_latest_sale']}, "
             f"médiane {d['median_eur_m2']} €/m² ; tendance {d['trend']} ; terrain valorisé {d['land_value_m2']} €/m² ; calcul au {d['today']}.")
    if d["excluded_by_request"]:
        L.append(f"Exclus à la demande : {', '.join(d['excluded_by_request'])}")
    L.append("\n| id | date | commune | adresse | km | m² | pièces | terrain | prix | €/m² | adj. date | adj. surface | adj. terrain | ajusté | tier | note |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for c in o["comps"]:
        L.append(f"| {c['id']} | {c['date']} | {c['commune']} | {c['address']} | {c['km'] if c['km'] is not None else '—'} | {c['surface']} | {c['rooms']} | {c['land']} | "
                 f"{eur(c['price'])} | {c['eur_m2']} | {signed(c['adj']['date'])} | {signed(c['adj']['surface'])} | {signed(c['adj']['terrain'])} | {eur(c['adjusted'])} | {c['tier']} | {'; '.join(c['flags'])} |")
    for x in o["excluded_outliers"]:
        L.append(f"Écarté (valeur ajustée hors norme) : {x['id']} {x['date']} {x['address']} {x['surface']} m² {eur(x['price'])} → {eur(x['adjusted'])}")
    m = o["methods"]
    L.append(f"\nMéthodes : moyenne pondérée {eur(m['weighted_mean'])} · médiane ajustée {eur(m['median'])} · médiane €/m² × surface {eur(m['median_eur_m2_x_surface'])} → base {eur(m['base'])}")
    L.append("Ajustements propres au bien : " + ", ".join(f"{a['label']} {a['pct']:+.1f} %" for a in o["subject_adjustments"])
             + f" → total {o['subject_pct_total']} %" + (f" (plafonné, brut {o['subject_pct_uncapped']} %)" if o["subject_pct_total"] != o["subject_pct_uncapped"] else "") + f" ; travaux déduits {eur(o['works_deducted_eur'])}"
             + (f" (coût estimé {eur(o['works_eur'])}, déduction plafonnée à {PARAMS['adjust']['works_cap_ratio']*100:.0f} % de la valeur : le coût total reste à budgéter)" if o['works_deducted_eur'] < o['works_eur'] else ""))
    if o["unknown_features"]:
        L.append(f"Inconnus (non valorisés) : {', '.join(o['unknown_features'])}")
    if "acquisition_costs" in o:
        n = o["acquisition_costs"]
        L.append(f"Budget total au prix affiché (prix + frais + travaux) : {eur(o['budget_at_asking'])}")
        rc = o["renovation_check"]
        if rc["over"]:
            L.append(f"⚠ Prix net + travaux ({eur(rc['net_price_plus_works'])}) > valeur d'une maison équivalente en état moyen ({eur(rc['value_average_condition'])}) : l'achat-rénovation coûte plus qu'il ne rapporte, sauf travaux faits soi-même.")
        L.append(f"Frais d'acquisition (sur {eur(n['base'])} net vendeur) : {eur(n['total'])} ({n['total_pct']} %) dont DMTO {n['dmto_rate_pct']} % = {eur(n['dmto'])}, émoluments TTC {eur(n['emoluments_ttc'])}, débours forfaitaires {eur(n['debours'])}"
                 + (" — taux DMTO par défaut (département à 5 %), à confirmer pour le département." if n["dmto_default_used"] else "."))
    if "score" in o:
        sc = o["score"]
        L.append(f"Score : **{sc['total']}/100 — {sc['grade']} ({sc['verdict']})** · " + " · ".join(f"{k} {p}/{sc['max'][k]}" for k, p in sc["points"].items()))
    return "\n".join(L)


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return
    cmd, args = argv[1], argv[2:]
    try:
        run(cmd, args, argv)
    except NET_ERRORS as e:
        die(f"network error ({type(e).__name__}): {e}; retry, the public APIs drop connections at times")


def run(cmd, args, argv):
    if cmd == "geocode" and args:
        print(json.dumps(geocode(" ".join(args)), ensure_ascii=False, indent=1))
    elif cmd == "risks" and len(args) == 2:
        try:
            lat, lon = float(args[0]), float(args[1])
        except ValueError:
            die("usage: risks <lat> <lon> (decimal degrees)")
        print(json.dumps(risks(lat, lon), ensure_ascii=False, indent=1))
    elif cmd == "estimate" and args:
        try:
            subj = json.load(open(args[0], encoding="utf-8"))
        except (OSError, ValueError) as e:
            die(f"cannot read {args[0]}: {e}")
        o = estimate(subj)
        print(json.dumps(o, ensure_ascii=False, indent=1) if "--json" in args else markdown(o))
    else:
        die(f"usage: see --help (got {' '.join(argv[1:])!r})")


if __name__ == "__main__":
    main(sys.argv)
