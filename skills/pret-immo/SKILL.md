---
name: pret-immo
description: "French home-loan (prêt immobilier) calculator: monthly payment, amortization table, TAEG vs taux d'usure, taux d'effort vs HCSF 35 %, borrowing capacity, frais de notaire (ancien/neuf). Every regulatory value lives in rules.json with its source, its proof level (verified quote down to memory) and a check date; the skill states the proof level of each figure and refreshes stale rules. Trigger on « prêt immobilier », « crédit immo », « mensualité », « capacité d'emprunt », « combien je peux emprunter », « taux d'endettement », « frais de notaire », « tableau d'amortissement », « simulation de prêt », or /pret-immo. PTZ not covered yet."
---

# Prêt immobilier — French mortgage calculator

The figures are computed by `pret.py`, not mentally. Every French rule comes from
`rules.json` and keeps its proof with it. No figure goes to the owner without its
proof level.

## 1. Frame

Extract from the message: price, ancien/neuf, apport, household net monthly income before
tax, current loans, rate, duration, insurance rate and the base the contract applies it to
(capital initial or capital restant dû: read it in the insurance offer, do not infer it from
the contract type), deferral (VEFA/travaux), fees. Ask once, only for
a missing input that changes the result. Otherwise state the assumption and go on.
Personal figures stay in the conversation. Never write them into the repo or the memory.

## 2. Compute

```sh
S=<skill>/pret.py   # <skill> = this skill's base directory (given when it loads)
python3 -I $S mensualite --capital 250000 --taux 3.4 --duree 25 --assurance 0.30 [--assurance-base crd] [--frais 2500] [--differe 24 --differe-type partiel|total] [--tableau annuel] [--csv <scratchpad>/t.csv]
python3 -I $S endettement --revenus 5200 --mensualites 1290 [--autres-credits 150] [--personnes 3]
python3 -I $S capacite --revenus 5200 --taux 3.4 --duree 25 --assurance 0.30 [--differe 24 --differe-type total] [--apport 40000]
python3 -I $S notaire --prix 320000 --type ancien [--taux-departemental 4.5] [--primo] [--debours 900]
python3 -I $S rules [-v]
```

Run `rules` first in every session that uses the skill: its flags (stdout) name each rule
that is expired (`valid_until`), stale (`max_age_days`: the taux d'usure changes every
quarter) or not `verified`. Every other subcommand prints a `⚠ Preuve :` line for each rule it
used in that state. An expired taux d'usure gives no usury verdict.

Typical chain for a purchase: `notaire` (fees) → apport − fees = capital needed →
`capacite` (is it reachable) → `mensualite` (cost, TAEG vs usure) → `endettement`.

Model choices in `pret.py`:

- proportional monthly rate (taux annuel / 12)
- the HCSF 35 % cap includes insurance
- the TAEG includes insurance and fees, but not the garantie unless it is passed in `--frais`
- `capacite` sizes the loan on its highest monthly charge, deferral included, and checks its
  TAEG (insurance included, no fees) against the taux d'usure
- `notaire` ancien defaults to the departmental ceiling (prudent). The real rate per
  département is in the DGFiP PDF linked from `rules.json`.

## 3. Deliver (in French)

1. The answer in one line: monthly payment, capacity, or fees.
2. The table of figures from `pret.py`, with the command run.
3. **Preuves**: one line per rule used: value, status, source URL, check date. A rule
   that is not `verified` (`secondary`, `derived`, `unverified`, `memory`) is named as
   such in the answer, never presented as established.
4. **Hors calcul**: what the script ignores and that may matter: PTZ, garantie (caution /
   hypothèque), frais de dossier and courtage when not given, bank-specific reste à vivre,
   negotiation.

Informational rules not used in a calculation (e.g. `lemoine_sans_questionnaire`) also live in
`rules.json`, with their proof; `rules -v` shows them. A fact outside `rules.json` is cited
only with a source read in the session, or labelled « de mémoire, à vérifier ».

## 4. Update

Triggers: `rules` reports a warning, a new quarter starts (taux d'usure), or the owner
mentions a change (new HCSF decision, a new loi de finances, a new notary tariff arrêté).

1. One `untrusted-reader` agent per rule to refresh. Ask for the exact value, the official text
   reference, the URL actually fetched and a verbatim quote. Its labels: `UNPROVEN` = not
   read, `PARAPHRASE` = not verbatim → never a `verified` status. Source order: legifrance,
   service-public.gouv.fr, impots.gouv.fr, banque-france.fr, economie.gouv.fr (often 403 →
   try service-public), then a reputable secondary source (→ `secondary`).
2. Have a second `untrusted-reader` fetch the same URL and return the quote verbatim, before
   editing. WebFetch answers through a summarizing model, so the quote must match in both
   reads (a subagent finding is a hypothesis; the main agent does not fetch web content).
3. Edit only that entry in `rules.json`: `value`, `status`, `reference`, `source_url`, `quote`,
   `verified_on`, `note`, `valid_until` when the text has an end date. Never raise a status
   without a quote from the page.
4. Check against hand-computed cases: 200 000 € at 3.5 % over 25 years = 1 001,25 € per
   month; émoluments HT for 300 000 € with the tranches of 2026-12-14 = 2 794,25 €
   (recompute by hand after a tariff change).

The rules still waiting for a proof are the ones `rules` flags as not `verified`.

## 5. Never

- Present a result as a bank offer or advice: it is a simulation. Only the bank's offer
  (FISE) is binding.
- Hard-code a French rule in `pret.py`: it goes into `rules.json` with its proof.
- Add a rule from memory without the `memory` status, or raise a status without a quote.
