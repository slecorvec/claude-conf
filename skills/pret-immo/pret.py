#!/usr/bin/env python3
"""French mortgage calculator (stdlib only).

Every regulatory value comes from rules.json, next to this file: each entry carries its
value, its official reference, the URL read, a verbatim quote and the date it was checked.
The script never hard-codes a French rule; `rules` lists them with their freshness.

Subcommands:
  mensualite   monthly payment, total cost, optional amortization table, TAEG
  endettement  taux d'effort against the HCSF cap, reste à vivre
  capacite     maximum capital for a given income, rate and duration
  notaire      frais d'acquisition ("frais de notaire") estimate, ancien or neuf
  rules        list the rules with source, check date and staleness warnings
"""
import argparse
import csv
import datetime as dt
import json
import math
import pathlib
import sys

RULES_PATH = pathlib.Path(__file__).with_name("rules.json")
STATUS = {
    "verified": "lu sur une page officielle, citation à l'appui",
    "secondary": "lu sur une source non officielle, à confirmer sur le texte officiel",
    "derived": "calculée à partir d'une citation officielle, valeur non citée telle quelle",
    "unverified": "extrait de recherche seulement, texte non lu",
    "memory": "aucune source lue, valeur de mémoire",
}
BUCKETS = {"moins_10_ans": "< 10 ans", "10_20_ans": "10 à < 20 ans", "20_ans_et_plus": "≥ 20 ans"}


def load_rules():
    with RULES_PATH.open(encoding="utf-8") as f:
        return json.load(f)


_warned = set()


def rule(rules, key):
    """Value of a rule; warn once (stdout, so a pasted result keeps it) if not verified, expired or stale."""
    r = rules["rules"][key]
    if key in _warned:
        return r["value"]
    _warned.add(key)
    today = dt.date.today()
    if r["status"] != "verified":
        print(f"⚠ Preuve : règle '{key}' = {r['status']} ({STATUS[r['status']]}).")
    if r.get("valid_until") and dt.date.fromisoformat(r["valid_until"]) < today:
        print(f"⚠ Preuve : règle '{key}' EXPIRÉE le {r['valid_until']} — ce qui en dépend n'est pas valable, mettre à jour rules.json.")
    max_age = r.get("max_age_days", rules.get("default_max_age_days", 365))
    if (today - dt.date.fromisoformat(r["verified_on"])).days > max_age:
        print(f"⚠ Preuve : règle '{key}' vérifiée le {r['verified_on']} (> {max_age} j) — à re-vérifier.")
    return r["value"]


def eur(x):
    return f"{x:,.2f} €".replace(",", " ").replace(".", ",")


def pct(x, nd=2):
    return f"{x * 100:.{nd}f} %".replace(".", ",")


def num(x):
    return f"{x:g}".replace(".", ",")


def expired(rules, key):
    u = rules["rules"][key].get("valid_until")
    return bool(u) and dt.date.fromisoformat(u) < dt.date.today()


# ---------------------------------------------------------------- loan maths

def payment(capital, annual_rate, months):
    """Constant monthly payment (French 'mensualité constante', proportional monthly rate)."""
    i = annual_rate / 12
    if i == 0:
        return capital / months
    return capital * i / (1 - (1 + i) ** -months)


def schedule(capital, annual_rate, months, ins_rate=0.0, ins_base="initial", deferral=0, deferral_kind="partiel"):
    """Amortization rows. ins_rate = annual insurance rate (TAEA-style % of capital).
    deferral: months of 'différé' at the start; partiel = interest paid, total = interest capitalized."""
    i = annual_rate / 12
    rows, crd = [], capital
    for m in range(1, deferral + 1):
        interest = crd * i
        ins = (capital if ins_base == "initial" else crd) * ins_rate / 12
        if deferral_kind == "total":
            crd += interest
            rows.append((m, 0.0, interest, 0.0, ins, ins, crd))
        else:
            rows.append((m, interest, interest, 0.0, ins, interest + ins, crd))
    pay = payment(crd, annual_rate, months - deferral)
    for m in range(deferral + 1, months + 1):
        interest = crd * i
        princ = pay - interest
        ins = (capital if ins_base == "initial" else crd) * ins_rate / 12
        crd = max(crd - princ, 0.0)
        rows.append((m, pay, interest, princ, ins, pay + ins, crd))
    return rows  # (month, payment excl. ins, interest, principal, insurance, total, remaining)


def taeg(capital, rows, fees):
    """Annual percentage rate (TAEG): actuarial rate equating capital - upfront fees to the flows.
    Monthly rate solved by bisection, annualized as (1+r)^12 - 1."""
    net = capital - fees
    flows = [r[5] for r in rows]

    def npv(r):
        return sum(f / (1 + r) ** (k + 1) for k, f in enumerate(flows)) - net

    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if npv(mid) > 0:
            lo = mid
        else:
            hi = mid
    return (1 + lo) ** 12 - 1


# ---------------------------------------------------------------- subcommands

def add_loan_args(p, with_capital=True):
    if with_capital:
        p.add_argument("--capital", type=float, required=True, help="montant emprunté (€)")
    p.add_argument("--taux", type=float, required=True, help="taux nominal annuel hors assurance (%%)")
    p.add_argument("--duree", type=float, required=True, help="durée (années)")
    p.add_argument("--assurance", type=float, default=0.0, help="taux annuel d'assurance (%% du capital, TAEA-like)")
    p.add_argument("--assurance-base", choices=["initial", "crd"], default="initial",
                   help="base de calcul de l'assurance selon le contrat : capital initial ou capital restant dû")
    p.add_argument("--differe", type=int, default=0, help="mois de différé (inclus dans la durée)")
    p.add_argument("--differe-type", choices=["partiel", "total"], default="partiel")


def check_duration(rules, years, deferral):
    max_y = rule(rules, "hcsf_duree_max_ans")
    max_def = rule(rules, "hcsf_differe_max_ans")
    if years - deferral / 12 > max_y or deferral / 12 > max_def:
        print(f"⚠ Durée hors norme HCSF : {max_y} ans d'amortissement max, différé ≤ {max_def} ans (neuf/travaux).")


def usury_line(rules, months, rows, capital, fees):
    t = taeg(capital, rows, fees)
    bucket = "moins_10_ans" if months < 120 else "10_20_ans" if months < 240 else "20_ans_et_plus"
    cap = rule(rules, "taux_usure")[bucket] / 100
    if expired(rules, "taux_usure"):
        verdict = "  ⚠ barème expiré : pas de verdict"
    else:
        verdict = "  ⚠ TAEG AU-DESSUS du taux d'usure" if t > cap else "  OK"
    return t, (f"Taux d'usure       {pct(cap)} ({BUCKETS[bucket]}, {rules['rules']['taux_usure']['period']})" + verdict)


def cmd_mensualite(a, rules):
    months = round(a.duree * 12)
    rows = schedule(a.capital, a.taux / 100, months, a.assurance / 100, a.assurance_base, a.differe, a.differe_type)
    interest = sum(r[2] for r in rows)
    ins = sum(r[4] for r in rows)
    amort = rows[a.differe]  # first amortizing month (insurance on CRD decreases after it)
    print(f"Capital            {eur(a.capital)} sur {num(a.duree)} ans ({months} mois) à {num(a.taux)} %")
    print(f"Mensualité         {eur(amort[1])} hors assurance, {eur(amort[5])} assurance comprise"
          + (" (1ʳᵉ échéance amortissable)" if a.differe or a.assurance_base == "crd" else ""))
    if a.assurance and a.assurance_base == "crd":
        print("                   (assurance sur CRD : dégressive ensuite)")
    if a.differe:
        print(f"Pendant le différé {eur(rows[0][5])}/mois ({a.differe} mois, {a.differe_type})")
    print(f"Coût des intérêts  {eur(interest)}")
    print(f"Coût assurance     {eur(ins)}")
    print(f"Coût total crédit  {eur(interest + ins + a.frais)}  (frais dossier/garantie : {eur(a.frais)})")
    t, line = usury_line(rules, months, rows, a.capital, a.frais)
    print(f"TAEG estimé        {pct(t)}  (assurance + frais inclus)")
    print(line)
    check_duration(rules, a.duree, a.differe)
    if a.tableau:
        step = 12 if a.tableau == "annuel" else 1
        print("\n{:>5} {:>12} {:>12} {:>12} {:>10} {:>14}".format(
            "année" if step == 12 else "mois", "intérêts", "capital", "assurance", "", "CRD fin"))
        for start in range(0, len(rows), step):
            chunk = rows[start:start + step]
            n = start // step + 1
            print("{:>5} {:>12.2f} {:>12.2f} {:>12.2f} {:>10} {:>14.2f}".format(
                n, sum(r[2] for r in chunk), sum(r[3] for r in chunk), sum(r[4] for r in chunk), "", chunk[-1][6]))
    if a.csv:
        with open(a.csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["mois", "echeance_hors_assurance", "interets", "capital", "assurance", "echeance_totale", "crd"])
            for r in rows:
                w.writerow([r[0]] + [f"{x:.2f}" for x in r[1:]])
        print(f"\nTableau mensuel écrit dans {a.csv}")


def cmd_endettement(a, rules):
    cap = rule(rules, "hcsf_taux_effort_max")
    charges = a.mensualites + a.autres_credits
    ratio = charges / a.revenus
    print(f"Revenus nets avant impôt  {eur(a.revenus)}/mois")
    print(f"Charges d'emprunt         {eur(charges)}/mois (assurance comprise)")
    print(f"Taux d'effort             {pct(ratio)}  — plafond HCSF {pct(cap, 0)}"
          + ("  OK" if ratio <= cap else "  ⚠ AU-DESSUS du plafond HCSF"))
    print(f"Reste à vivre             {eur(a.revenus - charges)}/mois"
          + (f" — {a.personnes} pers. → {eur((a.revenus - charges) / a.personnes)}/pers." if a.personnes else ""))


def cmd_capacite(a, rules):
    cap = rule(rules, "hcsf_taux_effort_max")
    months = round(a.duree * 12)
    budget = a.revenus * cap - a.autres_credits
    if budget <= 0:
        sys.exit(f"Aucune capacité : {pct(cap, 0)} des revenus ≤ crédits en cours.")

    def sched(c):
        return schedule(c, a.taux / 100, months, a.assurance / 100, a.assurance_base, a.differe, a.differe_type)

    def first_total(c):  # highest monthly charge over the loan
        return max(r[5] for r in sched(c))

    lo, hi = 0.0, budget * months
    for _ in range(100):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if first_total(mid) <= budget else (lo, mid)
    print(f"Mensualité max           {eur(budget)}  = {pct(cap, 0)} × {eur(a.revenus)} − {eur(a.autres_credits)}")
    print(f"Capital empruntable      {eur(lo)} sur {num(a.duree)} ans à {num(a.taux)} % (+ assurance {num(a.assurance)} %)"
          + (f", différé {a.differe} mois {a.differe_type}" if a.differe else ""))
    if a.apport:
        print(f"Avec l'apport            {eur(lo + a.apport)} de budget total (frais d'acquisition inclus)")
    t, line = usury_line(rules, months, sched(lo), lo, 0.0)
    print(f"TAEG estimé              {pct(t)}  (assurance incluse, hors frais)")
    print(line.replace("Taux d'usure       ", "Taux d'usure             "))
    check_duration(rules, a.duree, a.differe)


def notary_fees(rules, price, kind, dept_rate, debours):
    tranches = rule(rules, "emoluments_tranches")
    tva = rule(rules, "tva")
    emol, prev = 0.0, 0.0
    for t in tranches:
        upper = t["jusqu_a"] if t["jusqu_a"] is not None else float("inf")
        if price > prev:
            emol += (min(price, upper) - prev) * t["taux"] / 100
        prev = upper
    csi = max(price * rule(rules, "csi_taux") / 100, rule(rules, "csi_minimum"))
    if kind == "neuf":
        dmto = price * rule(rules, "dmto_neuf_taux") / 100
        dmto_detail = f"taux réduit {num(rule(rules, 'dmto_neuf_taux'))} %"
    else:
        dep = price * dept_rate / 100
        com = price * rule(rules, "dmto_taxe_communale") / 100
        assiette = dep * rule(rules, "dmto_frais_assiette") / 100
        dmto = dep + com + assiette
        dmto_detail = (f"départ. {num(dept_rate)} % + commune {num(rule(rules, 'dmto_taxe_communale'))} % "
                       f"+ assiette {num(rule(rules, 'dmto_frais_assiette'))} % de la part départ.")
    return {"dmto": dmto, "dmto_detail": dmto_detail, "emoluments": emol, "tva": emol * tva / 100,
            "csi": csi, "debours": debours}


def cmd_notaire(a, rules):
    dept_rate = None
    if a.primo and (a.type == "neuf" or a.taux_departemental is not None):
        print("--primo ignoré : sans effet en neuf ou avec --taux-departemental.")
    if a.type == "ancien":
        if a.taux_departemental is not None:
            dept_rate = a.taux_departemental
        elif a.primo:
            dept_rate = rule(rules, "dmto_taux_departemental_standard")
            print("Primo-accédant : hausse départementale 2025 non appliquée "
                  f"({rules['rules']['dmto_taux_departemental_standard']['note']})")
        else:
            dept_rate = rule(rules, "dmto_taux_departemental_max")
            print(f"Taux départemental = plafond {num(dept_rate)} % par défaut (hypothèse prudente). Taux réel "
                  f"du département : {rules['rules']['dmto_taux_departemental_max']['table_url']} "
                  f"→ --taux-departemental.")
    f = notary_fees(rules, a.prix, a.type, dept_rate, a.debours)
    total = f["dmto"] + f["emoluments"] + f["tva"] + f["csi"] + f["debours"]
    print(f"Prix                    {eur(a.prix)} ({a.type})")
    print(f"Droits de mutation      {eur(f['dmto'])}  ({f['dmto_detail']})")
    print(f"Émoluments notaire HT   {eur(f['emoluments'])}  (barème réglementé)")
    print(f"TVA sur émoluments      {eur(f['tva'])}")
    print(f"Contribution sécu. imm. {eur(f['csi'])}")
    print(f"Débours / formalités    {eur(f['debours'])}  (montant du devis via --debours)")
    print(f"TOTAL                   {eur(total)}  = {pct(total / a.prix)} du prix")
    print("Hors frais de garantie du prêt.")


def cmd_rules(a, rules):
    today = dt.date.today()
    print(f"rules.json — {RULES_PATH}\n")
    for key, r in rules["rules"].items():
        age = (today - dt.date.fromisoformat(r["verified_on"])).days
        max_age = r.get("max_age_days", rules.get("default_max_age_days", 365))
        flags = []
        if age > max_age:
            flags.append(f"PÉRIMÉ ({age} j > {max_age})")
        if r.get("valid_until") and dt.date.fromisoformat(r["valid_until"]) < today:
            flags.append(f"EXPIRÉ {r['valid_until']}")
        if r["status"] != "verified":
            flags.append(r["status"].upper())
        val = r["value"] if not isinstance(r["value"], (dict, list)) else f"<{type(r['value']).__name__} {len(r['value'])}>"
        print(f"{key}: {val}  [{', '.join(flags) or 'OK'}]")
        print(f"  ref: {r['reference']}\n  src: {r['source_url']}\n  vérifié: {r['verified_on']}")
        if a.verbose:
            print(f"  citation: « {r['quote']} »" if r["quote"] else "  citation: (aucune)")
            if r.get("note"):
                print(f"  note: {r['note']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("mensualite")
    add_loan_args(p)
    p.add_argument("--frais", type=float, default=0.0, help="frais de dossier + garantie (€), pour le TAEG")
    p.add_argument("--tableau", choices=["annuel", "mensuel"])
    p.add_argument("--csv", help="écrit le tableau mensuel dans ce fichier")

    p = sub.add_parser("endettement")
    p.add_argument("--revenus", type=float, required=True, help="revenus nets mensuels avant impôt du foyer (€)")
    p.add_argument("--mensualites", type=float, required=True, help="mensualité du prêt, assurance comprise (€)")
    p.add_argument("--autres-credits", type=float, default=0.0)
    p.add_argument("--personnes", type=int, default=0)

    p = sub.add_parser("capacite")
    p.add_argument("--revenus", type=float, required=True, help="revenus nets mensuels avant impôt du foyer (€)")
    p.add_argument("--autres-credits", type=float, default=0.0)
    p.add_argument("--apport", type=float, default=0.0)
    add_loan_args(p, with_capital=False)

    p = sub.add_parser("notaire")
    p.add_argument("--prix", type=float, required=True)
    p.add_argument("--type", choices=["ancien", "neuf"], required=True)
    p.add_argument("--taux-departemental", type=float, help="taux départemental DMTO réel (%%), défaut = plafond")
    p.add_argument("--primo", action="store_true", help="primo-accédant (exonération de la hausse 2025)")
    p.add_argument("--debours", type=float, default=0.0, help="débours et formalités du devis notarial (€)")

    p = sub.add_parser("rules")
    p.add_argument("-v", "--verbose", action="store_true")

    a = ap.parse_args()
    for name, v in vars(a).items():
        if isinstance(v, float) and not math.isfinite(v):
            ap.error(f"--{name.replace('_', '-')} doit être un nombre fini")
    for name in ("capital", "duree", "revenus", "prix"):
        if getattr(a, name, 1) <= 0:
            ap.error(f"--{name} doit être > 0")
    for name in ("taux", "assurance", "frais", "autres_credits", "mensualites", "apport", "debours",
                 "personnes", "taux_departemental"):
        if (getattr(a, name, 0) or 0) < 0:
            ap.error(f"--{name.replace('_', '-')} doit être ≥ 0")
    if hasattr(a, "differe") and not 0 <= a.differe < round(a.duree * 12):
        ap.error("--differe doit être compris entre 0 et la durée en mois (exclue)")
    if getattr(a, "frais", 0) >= getattr(a, "capital", math.inf):
        ap.error("--frais doit être inférieur à --capital")
    rules = load_rules()
    {"mensualite": cmd_mensualite, "endettement": cmd_endettement, "capacite": cmd_capacite,
     "notaire": cmd_notaire, "rules": cmd_rules}[a.cmd](a, rules)


if __name__ == "__main__":
    main()
