# CGO Retention — Requirements and decision log

Status: discovery in progress. Implementation not authorized yet.
Last updated: 2026-12-29.
Requirements interview: rounds 1–6 completed; round 7 of approximately 8 thematic rounds in progress. 28 interview decisions confirmed. Estimated interview progress: 75%. Initial scope is confirmed below. The estimated number of rounds may change.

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

## Open questions — round 7

- Q25: Confirm explanatory cuts: retail deliveries (lagged), age and cohort mix, model mix, park capture/loss/reactivation, attendance frequency, preventive versus non-preventive mix, workshop/site, and relevant historical breaks. Recommend decomposition of annual attendance into unique attended VINs × visits per attended VIN and compare cohort-level rates, avoiding causal claims.
- Q26: Are documented administrator/management changes or relevant workshop openings/closures available as dates (and locations where appropriate), or should the initial report identify changes in trends by year without assigning them to particular administrators? Recommend optional configuration of dated business events; do not infer causes solely from coinciding changes.
- Q27: Confirm secondary customer-loyalty metrics: returning customers by document ID and repeat visits, retention on same VIN versus across VINs, active/inactive customers, multi-vehicle clients, reactivation, and customer-VIN continuity; distinguish missing/unreliable documents and avoid interpreting a new associated document as legal ownership change. Aggregate report plus optionally restricted customer-level operational detail.
- Q28: Confirm Excel delivery structure and language: recommended one Spanish-language analytical workbook with executive summary, prepared summary tables/heatmaps and filters, methodology, quality warnings, retention/cohort/Snowball/forecast/loyalty/detail sheets; simple flat analysis-ready tables (plus a small number of clear charts if helpful), no dependence on manual pivot setup or macros. If detail exceeds practical Excel size, separate detail exports; no PII or credentials in repo.
- Q29: For forecast calibration, recommend configurable 24 months of recent mature opportunities as the default while retaining all history for analysis, use 30 observations threshold and transparent hierarchical fallbacks (park/model/milestone → broader segments). Treat potentially affected Q1 2025 periods and partial coverage explicitly; if uncertain, compare alternative calibration periods. Improved scenario parameters configurable; no invented target or uplift without labeling assumptions.

## Resume instructions
Read this document first when resuming; do not re-ask confirmed decisions. Append or amend decisions with IDs and dates, distinguish open questions from agreed rules, and update estimated progress each round. Do not commit data exports, personal information or credentials (this repository is public).
