# CGO Retention — Requirements and decision log

Status: discovery in progress. Implementation not authorized yet.
Last updated: 2026-12-28.
Requirements interview: rounds 1–2 completed; round 3 of approximately 8 thematic rounds in progress. 10 interview decisions fully confirmed, plus one partially confirmed. Estimated interview progress: 33%. Initial scope is confirmed below. The estimated number of rounds may change.

## Confirmed scope (user request)

- D01: Build the retention analysis in this repository, separate from the previous demand project.
- D02: Excel is the primary deliverable; postpone Streamlit and dashboards.
- D03: Analyze the model and preventive-maintenance milestone where vehicles begin to drop out.
- D04: Project preventive-maintenance demand by model and mileage milestone under an agreed scenario.
- D05: Determine whether the observed commercial vehicle population is growing or shrinking through acquisition, retention and loss.
- D06: Analyze retention evolution by model and investigate measurable factors associated with changes.
- D07: Replicate the previous repository's applicable retention indicators, with any changed definitions explicitly agreed and documented.
- D08: Interview the user iteratively, record confirmed decisions and open questions here, and produce a final Codex implementation brief only once requirements are agreed.
- D09: Prefer simple, maintainable code (KISS/YAGNI); no unnecessary UI, databases, frameworks or refactoring.

## Confirmed interview decisions

### Round 1 — Population and analytical unit (2026-12-28)

- D10 (Q01): Analyze PANA, NOPANA and total separately; preserve comparable-cycle restrictions when direct comparisons require them.
- D11 (Q02): VIN is the primary retention unit, including across customer changes. Customer loyalty is a secondary analytical indicator required for call center management and must be measured separately from vehicle retention.
- D12 (Q03): Use all available historical data for reconstructing vehicle behavior and reporting historical evolution. Investigate whether workshop attendance volumes are associated with retail sales volumes or changes across calendar years, including possible administrator changes. Administrator changes are hypotheses, not established causes; identify actual dates if available and consider other factors, differences in data coverage, model mix and cohort maturity.

### Round 2 — Data sources and historical coverage (2026-12-28)

- D13 (Q04): Continue reading retail.xlsx, taller.xlsx and clientes.xlsx directly from the existing SharePoint source location.
- D14 (Q05): The customer data is now real, not dummy. Enable secondary customer-loyalty analysis, subject to validation of document-number completeness, consistency and links to workshop orders. Do not infer legal ownership from a visit association.
- D15 (Q06): Include both all-workshop attendance and preventive-only attendance perspectives; primary retention and preventive demand remain preventive-specific. Separately display overall attendance, preventive attendance, non-preventive attendance, and unique VINs attended, with consistent denominators and no double-counting.
- D16 (Q07): User reports a SAP version migration in early 2025. Q1 2025 records may be affected, particularly January (some January records may appear in February or March); individual affected records are unknown. Preserve observed dates; flag Q1 2025 and avoid unverified reallocation. Proposed analytical handling: show monthly data with a quality warning and quarterly aggregates/sensitivity comparisons; validate before attributing changes to actual performance. Do not presume quarter totals are fully accurate.

### Round 3 — Retention and desertion methodology (2026-12-28, in progress)

- D17 (Q08): Commercial policy: 1K is expected one month after delivery. All subsequent preventive maintenance is due every 5,000 km driven or every six months, whichever occurs first. Legacy source contract contains maintenance service descriptions but does not require actual odometer readings. Distinguish true policy from its estimable implementation; confirm first 5K date anchor and historical proxy in follow-up Q08a/Q08b.
- D18 (Q09, partially confirmed): Business considers a vehicle active if it has visited the workshop in the last year; user also describes lost/inactive as one year overdue from its maintenance due date. These are not equivalent: under a six-month cycle the latter can imply 18 months without a visit. Confirm exact reference date, and whether any workshop visit or only preventive visits resets activity. Do not collapse active-park status, preventive overdue status and permanent loss into one measure before clarification.
- D19 (Q10): Preserve distinct flexible vehicle return/retention, exact milestone adherence, and missed preventive opportunity indicators, including early 1K/5K milestones.
- D20 (Q11): Adopt an initial standardized observation window of 90 calendar days after expected maintenance. Only opportunities whose full window is observable enter the standardized denominator; early/on-time returns within the window count, later returns are reported separately as accumulated/eventual retention. Preserve punctuality as a distinct indicator. Window may be adjusted later if needed.

## Prior project — static review baseline

Source: https://github.com/walther-leonardo/proyecto_cgo_demanda_proyectada
Reviewed main at commit 1844b4f445b6df04a175cde30be0777e078dfd6e. No business data downloaded or analyzed; code review only.

- `main_retencion.py`: orchestrates sources, canonical preventive history, return KPIs, cohorts, Snowball, client analysis, PANA matrix and optional Excel.
- `motor/datos.py`, `motor/demanda.py`: canonical input preparation, seven-day anchored preventive visit consolidation, ordered mileage milestones, history-based prediction and policy-based next dates.
- `motor_retencion/retencion.py`: return, adherence, punctuality and mileage transition analysis. Comparable transitions start at 5K -> 10K.
- `motor_retencion/cohortes.py`: 1K and 5K opportunities from delivery for PANA; 10K+ cycle opportunities for both parks; expected-month vs observed-return-month matrix; historical snapshots.
- `motor_retencion/pana.py`: PANA milestone histories, skipped milestones, vehicle matrix and current status.
- `motor_retencion/snowball.py`: 36 monthly snapshots, six-month vigency, accumulated/active/expired park, additions/reactivations/new expirations and base-100 index.
- `motor_retencion/clientes.py`: client/VIN continuity and loyalty profiles. Legacy definitions explicitly identify client information as dummy; the user now confirms actual customer information is real; quality validation remains pending.
- `motor_retencion/exportacion.py`: existing Excel output includes summary, definitions, KPIs, milestone retention, cohorts, opportunities, Snowball, client outputs and audits. Must be adapted to Excel-first analysis.
- `app_retencion.py`: dashboard sections Executive Summary, PANA Park, Retention by KM, Cohorts, Snowball, Clients and Methodology; reference only, no UI migration.
- `main.py` and `motor/demanda.py`: forecast logic uses historical references by VIN, park/model/transition/site and increasingly broad fallbacks, plus commercial-policy dates.
- Existing source contracts: retail.xlsx, taller.xlsx, clientes.xlsx; old project loads from SharePoint. The same SharePoint source location is confirmed; refresh procedure is not yet specified.

### Legacy rules to confirm, not silently redefine
- PANA: VIN observed in Retail; NOPANA: VIN observed in Taller and absent from Retail. NOPANA is observed capture, not the entire external market.
- Milestones 1K, 5K, 10K, 15K, etc.; 1K expected delivery +1 month; 5K delivery +6 months; later expected previous preventive +6 months.
- Return = later preventive visit, even if milestone skipped; adherence = exact expected milestone among returns; punctuality = within ±30 days among adherent returns.
- Legacy cycle summaries include observed early returns before maturity, while cohort summary restricts to mature opportunities. Fixed observation windows and denominators must be agreed before comparing cohorts.
- No observed return after due date is not proof of permanent defection (possible late return or incomplete observation); distinguish skipped service from lost vehicle.
- Snowball PANA enters at delivery; NOPANA from first observed preventive. The existing state code uses delivery as anchor if PANA has no preventive, then last preventive when available. It is a commercial observed-park proxy rather than the entire Honda fleet.

## Interview roadmap (estimated; flexible)

1. Population and analytical unit.
2. Source coverage and date cutoffs.
3. Return, adherence, dropout and maturity definitions.
4. Mileage milestones, model segmentation, and cohorts.
5. Park capture, losses and reactivation (Snowball).
6. Preventive-demand forecast scenario, horizon and assumptions.
7. Explanatory factors, reporting and Excel outputs.
8. Validation, delivery and final Codex implementation authorization.

## Open questions — round 3 follow-up

- Q08a: For first 5K after delivery, does the special 1K service reset the six-month clock, or does the 5K deadline remain six months from delivery (or earlier when the 5K mileage is reached)?
- Q08b: The legacy source contract has no required actual odometer column; can a reliable odometer field be obtained, or should we retain the six-month calendar policy as a transparent reference and use observed preventive transition intervals as a separate historical demand estimate rather than claim actual mileage-driven due dates?
- Q09a: Which threshold defines inactive park: 12 months since last workshop attendance, or 12 months after missed expected maintenance (typically up to 18 months since last preventive)? Recommendation: distinguish separate active-park and long-overdue measures.
- Q09b: Does any workshop attendance keep a VIN active, even without a preventive service, or only a preventive visit? Recommendation: report both all-workshop activity and preventive activity separately with the agreed inactivity rule.

## Resume instructions
Read this document first when resuming; do not re-ask confirmed decisions. Append or amend decisions with IDs and dates, distinguish open questions from agreed rules, and update estimated progress each round. Do not commit data exports, personal information or credentials (this repository is public).
