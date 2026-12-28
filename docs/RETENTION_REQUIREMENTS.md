# CGO Retention — Requirements and decision log

Status: discovery in progress. Implementation not authorized yet.
Last updated: 2026-12-28.
Requirements interview: round 1 completed; round 2 of approximately 8 thematic rounds in progress. 3 interview decisions confirmed. Estimated interview progress: 12.5%. Initial scope is confirmed below. The estimated number of rounds may change.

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

## Prior project — static review baseline

Source: https://github.com/walther-leonardo/proyecto_cgo_demanda_proyectada
Reviewed main at commit 1844b4f445b6df04a175cde30be0777e078dfd6e. No business data downloaded or analyzed; code review only.

- `main_retencion.py`: orchestrates sources, canonical preventive history, return KPIs, cohorts, Snowball, client analysis, PANA matrix and optional Excel.
- `motor/datos.py`, `motor/demanda.py`: canonical input preparation, seven-day anchored preventive visit consolidation, ordered mileage milestones, history-based prediction and policy-based next dates.
- `motor_retencion/retencion.py`: return, adherence, punctuality and mileage transition analysis. Comparable transitions start at 5K -> 10K.
- `motor_retencion/cohortes.py`: 1K and 5K opportunities from delivery for PANA; 10K+ cycle opportunities for both parks; expected-month vs observed-return-month matrix; historical snapshots.
- `motor_retencion/pana.py`: PANA milestone histories, skipped milestones, vehicle matrix and current status.
- `motor_retencion/snowball.py`: 36 monthly snapshots, six-month vigency, accumulated/active/expired park, additions/reactivations/new expirations and base-100 index.
- `motor_retencion/clientes.py`: client/VIN continuity and loyalty profiles. Legacy definitions explicitly identify client information as dummy; actual data suitability remains unconfirmed.
- `motor_retencion/exportacion.py`: existing Excel output includes summary, definitions, KPIs, milestone retention, cohorts, opportunities, Snowball, client outputs and audits. Must be adapted to Excel-first analysis.
- `app_retencion.py`: dashboard sections Executive Summary, PANA Park, Retention by KM, Cohorts, Snowball, Clients and Methodology; reference only, no UI migration.
- `main.py` and `motor/demanda.py`: forecast logic uses historical references by VIN, park/model/transition/site and increasingly broad fallbacks, plus commercial-policy dates.
- Existing source contracts: retail.xlsx, taller.xlsx, clientes.xlsx; old project loads from SharePoint. New source location/refresh procedure not yet agreed.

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

## Open questions — round 2

- Q04: Continue loading retail.xlsx, taller.xlsx and clientes.xlsx from the same SharePoint location, or use local copies / another source for the Excel report?
- Q05: Is clientes.xlsx now real and reliable (not dummy as described by the legacy code)? If not, is there a reliable customer document identifier on the workshop orders themselves, and can customer loyalty be based on that?
- Q06: Does the historical workshop source include all service types or only preventive maintenance? For attendance-volume diagnosis, should the report separately show all workshop attendance and preventive attendance, keeping the primary retention and demand KPIs preventive-only?
- Q07: Are retail and workshop records historically complete from their first recorded dates, or are there known gaps/migrations? If unknown, determine observed coverage and flag any gaps; do not treat missing historical records as lost vehicles.

## Resume instructions
Read this document first when resuming; do not re-ask confirmed decisions. Append or amend decisions with IDs and dates, distinguish open questions from agreed rules, and update estimated progress each round. Do not commit data exports, personal information or credentials (this repository is public).
