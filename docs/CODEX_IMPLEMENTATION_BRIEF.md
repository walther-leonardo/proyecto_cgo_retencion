# CGO Retention — Codex implementation brief

Date: 2026-12-29
Target repository: https://github.com/walther-leonardo/proyecto_cgo_retencion.git
Legacy reference: https://github.com/walther-leonardo/proyecto_cgo_demanda_proyectada.git
Reviewed legacy main commit: 1844b4f445b6df04a175cde30be0777e078dfd6e
Binding source: [RETENTION_REQUIREMENTS.md](RETENTION_REQUIREMENTS.md), decisions D01–D48.

## Mission

Implement a reliable, simple, reproducible Python analysis pipeline that reads the existing real dealership sources from SharePoint and generates a Spanish-language Excel report locally. It must explain the evolution and health of the observed vehicle park, pinpoint retention losses by model and maintenance milestone, measure customer loyalty as a secondary perspective, identify plausible explanatory factors, and project preventive demand under the three agreed scenarios.

Requirements discovery is complete. Follow D01–D48. Do not redesign the agreed business scope. This brief specifies execution and acceptance guidance. If an unresolved material decision affects correctness, ask Walther rather than assume a new business rule.

## Non-negotiable rules

1. KISS and YAGNI: simplicity over complexity. Reuse useful legacy business logic, but do not copy the whole application or introduce layers, frameworks, design patterns, classes or dependencies without real justification. Prefer clear functions, pandas transformations and a standard Excel writer. A small number of cohesive modules is enough; avoid a giant unmaintainable script and gratuitous fragmentation.
2. No Streamlit, UI, database, web server, scheduler, Databricks updater, SharePoint writes, cloud deployment, macros or unrelated refactoring. Run manually with `python main.py`.
3. Never invent data, observed metrics, source rows, model names, management dates, actual retail plans, historical performance or financial/commercial effects. No synthetic data in operational reports. Isolated test fixtures are allowed only for tests, clearly separated. A missing value is not zero unless measured as zero; flag unsupported calculations. Forecasts are estimates, never actuals; disclose methods and assumptions. Ask for any material scenario input not available rather than silently choosing an uplift or target.
4. Validate actual results; do not claim implementation complete merely because code runs or an Excel is created. Test, reconcile, inspect, and correct results. Report blocks and limitations honestly.
5. The source and target repositories are public. Never commit secrets, personal data, VIN-level detail, downloaded source data, Excel outputs, caches or logs containing sensitive values. Do not copy secret files from the old repository into Git. Do not print secrets, tokens or raw customer records.
6. Preserve current project conventions and any existing unrelated work. Inspect Git status and branch before changes. Do not rewrite history or force-push. Commit/push only when permissions and authorization permit; otherwise report the exact commands for Walther.

## 1. Inspect and establish a safe working environment

- Verify the active workspace is the NEW repository. Read the current requirements and brief first. Review actual repository contents and status. Inspect the legacy source modules listed in the requirements, especially m365 authentication/SharePoint read methods, canonical data preparation, visit consolidation, transitions, cohorts, PANA matrix, Snowball, client engine, demand projections and existing export logic.
- Record which components are reused, adapted, or intentionally excluded. Prefer one source of truth for visit normalization and shared business rules, not duplicated implementations.
- Confirm existing input-column contracts from the actual files, not guessed schemas. Preserve source identifiers as strings, handle dates, deduplicate carefully, classify services using existing mappings/logic, audit unrecognized models or milestones. In particular do not deduplicate VINs or customer documents in a way that destroys historical visits or customer–VIN associations.
- Use a minimal Python virtual environment and dependency set. Inspect actual Python version and dependencies; provide Windows PowerShell instructions and a cross-platform equivalent where needed.
- Review and strengthen .gitignore BEFORE any downloads, including local secrets/environment files, downloaded files/caches, outputs, local credentials and temporary reports. Keep safe example configuration with variable names only. No secrets or real data even in Git history.

### SharePoint access — user assistance when required

The old repository already reads retail.xlsx, taller.xlsx and clientes.xlsx from SharePoint. Reuse its supported read-only access method and discover the actual configuration keys/authentication flow from its code (e.g., m365/auth.py, m365/config.py, m365/sharepoint.py); do not guess keys or tenant configuration. Walther believes the necessary secrets already exist somewhere locally.

- Check whether required environment/configuration keys are present in the authorized environment without displaying values. Check existing documented paths or ask Walther to provide the location of the existing local secret file. Do not search broadly through unrelated sensitive files. Use local non-versioned configuration or existing environment variables, as appropriate.
- If a key/permission/package/network connection is missing, tell Walther precisely: what is missing, why, where the local value must be configured (file name/variable name), the commands he should run, and how Codex will verify access. If a login/interactive action is needed, ask him to complete it. Never ask him to paste tokens, passwords, client secrets or credentials into chat. Avoid modifying SharePoint or changing cloud permissions; ask for assistance if read-only access is denied.
- Test authentication and read access to the three files. Report safe metadata only (file names, row counts, date coverage, data-quality counts). If live access is blocked, continue with non-sensitive isolated tests if useful but mark real-data execution and validation BLOCKED, not complete. A user-supplied authorized local copy may support verification if explicitly agreed; do not silently substitute a different source.

## 2. Implement the canonical data and historical foundation

Use all available history. Read the three real input files, validate schema and date parsing, track earliest/latest coverage independently, define reproducible as-of cutoff based on actual observed coverage, and distinguish incomplete periods. Preserve original dates. Flag January–March 2025 SAP migration: do not relocate records without evidence; show monthly warnings, quarterly sensitivity and matched-period comparisons. Avoid interpreting missing historical periods as zero or true loss. Document left-censoring (first observed event is not necessarily lifetime first).

Core dimensions: VIN (primary unit), normalized model, model year, PANA delivery cohort year/month or NOPANA first observed attendance cohort, park (PANA/NOPANA/total), site, month/quarter/year, service class/nominal maintenance milestone. Do not infer actual odometer kilometers; they are unreliable.

Produce canonical analytical visits using anchored seven-calendar-day consolidation per VIN for both all-service and preventive perspectives; distinguish orders, visits, and distinct VINs. Reuse prior representative-record logic and maintain the distinction between mixed-service visits and non-preventive-only visits. Specify and verify counting rules to avoid summing overlapping visit categories. Audit repeated/backward grades, skipped services, unrecognized grades, duplicates and invalid records. Do not fabricate missing services.

## 3. Retention, milestones and cohorts

See D17–D28. Commercial policy is every 5,000 km or 6 months, whichever comes first; actual odometer is unsuitable, so calendar policy is the transparent reference. 1K from delivery +1 calendar month; first 5K from delivery +6 calendar months, regardless of 1K; subsequent cycles from the previous preventive service +6 calendar months. Historical observed intervals are separately used to estimate actual attendance timing.

Compute flexible return, adherence (exact expected service among observed returns), punctuality (legacy ±30 days among adherent returns), skipped/missed opportunities, and standardized 90-day retention. Use transparent eligibility and unique VIN/opportunity keys; do not confuse exact milestone attainment with any preventive return. Define early returns relative to a valid opportunity origin; no pre-origin return attribution. An observed return can satisfy flexible retention even when a milestone is skipped; it must not imply that missing mileage service was completed. Document treatment of special 1K/5K opportunities and repeated/retrograde visits, and prevent counting a single actual service as multiple attendance volumes.

The comparable 90-day KPI denominator includes only opportunities where the entire 90-day follow-up after policy expected date is observed. Count qualifying early/within-window returns; separately show later/eventual return, adherent return, punctuality and no observed return as of cutoff. Do not treat right-censored opportunities as loss. Reproduce applicable prior indicators with their legacy denominators where intentionally retained and label their distinction from standardized measures.

For model × maintenance milestone/transition, show numerator, denominator, rate, missed exact service, no-return counts, changes (percentage points for rate comparisons), and small-sample flags (<30 eligible observations). Include all valid observed milestones without arbitrary caps. Show both conditional next-transition analysis and cumulative exact attainment for mature PANA delivery cohorts; define time eligibility and compare like cohorts, never use future observations in past snapshots. For NOPANA, use observed history/first-observed cohorts, and compare PANA vs NOPANA on comparable cycles (10K+) rather than pretend NOPANA has delivery data.

## 4. Vehicle park, commercial capture and Snowball

Implement D23–D24 and D29–D32, superseding legacy 6-month Snowball activity definitions.

- PANA accumulated observed park enters upon original delivery; never-attended vehicles are separate, with not-yet-due vs missed first opportunity where relevant.
- NOPANA accumulated observed park enters first observed workshop visit of ANY service type. Track first observed preventive capture separately. Do not estimate the complete external market.
- Commercial activity = at least one qualifying workshop visit in previous 12 calendar months. Preventive activity = at least one qualifying preventive visit during same window. Never attended is not a previously active lost vehicle; distinguish it from inactive. Long-overdue maintenance = 12 calendar months after expected date without qualifying return; it is a separate business measure and not permanent desertion.
- Produce all historical available monthly snapshots by park/model for both activity views, plus quarterly/annual summaries and base-100 index. Opening, first activations, reactivations, newly inactive, closing and net change must reconcile. Distinguish new PANA deliveries from activity, and NOPANA capture types. Use month-end status transitions for reconciled flows; document any separate within-period events. Aggregate flows over periods and take opening/closing stocks rather than summing monthly stocks. No future-event leakage; the first observable snapshot is a baseline, not necessarily genuine first activation.

## 5. Forecast preventive services

Default 12-month configurable calendar horizon, monthly model × nominal maintenance mileage × park × component. Default calibration: most recent 24 months of mature opportunities; historical reports still use all available history. Show reference counts, fallback level and coverage, small-sample flags, and explain affected periods.

Three scenarios:
- Theoretical calendar-policy demand (full compliance), not actual odometer-driven demand.
- Expected current-performance volume using empirical historical timing and conditional return/adherence/observed maintenance grades. Do not treat flexible return probability as exact-service probability. Choose simple statistically defensible estimates and transparent broader fallbacks.
- Improved-retention scenario: configurable improvement parameters; use user-approved assumptions, bound probabilities between 0 and 1. If not supplied, identify the needed input and ask Walther before presenting numerical improvement results; do not invent a target.

Four components shown separately: existing PANA, existing NOPANA, future PANA deliveries (approved retail plan if provided; otherwise labeled historical estimate with documented scope/monthly model mix), future NOPANA preventive captures (documented historical estimate). Distinguish new and existing VINs and do not fabricate individual VINs for aggregated future entries. Estimate subsequent milestones within the horizon, propagating conditional probabilities rather than assuming previous hypothetical visits happened. Keep regular demand, overdue backlog and expected reactivations separate, avoiding duplicate attribution. Do not dump every overdue vehicle into month one. Use explicit, reproducible timing and weighted counts; preserve full numeric precision internally and round only on display. Show projected counts, assumptions, forecast limitations and sensitivity; where possible back-test with a historical cutoff using only data available at that time, compare projection vs observed future volumes and disclose error/coverage. If meaningful inputs/coverage are missing, flag, do not fabricate completion.

## 6. Explanatory factors and loyalty

All D38–D40 perspectives: retail deliveries (consider lags), vehicle age, delivery cohorts, model and site mix, captures/loss/reactivation, service mix, and visits per VIN. Reconcile total visits = unique attended VINs × mean visits per attended VIN. Compare 2026 with equivalent historical periods for model-level changes in visit volume (counts and relative %), share (pp), retention (pp), attendance, park and relevant factors. Distinguish genuine retention performance from volume or mix changes and association from causation. Use same observation windows and matched elapsed dates; clearly flag partial 2026 and SAP Q1 2025 comparability. Optional simple business-events config (date/event/site/notes); no invented administrator dates or unsupported causal attribution.

Secondary customer loyalty: returning, active/inactive and reactivated customers, visits per customer, same VIN vs multi-VIN recurrence, vehicle continuity despite changed associated customer, customer–VIN continuity. Validate document completeness, consistency and join coverage; preserve history and separate unknown identities. Association is not legal ownership. Aggregate loyalty only in output; VIN-level analytical detail allowed locally. No direct customer documents/names/contact details or operational campaign lists.

## 7. Excel deliverable

Run on demand and produce a timestamped local `output/Retencion_CGO_YYYYMMDD_HHMMSS.xlsx` (ignored by Git), Spanish sheet labels/definitions. Keep the order and exact sheet names practical and within Excel limits. Include:
- Resumen ejecutivo: key totals, retention, park, trends and actionable observations warranted by actual data; numerator/denominator alongside rates.
- Evolución histórica: full monthly chronology, quarterly/annual summaries, 2026 comparative table with previous equivalent periods, absolute/relative changes and retention changes in pp.
- Parque vehicular (PANA/NOPANA/total, including never attended, active commercial, active preventive, inactive, long-overdue and appropriate detail).
- Retención modelo × KM, cohortes (delivery/first observed and expected-month versus return-month), commercial Snowball, preventive Snowball, demand forecast (three scenarios × four components), customer loyalty, explanatory factors.
- Bases analíticas with filterable flat tables including VIN-level audit/detail suitable for pivot tables; methodology, parameters, source coverage, data quality, and reconciliations. No customer PII fields in output.
- Historical charts: SIX editable native Excel column charts, a set for all-workshop analytical visits and a set for preventive analytical visits. Each set: (1) stacked absolute values by model, (2) 100% stacked composition by model, same colors and legend, (3) blue single-series total counts with labels. Cover all historical periods; split views or use annual summaries for readability without dropping underlying full monthly data. Use consistent model palette, transparent grouping if necessary, and provide full model detail in tables. Count orders and unique VINs in tables separately. Use readable labels, axis/units, conditional formats for change/quality, filters/freeze panes and sensible formatting. Avoid visuals with misleading stacking or rate denominators.
- Keep workbook practical; separate large detail exports only if actual size/Excel limits justify it; never truncate silently. No macros or unnecessary dashboards.

## 8. Validation gates — mandatory

A. Unit/edge tests on isolated test fixtures: anchored 7-day boundary and non-rolling behavior, multi-order and mixed services, 1K/5K dates including 1K not resetting 5K, future/immature opportunities and 90-day boundary, skipped/repeated/backward mileage, missing/invalid IDs/dates, PANA never attended, NOPANA commercial-only vs preventive capture, 12-month active/inactive boundary and long-overdue separate, reactivation and stock-flow reconciliation, customer identity changes/dedup and missing coverage, forecast probability and no duplicate opportunity, cohort cutoffs/no leakage. Include zero denominators, empty inputs, and bad source schema handling.

B. Actual source checks: run real SharePoint load, inspect schema/date coverage, class/model/mileage distribution, duplicates, missing fields, linkage rates, all relevant counts; record summaries, not private rows in Git. Evaluate anomalies and the Q1 2025 warning. Resolve correctness bugs rather than ignore failures.

C. Analytical verification on actual results: verify PANA + NOPANA totals (using additive counts; distinct counts dedup), opportunities and return/adherence denominators, percentages in valid ranges, no future events in snapshots, stock-flow identity by park/model/month, preventive activity subset of commercial activity, model chart counts vs tables and total, normalized percentages, matching periods and all-history coverage, forecast sum by component/scenario/month/model/milestone, and manually trace a small authorized sample of actual VIN histories locally without exposing them. Compare applicable legacy metrics on same inputs/periods/definitions; explain intentional differences (e.g., new activity rules); investigate unexpected material differences.

D. Real Excel check: save and reopen generated .xlsx using suitable tools; inspect all sheets and charts, cell types/values, headers, filters, ranges/formulas, missing/error values, layout/readability, sensitive fields, and reconciliation warnings. Check underlying chart series against validated summary tables and view the rendered workbook if the environment supports it. Do not claim visual inspection if unavailable; ask for user assistance if needed. Fix source and regenerate until checks pass or clearly state unresolved issues.

E. Final review: summarize actual, measured findings on 2026 vs history (no speculative conclusions), actual run cutoff, row counts and relevant tests, known limitations and any remaining actions. If live access fails, label production report/real validation blocked; do not deliver test figures as business results. Do not declare production completion until the actual Excel is produced and validated.

## 9. Development workflow and persistence

- First read the binding decisions, inspect legacy/new repositories and existing environment, then write a short implementation plan (not a long architecture document).
- Create/update `docs/PROGRESS.md` at meaningful checkpoints: date, completed work, decisions/changes, next step, test status, blockers and safe commands; avoid secrets, private identifiers and actual detailed business exports. Read it first when resuming to minimize redundant work.
- Work incrementally in focused steps: source connection and canonical data → retention/cohorts → park/snowball → forecast/loyalty/explanatory analysis → Excel → actual validation. Test as you go. No scope creep.
- Keep a small configuration file for 12-month horizon, 24-month history calibration, 90-day standardized window, 12-month activity threshold, sample minimum 30, scenario assumptions, and optional dated events or retail plan. Explain values in README; optional values not supplied remain explicitly unset, not invented.
- README: minimal setup, environment variables by name (never values), safe SharePoint configuration, installation and run command, configuration definitions, output location, validation/test instructions, known source limitations and KPI methodology reference. Use a `.env.example`/safe sample only if compatible with existing authentication; never expose secret values.
- Use existing Git workflow and report commit/branch status honestly. Deliver code, tests, documents and locally generated validated Excel output (not in Git). Provide a succinct completion report: what changed, executed commands, test results, actual data validation, report file location, limitations and user actions. No claim of commit/push/deploy without verification.

## Scope boundary

Implementation should prioritize business accuracy and maintaining a lightweight pipeline. Do not build a general-purpose ETL framework, modeling platform, enterprise BI solution or background service. Where the available data cannot answer a question reliably, show that limitation instead of inventing an answer. When blocked, tell Walther exactly how to help and what will remain unverified.

## Phase 2 supplement

Decision D43 still requires the six editable annual attendance charts. Decisions D49–D55 add the managerial story and the chart families in [Excel storytelling and model-quality enhancement](EXCEL_STORYTELLING_BRIEF.md). The workbook verification checks the original six and the additional families against their saved source tables.
