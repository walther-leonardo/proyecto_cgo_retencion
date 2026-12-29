# CGO Retention — Requirements and decision log

Status: requirements discovery complete. The user will initiate implementation in a separate Codex session; this document is the agreed requirements baseline.
Last updated: 2026-12-29.
Requirements interview: all 8 rounds completed. 38 interview decisions and one additional final execution requirement confirmed; 48 total decisions including initial scope. Interview progress: 100%. Initial scope is confirmed below. Post-implementation enhancement decisions D49–D55 are appended below. The estimated number of rounds may change.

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
- D24 (Q09b): Maintain two parallel activity views: commercially active VINs = at least one eligible workshop attendance of any service type during the prior 12 months; preventively active VINs = at least one preventive visit during that same interval. A VIN may be commercially active but preventively inactive. Eligibility of vehicles never attended and first-entry mechanics are defined in D29–D31.

### Round 4 — Mileage milestones, model segmentation and cohorts (2026-12-28)

- D25 (Q12): Provide both conditional next-service return/adherence among eligible prior-service vehicles and cumulative exact-milestone attainment among sufficiently mature delivery cohorts (PANA). Use VIN-based denominators with eligibility stated; for NOPANA use observed-history transitions and first-observed-service cohorts, not assumed retail dates. Missing milestones must never be counted as actual attendance.
- D26 (Q13): Analyze three independent dimensions: normalized model, vehicle model year, and delivery year/month (PANA); NOPANA uses first observed attendance year/month instead of an unknown delivery date.
- D27 (Q14): Include every valid preventive maintenance milestone supported by the data with no arbitrary mileage cap. Flag results with fewer than 30 eligible opportunities/VINs as small-sample indicators (initial suggested threshold accepted); show denominator and numerator, and avoid overinterpreting unstable rates.
- D28 (Q15): Preserve the seven-day anchored consolidation rule for both preventive and all-workshop visits, with distinct order counts versus analytical visit counts. Same VIN orders within seven calendar days of the first order in a visit form a single analytical visit, not a rolling chain. Maintain canonical preventive sequence rules; audit duplicates, repeated grades and backward grades rather than treating these as new milestone attainment.

### Round 5 — Snowball / activity stocks and flows (2026-12-29)

- D29 (Q16): Include PANA in the accumulated observed park upon delivery. Report never-attended VINs separately (and distinguish recent not-yet-due deliveries from missed initial opportunities); do not count them as active before an eligible workshop attendance or as a loss of previously active vehicles.
- D30 (Q17): Include NOPANA in the accumulated commercial park at its first observed workshop attendance of any service type. Track first commercial capture and first preventive capture separately. First observed capture is not necessarily the first lifetime visit due to historical source boundaries; do not infer unobserved external fleet size.
- D31 (Q18): For commercial and preventive activity, separately report opening active park, first activations, reactivations, new inactive VINs, closing active park, net change, PANA deliveries, and applicable NOPANA first-observed captures. Segment by park and model. Use mutually exclusive month-end transitions to reconcile opening + first activations + reactivations - newly inactive = closing; distinguish deliveries from activity, include zero-count reporting groups, and avoid double-counting. Report beginning/ending stock and aggregate flows for periods (do not add monthly stocks).
- D32 (Q19): Use all available historical monthly snapshots rather than the legacy 36-month cap; also provide quarterly and annual summaries, comparable year-on-year changes and base-100 Snowball index. Begin comparisons at a meaningful observed baseline, flag left-censoring, partial periods and Q1 2025 migration uncertainty. Do not interpret missing periods as zero or compare incomplete periods as complete.

### Round 6 — Preventive demand projection (2026-12-29)

- D33 (Q20): Forecast dates/horizon configurable, with a default of 12 months and monthly results. Use the observed data cutoff; explicitly identify any partial month and forecast start.
- D34 (Q21): Include three scenarios: theoretical calendar-policy opportunities assuming full compliance; expected preventive attendance based on current historical behavior; and a configurable improved-retention scenario. Keep nominal opportunities, flexible returns and expected exact-grade services distinct. Show assumptions, historical calibration coverage and model/milestone fallback references.
- D35 (Q22): Forecast four distinguishable components: existing PANA, existing NOPANA, future PANA deliveries (retail plan if provided, otherwise a labeled historical estimate), and future NOPANA captures (historical estimate). Avoid overlapping existing VINs and projected new acquisitions; identify any coverage limitations.
- D36 (Q23): Report regular preventive opportunities, overdue backlog, and expected reactivations separately. Do not move all overdue opportunities into the first forecast month or assume them as guaranteed service. Estimate realistic recovery separately if data support it; otherwise make recovery assumptions transparent and configurable.
- D37 (Q24): Estimate all preventive services potentially occurring within the configured horizon, including subsequent milestones of the same VIN, using sequential conditional probabilities and dates. Do not treat a projected prior service as certain; prevent double-counting and use simple, documented calculations.

### Round 7 — Explanatory factors and Excel deliverable (2026-12-29)

- D38 (Q25): Include all agreed explanatory factors: lagged retail deliveries, vehicle age and cohort mix, model mix, NOPANA capture, reactivation/loss, visit frequency, preventive/non-preventive mix, and workshop/site. Decompose annual attendance as unique attended VINs × average visits per VIN, use comparable observation periods and avoid unsupported causal attribution.
- D39 (Q26): Exact administrator change dates are unknown. Provide an optional, simple configurable business-events file for future management changes, site openings/closures, system migrations and commercial-policy changes, with date, event, optional site and notes. Do not invent dates or associate changes with named administrators without evidence.
- D40 (Q27): Include agreed secondary customer-loyalty metrics: returning, active/inactive and reactivated customers; visits per customer; same-VIN recurrence, multi-VIN recurrence, VIN loyalty despite a changed associated customer, and customer–VIN continuity. Use document identifiers with coverage/quality flags; do not infer legal ownership.
- D41 (Q28): Deliver a Spanish-language Excel report with executive summary, historical evolution, vehicle park, model/mileage retention, cohorts, commercial and preventive Snowball, demand forecast, customer loyalty, explanatory factors, analytical bases, and quality/methodology. Provide ready-to-use tables, filters, conditional formats, useful editable charts, and flat bases suitable for Excel pivots; no macros. User explicitly requested three historical column-chart types as in the provided examples: (1) model composition in absolute counts, stacked and color-coded by model, (2) model composition as percentages, 100% stacked using the same model colors and legend, and (3) total volume in counts, single-color (blue) columns with totals. Cover all available historical data. Show monthly chronology with annual summaries/comparisons as needed for readability; specifically identify improvements and deterioration in 2026 vs equivalent past periods using absolute and percentage changes and relevant retention indicators (not equating mix share or volume growth with retention improvement). Flag Q1 2025 migration, partial 2026 periods and non-comparable coverage. Chart volume measure and both chart sets are confirmed in D43.
- D42 (Q29): Default forecast calibration window is the most recent 24 months of mature opportunities, configurable independently of full historical reporting. Apply small-sample flags and documented broader historical fallback references with consistent denominators. Explicitly flag limitations of historical coverage and affected periods.

### Round 8 — Execution, delivery and validation (2026-12-29)

- D43 (Q30): Generate the three historical charts in D41 for both all-workshop analytical visits and preventive analytical visits (six charts in total, with consistent model colors). Chart quantities are analytical visits, not orders or distinct VINs; include distinct orders and unique VINs in tables. Cover all available comparable history and explicitly compare model-level volume and standardized retention in 2026 versus prior matched periods.
- D44 (Q31): Implement a simple on-demand Python workflow, executable via `python main.py`, with a small configuration file. Read the existing SharePoint input files only; never modify them. No upstream updater, Streamlit, web server, database, scheduler, automatic publication or deployment in this phase.
- D45 (Q32): Write timestamped Spanish Excel output locally under `output/` by default. Ignore output and source/cache files in Git; separate large detail file(s) only if needed to avoid Excel limits or unacceptable performance. No SharePoint report upload.
- D46 (Q33): Scope customer-level outputs to aggregate loyalty indicators and VIN-level detail only. No named customer operational lists, document numbers, names, phones, email addresses, or other direct customer identifiers in delivered analytical report. Use actual customer identifiers internally for validated joins/deduplication and aggregate loyalty metrics only. VIN-level exports are confidential local artifacts, never committed to public GitHub.
- D47 (Q34): Prioritize simplicity (KISS/YAGNI), relevant reuse of prior tested logic, clear modular code, automated business-rule tests, data validation, reconciliation, verified Excel output, concise README, and a persistent progress log. Avoid unrelated refactors, unnecessary frameworks/dependencies and speculative abstractions.

### Final execution requirement (user instruction, 2026-12-29)

- D48: Do not invent, fill in or present fabricated business data, assumptions, or results as observed. Inspect actual calculations and output from real SharePoint data before claiming successful real-data validation. Synthetic fixtures are permitted only for isolated tests and must never enter production reports. Explicitly label estimates, forecasts, unavailable values and limitations. If SharePoint secrets, authentication, environment permissions, source coverage, or any other blocker prevents execution, ask Walther for the precise safe action needed; specify required variable names and configuration steps without exposing their values. Never request secrets in chat or store them in Git. Do not bypass permissions or falsely declare completion.

### Post-implementation enhancement — Excel storytelling (2026-12-29)

- D49: Retain the existing analytical pipeline and expand the Excel report with ready-to-read charts, descriptive observations and business interpretation based on actual validated data. Include a first-position narrative sheet ("Historia del parque") explaining park composition, historical changes in retention and the 2027 outlook. Keep the original detailed tables and the six requested attendance charts.
- D50: Show CRV, WRV, HRV and PILOT individually in visual and executive analysis. Group other valid models as "Otros modelos" unless their actual magnitude merits separate visualization. Keep ungrouped canonical model detail in analytical bases and forecast calibration. Use a documented, consistent grouping criterion and colors; never arbitrarily hide the four named models.
- D51: Model data cleaning: ignore GLORY and MDX (erroneous models identified by Walther); normalize ODYSSET to ODISSEY. Apply consistent normalization upstream in Retail/Taller and downstream joins, opportunities, park, projections, and optional retail-plan model inputs, with audit counts and reconciliation of excluded records/VINs. Do not guess when the same VIN has conflicting valid and invalid model evidence; document and resolve from reliable canonical source or ask Walther. Never silently reclassify model errors as NOPANA or "Otros". Preserve all other valid observations.
- D52: Provide historical retention graphs (monthly/quarterly/annual where readable), retention percentage by model, PANA by sale/delivery year cohort, PANA vs NOPANA comparable retention, model × nominal mileage desertion and exact attainment. Display sample sizes, coverage warnings, denominators, and 2026 improvements/deterioration against comparable past periods; respect all existing retention rules, including 90-day maturity and comparable 10K+ cycles.
- D53: Create park composition and active park movement visuals inspired by the two user-provided examples, for total observed park and each CRV, WRV, HRV and PILOT. Show preventive active as subset of commercial active, commercial-only active, previously active but currently inactive, and never-attended as separate categories. Waterfall opening + first activation + reactivation − new inactivity = closing, with actual values and clear period, net change and %; distinguish commercial and preventive perspectives. No illustrative figures in production.
- D54: Include 2027 projection visuals and narrative: monthly preventive service volumes by three existing scenarios, annual comparisons and four demand components; model/mileage views including priority models. Separate theoretical opportunities, expected projected services and retention performance. Do not imply a definitive future retention rate or future active park stock without a defensible explicit method; label assumptions and future estimates and present backtest limitations.
- D55: Each key chart should have a concise data-derived description, comparative business interpretation, and relevant warning or implication. The story must identify actual improvements and deterioration, not just display numbers. No fabricated findings or causal claims. Make enhancements in the reusable Excel generator; review real output and update chart verification to support the expanded set.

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
- Existing source contracts: retail.xlsx, taller.xlsx, clientes.xlsx; old project loads from SharePoint. The same SharePoint source location is confirmed; on-demand read-only report runs are specified in D44.

### Legacy rules and compatibility notes (superseded where confirmed decisions differ)
- PANA: VIN observed in Retail; NOPANA: VIN observed in Taller and absent from Retail. NOPANA is observed capture, not the entire external market.
- Milestones 1K, 5K, 10K, 15K, etc.; 1K expected delivery +1 month; 5K delivery +6 months; later expected previous preventive +6 months.
- Return = later preventive visit, even if milestone skipped; adherence = exact expected milestone among returns; punctuality = within ±30 days among adherent returns.
- Legacy cycle summaries include observed early returns before maturity, while cohort summary restricts to mature opportunities. The standardized 90-day window is now confirmed in D20; legacy and standardized KPI denominators must remain explicitly distinct.
- No observed return after due date is not proof of permanent defection (possible late return or incomplete observation); distinguish skipped service from lost vehicle.
- Snowball PANA enters at delivery; NOPANA from first observed preventive. The existing state code uses delivery as anchor if PANA has no preventive, then last preventive when available. It is a commercial observed-park proxy rather than the entire Honda fleet. The new 12-month attendance activity and park entry rules in D23–D24 and D29–D32 supersede these legacy Snowball definitions.

## Interview roadmap (estimated; flexible)

1. Population and analytical unit.
2. Source coverage and date cutoffs.
3. Return, adherence, dropout and maturity definitions.
4. Mileage milestones, model segmentation, and cohorts.
5. Park capture, losses and reactivation (Snowball).
6. Preventive-demand forecast scenario, horizon and assumptions.
7. Explanatory factors, reporting and Excel outputs.
8. Validation, delivery and final Codex implementation authorization.

## Open questions

Original requirements discovery completed. Post-implementation visual and model-cleaning refinements are defined in D49–D55; confirm any material implementation uncertainty with Walther. Runtime source structure, credentials, actual data quality, parameter values for retail plan/improvement scenario and environment access must be verified by Codex, with any material business decisions referred to Walther rather than invented. Optional assumptions must be explicit, configurable and approved where material.

## Implementation handoff

See `docs/CODEX_IMPLEMENTATION_BRIEF.md` for execution instructions, validation gates and delivery criteria. The original D01–D48 decisions remain binding. Post-implementation enhancements D49–D55 supplement them; see `docs/EXCEL_STORYTELLING_BRIEF.md` for the focused follow-up scope. Update the old brief's six-chart acceptance criterion to retain those six plus the requested additional visuals; the brief otherwise remains applicable.

## Resume instructions
Read this document first when resuming; do not re-ask confirmed decisions. Append or amend decisions with IDs and dates, distinguish open questions from agreed rules, and update estimated progress each round. Do not commit data exports, personal information or credentials (this repository is public).
