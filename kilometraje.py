"""Volumen preventivo por hito nominal a partir de la visita analítica."""

import numpy as np
import pandas as pd

from datos import PRIORITY
from historia import Gráfico, SAP, TOTAL, num, pct, pp

SCOPES = (TOTAL, *PRIORITY)
UNKNOWN_GRADE = "Sin hito"
MAX_INDIVIDUAL = 10
VOLUME_NOTE = "Volumen de visitas. Para evaluar retención, consulte las oportunidades maduras."


def medida(actual, anterior):
    """Variación de dos distribuciones completas, con denominadores explícitos."""
    result = pd.DataFrame({"Actual": actual, "Anterior": anterior})
    result["Δ visitas"] = result["Actual"] - result["Anterior"]
    result["Δ visitas_pct"] = result["Δ visitas"] / result["Anterior"].replace(0, np.nan)
    result["Actual_pct"] = result["Actual"] / result["Actual"].sum() if result["Actual"].sum() else np.nan
    result["Anterior_pct"] = result["Anterior"] / result["Anterior"].sum() if result["Anterior"].sum() else np.nan
    result["Δ participación pp"] = (result["Actual_pct"] - result["Anterior_pct"]) * 100
    return result


def lectura(comparison, scope, total, mix=False):
    if comparison.empty:
        return "Sin períodos equivalentes con cobertura suficiente. " + SAP
    labels = comparison["Δ participación pp"] if mix else comparison["Δ visitas"]
    descriptions = []
    verbs = ("Gana participación", "Pierde participación") if mix else ("Sube", "Baja")
    for sign, verb in zip((1, -1), verbs):
        selected = (labels * sign).where(comparison.index != UNKNOWN_GRADE).dropna()
        if selected.empty or selected.max() <= 0:
            continue
        label = selected.idxmax()
        row = comparison.loc[label]
        growth = pct(row["Δ visitas_pct"], True) if row["Anterior"] else "base cero"
        descriptions.append(f"{verb} {label} ({num(row['Δ visitas'], signed=True)} visitas, {growth}, "
                            f"{pp(row['Δ participación pp']/100)}).")
    if not descriptions:
        descriptions.append("Sin cambios medibles entre los hitos identificados.")
    if scope != TOTAL:
        scope_growth = medida_total(comparison)
        total_growth = medida_total(total)
        descriptions.append(f"{scope} {pct(scope_growth, True)} frente a {pct(total_growth, True)} del parque.")
    action = "Revise la oferta de citas y repuestos por hito." if not mix else "La mezcla orienta qué servicios priorizar en la agenda."
    return " ".join([*descriptions, action, VOLUME_NOTE, SAP])


def medida_total(frame):
    prior = frame["Anterior"].sum()
    return (frame["Actual"].sum() - prior) / prior if prior else np.nan


def construir_kilometraje(tables):
    visits = tables["Base preventiva"][["fecha", "modelo", "hito"]].copy()
    grades = sorted(visits["hito"].dropna().unique())
    individual = [f"{int(grade)}K" for grade in grades]
    known = [*individual, UNKNOWN_GRADE]
    tail = f"{individual[MAX_INDIVIDUAL - 1]} y más" if len(individual) > MAX_INDIVIDUAL else None
    grouped = {label: tail for label in individual[MAX_INDIVIDUAL - 1:]} if tail else {}
    series = list(dict.fromkeys([grouped.get(label, label) for label in known]))
    visits["Hito"] = visits["hito"].map(lambda value: f"{int(value)}K" if pd.notna(value) else UNKNOWN_GRADE)
    start, cutoff = tables["Cobertura"].iloc[1][["primera_fecha", "última_fecha"]]
    coverage = {}
    histories = {}
    for freq, table in [("M", "Evolución mensual"), ("Y", "Evolución anual")]:
        history = tables[table].loc[lambda f: f["parque"].eq(TOTAL)]
        coverage[freq] = history.loc[history["modelo"].eq(TOTAL)].set_index("periodo")
        histories[freq] = history.pivot(index="periodo", columns="modelo", values="visitas_preventivas")
    obs_months = set(coverage["M"].index[coverage["M"]["visitas_preventivas"].notna()])
    comparisons = tables["Comparación 2026"]
    if not comparisons.empty:
        comparisons = comparisons.loc[comparisons["modelo"].eq(TOTAL)].dropna(subset=["inicio 2026", "fin 2026"])
        comparisons = comparisons.loc[~comparisons["cobertura"].str.startswith("Intervalo sin")]
    windows = {}
    for freq in ("M", "Y"):
        shift = 12 if freq == "M" else 1
        for period in pd.period_range(start, cutoff, freq=freq):
            previous = period - shift
            begin, end = max(start, period.start_time), min(cutoff, period.end_time.normalize())
            prior_begin = previous.start_time + (begin - period.start_time)
            prior_end = previous.end_time.normalize() if end == period.end_time.normalize() else end - pd.DateOffset(years=1)
            available = {str(p) for p in pd.period_range(begin, end, freq="M")} | {
                str(p) for p in pd.period_range(prior_begin, prior_end, freq="M")}
            if prior_begin >= start and available.issubset(obs_months):
                windows[freq, str(period)] = (begin, end, prior_begin, prior_end)
    for row in comparisons.to_dict("records"):
        year = row["año previo"]
        label = f"vs {year} desde abril" if row["comparación"].startswith("Sensibilidad") else f"vs {year}"
        windows["2026", label] = tuple(row[key] for key in ("inicio 2026", "fin 2026", "inicio previo", "fin previo"))

    bases = {}
    sections = {}
    details = {"M": [], "Y": [], "var": []}
    for scope in SCOPES:
        frame = visits if scope == TOTAL else visits.loc[visits["modelo"].eq(scope)]
        figures = []
        sections[f"KM · {scope}"] = figures
        scoped_deltas = {}
        for (mode, period), (begin, end, prior_begin, prior_end) in windows.items():
            current, previous = (frame.loc[frame["fecha"].between(first, last), "Hito"].value_counts().reindex(known, fill_value=0)
                                 for first, last in [(begin, end), (prior_begin, prior_end)])
            if mode == "2026":
                match = tables["Comparación 2026"].loc[lambda d: d["modelo"].eq(scope) &
                    d["inicio 2026"].eq(begin) & d["fin 2026"].eq(end) & d["inicio previo"].eq(prior_begin)]
                expected = match[["visitas_preventivas 2026", "visitas_preventivas previo"]].fillna(0).sum()
                if [current.sum(), previous.sum()] != expected.tolist():
                    raise ValueError(f"La comparación por hito {period} de {scope} no reconcilia.")
            tag = ("SAP Q1 2025" if any(first <= pd.Timestamp("2025-03-31") and last >= pd.Timestamp("2025-01-01")
                   for first, last in ((begin, end), (prior_begin, prior_end))) else "Comparable")
            change = medida(current, previous)
            details["var"].append(change.rename_axis("Hito nominal").reset_index().assign(
                Ámbito=scope, Vista={"M": "Mensual", "Y": "Anual", "2026": "2026 equivalente"}[mode],
                Período=period, Inicio=begin, Corte=end, **{"Inicio anterior": prior_begin, "Corte anterior": prior_end},
                Cobertura=tag))
            pairs = pd.concat([current, previous], axis=1).rename(index=grouped).groupby(level=0).sum().reindex(series)
            scoped_deltas[mode, period] = medida(pairs.iloc[:, 0], pairs.iloc[:, 1])
        if scope == TOTAL:
            total_deltas = scoped_deltas

        for freq, view in [("M", "mensual"), ("Y", "anual")]:
            calendar = coverage[freq]
            annual_keys = [key for key in scoped_deltas if key[0] == "2026" and not key[1].endswith("abril")]
            keys = sorted(annual_keys if freq == "Y" and annual_keys else [key for key in scoped_deltas if key[0] == freq])
            key = keys[-1] if keys else None
            values = scoped_deltas.get(key, pd.DataFrame())
            overall = total_deltas.get(key, pd.DataFrame())
            interval = ""
            if key is not None:
                begin, end, prior_begin, prior_end = windows[key]
                interval = f"{begin:%d/%m/%y}–{end:%d/%m/%y} frente a {prior_begin:%d/%m/%y}–{prior_end:%d/%m/%y}. "
            matrix = frame.groupby([frame["fecha"].dt.to_period(freq).astype(str), "Hito"]).size().unstack().reindex(
                index=calendar.index, columns=known).fillna(0).astype(int)
            expected = histories[freq].reindex(columns=[scope])[scope].fillna(0)
            if not matrix.sum(axis=1).eq(expected.reindex(matrix.index)).all():
                raise ValueError(f"El histórico por hito {view} de {scope} no reconcilia.")
            missing = calendar["visitas_preventivas"].isna()
            matrix = matrix.where(~missing, axis=0)
            percentages = matrix.div(matrix.sum(axis=1).replace(0, np.nan), axis=0)
            combined = pd.concat([matrix.stack(future_stack=True).rename("Visitas"), percentages.stack(future_stack=True).rename("Participación_pct")], axis=1)
            combined.index.names = ["Período", "Hito nominal"]
            combined = combined.reset_index()
            details[freq].append(combined.assign(Ámbito=scope, Cobertura=combined["Período"].map(calendar["cobertura"])))
            chart = matrix.T.rename(index=grouped).groupby(level=0).sum(min_count=1).T.reindex(columns=series)
            if not np.allclose(chart.sum(axis=1, min_count=1), matrix.sum(axis=1, min_count=1), equal_nan=True):
                raise ValueError("El agrupamiento visual por hito no conserva el histórico.")
            flags = calendar["cobertura"].map(lambda value: "*" if "Parcial" in value else "")
            chart.insert(0, "Período", chart.index + flags)
            base = f"Datos KM {scope} {view}"
            bases[base] = chart.reset_index(drop=True)
            for kind, title, unit in [("stacked", "Volumen", "Visitas"), ("percentStacked", "Composición", "%")]:
                note = interval + lectura(values, scope, overall, unit == "%") + " * Corte parcial."
                if tail:
                    note += f" El detalle de {tail} está en Volumen {view} por KM."
                figures.append(Gráfico(base, f"{scope} · {title} {view} por KM", series, note, kind, unit, "KM histórico"))

        months = sorted(key for key in scoped_deltas if key[0] == "M")
        delta_monthly = pd.DataFrame([scoped_deltas[key]["Δ visitas"] for key in months],
                                     index=[key[1] for key in months], columns=series)
        if months:
            base = f"Datos KM {scope} interanual"
            bases[base] = delta_monthly.rename_axis("Mes").reset_index()
            key = months[-1]
            _, end, _, prior_end = windows[key]
            note = f"{key[1]} hasta el día {end.day} frente al mismo mes hasta el día {prior_end.day}. " + lectura(
                scoped_deltas[key], scope, total_deltas[key])
            figures.append(Gráfico(base, f"{scope} · Variación interanual mensual por KM", series, note,
                                   "stacked", "Δ visitas", "KM variación"))
        years = [key for key in scoped_deltas if key[0] == "2026"] or [key for key in scoped_deltas if key[0] == "Y"]
        if years:
            base = f"Datos KM {scope} comparables"
            yearly = pd.DataFrame({key[1]: scoped_deltas[key]["Δ visitas"] for key in years}, index=series)
            bases[base] = yearly.rename_axis("Hito nominal").reset_index()
            key = next((item for item in years if item[1] == "vs 2025"), years[-1])
            note = f"Lectura {key[1]}. " + lectura(scoped_deltas[key], scope, total_deltas[key])
            if ("2026", "vs 2025 desde abril") in scoped_deltas:
                delta = scoped_deltas["2026", "vs 2025 desde abril"]["Δ visitas"].sum()
                note += f" Desde abril, el saldo es {num(delta, signed=True)} visitas."
            title = "2026 frente a años previos" if key[0] == "2026" else "Variación anual"
            figures.append(Gráfico(base, f"{scope} · {title} por KM", list(yearly), note,
                                   "clustered", "Δ visitas", "KM variación"))
    for key, name in [("M", "Volumen mensual por KM"), ("Y", "Volumen anual por KM"), ("var", "Variación por KM")]:
        bases[name] = pd.concat(details[key], ignore_index=True) if details[key] else pd.DataFrame({"Cobertura": ["No comparable"]})
        if key != "var":
            order = ["Ámbito", "Período", "Hito nominal", "Visitas", "Participación_pct", "Cobertura"]
            bases[name] = bases[name][order]
        elif details[key]:
            first = ["Ámbito", "Vista", "Período", "Hito nominal"]
            bases[name] = bases[name][first + [col for col in bases[name] if col not in first]]
    return bases, sections
