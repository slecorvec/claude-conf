# Due diligence — French house checklist

Rules marked « à vérifier » come from secondary sources or memory: check them on
service-public.gouv.fr / legifrance.gouv.fr before quoting them as certain.

## Risk levels (feed `subject.json` → `risks`)

| Level | Meaning | Examples |
|---|---|---|
| `critique` | Can make the house unsellable, unsafe, or cost more than ~15 % of the price | structural cracks with clay-shrinkage hazard, flood zone at the address with past CatNat events, unregulated extension, merule, roof to replace entirely and not priced, septic system non-compliant with health risk |
| `eleve` | Real cost or constraint, negotiable | DPE F/G for a rental project, single-glazed windows throughout, electrics > 30 years old with anomalies, asbestos in poor condition, PLU blocking the planned extension, strong noise |
| `moyen` | To check, likely bounded | clay hazard « moyen », radon potential high (Géorisques « Risque Existant - important »), roof 25-30 years old, septic system non-compliant without health risk, shared driveway without written easement |
| `faible` | Note it | seismic hazard « faible », termite zone with clean report, minor cosmetic defects |

One finding = one entry. Don't count the same issue twice (e.g. DPE G already penalised by
the valuation: add a risk only for a consequence beyond value, like a rental ban).

## 1. Listing red flags

| Wording / sign | What it often means |
|---|---|
| « à rafraîchir », « travaux à prévoir », « potentiel », « idéal investisseur » | works heavier than stated: ask for the list, plan `renover` until proven otherwise |
| « au calme », « sans vis-à-vis », « nature » | isolated: check services, travel time, mobile/fibre coverage |
| « proche axes », « accès rapide » | road nearby: check noise |
| surface « environ », or garage / veranda / converted attic counted | living area overstated: compare with the DPE area; a non-permitted conversion counts as nothing |
| no DPE class shown, « DPE vierge », DPE before July 2021 | illegal or invalid DPE (pre-2021 DPEs expired by end of 2024, à vérifier) |
| few photos, no photo of a room / façade / roof, wide-angle only | hidden defect in what is not shown |
| price drops, online for months, relisted | overpriced or a defect found by previous buyers: ask why the last sale fell through |
| « vendu en l'état », « sans garantie » | the seller expects to invoke the hidden-defects exclusion clause: inspect harder |
| price well below the comps | find the reason before getting excited (risk zone, structure, easement, nuisance) |

## 2. Construction period: typical issues

| Period | Watch |
|---|---|
| < 1949 | lead paint (CREP), damp and rising damp, old wiring, no insulation, timber frame/beams (insects, merule in humid areas) |
| 1949-1974 | no insulation, asbestos possible, single glazing, fuel-oil boiler, old septic system |
| 1975-1997 | early insulation (thin), asbestos (fibre-cement roofs, floor tiles, pipes) until July 1997 |
| 1998-2012 | generally sound; check roof-space insulation, first-generation heat pumps, electric convector heaters (poor DPE) |
| > 2012 (RT2012 / RE2020) | if completed less than 10 years ago, the builder's ten-year insurance (« garantie décennale ») still runs: ask for the certificate and the completion report |

## 3. Mandatory diagnostics for a house sale (DDT)

Validity durations: à vérifier on service-public.gouv.fr.

| Diagnostic | When | Validity | What to read |
|---|---|---|---|
| DPE | always | 10 years (pre-July-2021 DPEs no longer valid) | class, kWh, recommended works and their cost; consistency with heating and windows |
| Energy audit | sale of a single-owner house classed F/G (since 2023), E (since 2025), D (from 2034) — calendar à vérifier | 5 years | works scenario and cost to reach class B/C: the real works budget |
| Asbestos | building permit before 1 July 1997 | unlimited if none found | materials in list B in poor condition |
| Lead (CREP) | built before 1949 | 1 year if lead found, unlimited if not | degraded surfaces with lead |
| Electricity | installation > 15 years | 3 years | anomalies by section; « mise à la terre », differential breaker |
| Gas | installation > 15 years | 3 years | DGI (immediate danger) |
| Termites | prefectoral termite zone | 6 months | active infestation |
| Merule | municipal merule zone | information | presence |
| ERP (État des risques) | always | 6 months | must match Géorisques; past CatNat claims declared by the seller |
| Septic system (ANC) | not connected to mains | 3 years (SPANC check) | non-compliance found in the report → buyer must do the works within 1 year of the sale (à vérifier: which non-compliance classes the rule covers), at the buyer's cost unless negotiated |
| Noise (PEB) | in an airport noise-exposure plan zone | information | zone A-D |

## 4. Risks and environment

- **Géorisques**: report each risk with `statut_adresse` (« Risque non Connu » = not mapped at
  the address, not absent). For a house the heaviest are
  **clay shrink-swell** (cracks: walk around the walls, look at door frames and tiles),
  **flooding** (PPRI zone, past CatNat events, groundwater rise for basements), radon
  (zone 3: ventilation), technological sites and polluted soils nearby.
- **CatNat history** of the commune (`risks` output, `catnat`): repeated drought events on clay
  soil = foundation risk; repeated floods = check the address against the PPRI.
- **PLU**: zone (U / AU / A / N), height and footprint limits, if the buyer plans an
  extension, pool or outbuilding; easements (public utility, right of way).
- **Regulated subdivision**: lotissement rules and homeowners' association fees.
- **Neighbourhood**: what's planned (Géoportail, town hall: ZAC, bypass, wind farm, intensive
  farming); visit at rush hour and at night.

## 5. Running costs and works

- Taxe foncière (and taxe d'habitation for a second home): annual amount from the seller's notice.
- Energy: conventional cost from the DPE (indicative range), heating type (fuel oil: no new
  oil boiler may be installed since 2022, à vérifier).
- Septic system: SPANC fee; replacing a non-compliant system costs > 8 000 €.
- Roof, façade, windows, electrics, heating: age vs typical lifespan, quote each before the
  offer if the budget is tight; the per-m² default in `params.json` is only a placeholder.
- Rental project only: DPE G no longer rentable since 2025, F from 2028, E from 2034
  (mainland France, à vérifier).

## 6. Questions to ask

Seller / agency:

- Why are you selling, and since when is it for sale? Offers or a fallen-through sale?
- Works done (dates, invoices, builder's insurance), works you know are needed?
- Any damp, flooding, cracks, insurance claims (CatNat), neighbour disputes?
- Taxe foncière amount; energy bills for the last 12 months?
- Last SPANC check, roof overhaul, boiler service?
- Are all built areas declared (permits for extension, veranda, attic conversion, pool)?

Notary (before the compromis):

- Planning certificate (« certificat d'urbanisme »), easements, right of way, pre-emption?
- Conformity of extensions (« déclaration attestant l'achèvement et la conformité des
  travaux »)?
- Suspensive conditions to add: loan, building permit, compliant SPANC report, quote below X.

## 7. Negotiation arguments (facts only)

Comps below the asking price (with the table), priced works (quotes, audit scenario),
DPE class and the measured valeur-verte discount, time on market and price drops, risks
with a cost (septic, roof, cracks), diagnostics revealing anomalies. Never invented
competing offers or exaggerated defects.
