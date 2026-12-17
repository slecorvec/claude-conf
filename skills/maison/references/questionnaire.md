# Questionnaire — house criteria

Ask in one message, grouped as below, only what the listing does not already answer.
Yes/no features take `true` / `false` / `"inconnu"`. Column « Effet » = where the answer
goes: `script` (a `subject.json` field, moves the
number), `audit` (checklist, may become a `risks` entry), `contexte` (wording only).

## Essentials (no estimate without them)

| Question | subject.json | Effet | Default if unknown |
|---|---|---|---|
| Address (or street / neighbourhood) | `address` | script: comp distance | commune only: pass `insee` without lat/lon, confidence capped at « moyenne » |
| Living area (m², habitable, not « utile ») | `surface` | script | none: ask |
| Land area (m²) | `land` | script | none: ask |
| DPE class (+ kWh/m²/an, date) | `dpe` | script + audit | none: ask; missing DPE in a listing is illegal |
| Overall condition | `condition` | script | `habitable` |
| Asking price, agency fees included? amount? | `asking_price`, `agency_fee`, `asking_includes_agency_fee` | script: verdict on the net-seller price, fees | estimate only; fee unknown → 5 % assumed |
| Number of main rooms | `rooms` | script: comp ranking | not used |

Condition scale (`condition`):
`neuf` (< 10 years or full renovation < 5 years) · `refait` (recent quality renovation, no
works) · `habitable` (livable, maintained, average for the area) · `rafraichir`
(paint, floors, cosmetic) · `renover` (kitchen/bathrooms, electrics, windows) ·
`renover_lourd` (structure, roof, full energy upgrade, redistribution).

## Price-moving features

| Question | subject.json | Notes |
|---|---|---|
| Urban / peri-urban / rural setting | `context` | sets comp search radius and land value |
| Garage (closed) | `features.garage` | carport ≠ garage |
| Basement (full, usable) | `features.sous_sol` | crawl space ≠ basement |
| Swimming pool (in-ground) | `features.piscine` | above-ground = no; ask age + equipment |
| Single-storey living (bedroom + bathroom on ground floor) | `features.plain_pied` | |
| Semi-detached: none / one side / two sides | `features.mitoyennete` | `aucune` / `un_cote` / `deux_cotes` |
| Clear view (sea, valley, open landscape) | `features.vue` | |
| Nuisance: none / moderate / strong (main road, railway, airfield, farm, factory) | `features.nuisance` | `aucune` / `moderee` / `forte`; check on site, at rush hour |
| Known works, quotes | `works_budget` | a quote beats the €/m² default |
| First-time buyer of a main home? Département transfer-tax rate, if not at 5 % | `dmto_rate` | TOTAL rate as a fraction: 0.058066 (4.5 %), 0.050901 (3.8 %); see params `_sources.notary.dmto` |

## Audit questions

| Question | Effet |
|---|---|
| Year built (or period) | audit: asbestos (< July 1997), lead (< 1949), typical defects by period |
| Construction type (stone, block, timber frame, brick) and roof (material, age, last overhaul) | audit |
| Heating (type, age), hot water, windows (single/double), insulation (roof space, walls, floor) | audit + DPE consistency |
| Sewage: mains or septic system; date and result of the last SPANC check | audit |
| Electrics: age, compliance report | audit |
| Visible cracks, damp, past water damage, CatNat insurance claims | audit |
| Time on market, price drops, reason for sale | audit + negotiation |
| Annual taxe foncière | audit: running costs |
| Subdivision (lotissement) with rules, easements, shared driveway | audit |
| Purpose: main home, rental, renovation project | audit: rental bans by DPE class matter only for rental |
| Diagnostics already provided | audit §3 |
