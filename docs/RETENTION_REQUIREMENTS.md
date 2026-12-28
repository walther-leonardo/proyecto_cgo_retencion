# CGO Retention — Requirements and decision log

Status: discovery in progress. Implementation not authorized yet.
Last updated: 2026-12-28.
Requirements interview: rounds 1–4 completed; round 5 of approximately 8 thematic rounds in progress. 19 interview decisions confirmed. Estimated interview progress: 50%. Initial scope is confirmed below. The estimated number of rounds may change.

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

### Round 3 — Retention and desertion methodology (2026-12-28)

- D17 (Q08): Commercial policy: 1K is expected one month after delivery. All subsequent preventive maintenance is due every 5,000 km driven or every six months, whichever occurs first. Legacy source contract contains maintenance service descriptions but does not require actual odometer readings. Distinguish true policy from its estimable implementation; resolved in D21–D22.
- D18 (Q09, resolved): Business uses a 12-month activity window. Separate vehicle activity, long-overdue maintenance and observed return; exact rules confirmed in D23–D24.
- D19 (Q10): Preserve distinct flexible vehicle return/retention, exact milestone adherence, and missed preventive opportunity indicators, including early 1K/5K milestones.
- D20 (Q11): Adopt an initial standardized observation window of 90 calendar days after expected maintenance. Only opportunities whose full window is observable enter the standardized denominator; early/on-time returns within the window count, later returns are reported separately as accumulated/eventual retention. Preserve punctuality as a distinct indicator. Window may be adjusted later if needed.

- D21 (Q08a): The 5K calendar deadline is six months from original vehicle delivery, not six months from the 1K visit. The 1K service never resets that deadline.
- D22 (Q08b): Actual odometer data is unreliable and must not be used to calculate policy due dates or infer kilometers driven. Use recorded service milestones (nominal maintenance grade, not actual odometer) and observed calendar intervals. The calendar policy is a reference (1K +1 month; 5K delivery +6 months; later +6 months since previous preventive), while historical behavior supports a separate expected-demand estimate. Flag relevant data-quality limitations and avoid claiming actual mileage-based due dates.
- D23 (Q09a): Inactive vehicle means no qualifying attendance during the previous 12 months at the observation date. Long-overdue maintenance is a separate indicator: 12 months after the expected maintenance date without qualifying return. Neither is irreversible loss; reactivation remains possible.
- D24 (Q09b): Maintain two parallel activity views: commercially active VINs = at least one eligible workshop attendance of any service type during the prior 12 months; preventively active VINs = at least one preventive visit during that same interval. A VIN may be commercially active but preventively inactive. Eligibility of vehicles never attended and first-entry mechanics to be specified in Snowball round.

### Round 4 — Mileage milestones, model segmentation and cohorts (2026-12-28)

- D25 (Q12): Provide both conditional next-service return/adherence among eligible prior-service vehicles and cumulative exact-milestone attainment among sufficiently mature delivery cohorts (PANA). Use VIN-based denominators with eligibility stated; for NOPANA use observed-history transitions and first-observed-service cohorts, not assumed retail dates. Missing milestones must never be counted as actual attendance.
- D26 (Q13): Analyze three independent dimensions: normalized model, vehicle model year, and delivery year/month (PANA); NOPANA uses first observed attendance year/month instead of an unknown delivery date.
- D27 (Q14): Include every valid preventive maintenance milestone supported by the data with no arbitrary mileage cap. Flag results with fewer than 30 eligible opportunities/VINs as small-sample indicators (initial suggested threshold accepted); show denominator and numerator, and avoid overinterpreting unstable rates.
- D28 (Q15): Preserve the seven-day anchored consolidation rule for both preventive and all-workshop visits, with distinct order counts versus analytical visit counts. Same VIN orders within seven calendar days of the first order in a visit form a single analytical visit, not a rolling chain. Maintain canonical preventive sequence rules; audit duplicates, repeated grades and backward grades rather than treating these as new milestone attainment.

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

## Open questions — round 5

- Q16: PANA enters the accumulated park at delivery, even without workshop visits. Should never-attended PANA be reported as its own category (including recent deliveries not yet due), rather than labeling it a previously active vehicle that has been lost? Recommendation: yes; neither commercial nor preventive activity is established without eligible attendance.
- Q17: Should NOPANA enter the accumulated observed commercial park from first attendance of any service type, even if it has never returned for preventive maintenance? Recommendation: yes, with first observed preventive tracked independently as preventive capture. Keep NOPANA capture distinct from reactivation; no estimate of the unobserved external fleet.
- Q18: For each of the two activity perspectives and for each park/model, should monthly stock/flow reporting show previous active park, first-time activations, reactivations, newly inactive VINs and closing active park; separately identify PANA new deliveries, NOPANA first observed commercial capture, and net active-park variation? Recommendation: yes; reconcile opening + activations + reactivations - exits = closing, using mutually exclusive month-end status transitions; record other within-month events separately if needed.
- Q19: Should the Snowball history cover all available monthly snapshots instead of the legacy 36 months, with annual/quarterly summaries, year-on-year comparisons, explicit partial periods and known Q1 2025 flags? Recommendation: yes; use the latest observed source cutoff rather than projecting future historical snapshots. Exclude or flag incomplete comparison periods.

## Resume instructions
Read this document first when resuming; do not re-ask confirmed decisions. Append or amend decisions with IDs and dates, distinguish open questions from agreed rules, and update estimated progress each round. Do not commit data exports, personal information or credentials (this repository is public).
